// The chooser, source handles and absolute names stay in the host process.
// Only a read-only anonymous mapping travels to the requesting page.
using UploadPaths=std::vector<mini::fs::path>;
UploadPaths chooseUpload(const std::string& origin,bool multiple) {
    std::vector<wchar_t> names(65536);
    const auto title=L"选择文件上传到 "+wide(origin.c_str());
    OPENFILENAMEW file{sizeof(file)};
    file.hwndOwner=window;
    file.lpstrFile=names.data();
    file.nMaxFile=DWORD(names.size());
    file.lpstrFilter=L"所有文件\0*.*\0";
    file.lpstrTitle=title.c_str();
    file.Flags=OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST|OFN_FILEMUSTEXIST|OFN_EXPLORER|
        OFN_DONTADDTORECENT|OFN_NODEREFERENCELINKS|(multiple?OFN_ALLOWMULTISELECT:0);
    if (!GetOpenFileNameW(&file)) {
        if (CommDlgExtendedError()) throw std::runtime_error("无法打开文件选择器或选择的文件过多");
        return {};
    }
    UploadPaths paths;
    const mini::fs::path first=names.data();
    auto* next=names.data()+first.native().size()+1;
    if (!multiple || !*next) paths.push_back(first);
    else for (;*next;next+=wcslen(next)+1) {
        mini::fs::path leaf=next;
        if (leaf!=leaf.filename() || paths.size()==mini::picked::count)
            throw std::runtime_error("一次最多上传 16 个文件，请重新选择");
        paths.push_back(first/leaf);
    }
    return paths;
}

// The reader owns the paths and all file I/O. It never holds a tab, a window,
// a renderer handle or an IPC queue. Only the UI can authorize delivery.
struct UploadRead {
    LONG number;
    DWORD process;
    std::uint64_t revision;
    std::string site;
    ULONGLONG started=GetTickCount64();
    std::atomic<bool> cancelled{false};
    PageHandle mapping;
    std::size_t size{};
    std::string error;
    UploadRead(LONG n,DWORD pid,std::uint64_t rev,const std::string& origin)
        :number(n),process(pid),revision(rev),site(origin) {}
};
std::thread uploadReader;

void readUpload(UploadRead& task,const UploadPaths& paths) {
    std::string packet;
    size_t left=mini::picked::byteLimit;
    for (const auto& path:paths) {
        if (task.cancelled) return;
        std::string name=utf8Text(path.filename().native());
        if (!mini::picked::validName(name)) throw std::runtime_error("无法使用这个文件名");
        HANDLE handle=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,
            FILE_FLAG_OPEN_REPARSE_POINT|FILE_FLAG_SEQUENTIAL_SCAN,nullptr);
        if (handle==INVALID_HANDLE_VALUE) throw std::runtime_error("无法打开所选文件");
        PageHandle input;
        input.value=handle;
        BY_HANDLE_FILE_INFORMATION info{};
        if (GetFileType(handle)!=FILE_TYPE_DISK || !GetFileInformationByHandle(handle,&info) ||
            (info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)))
            throw std::runtime_error("请选择普通文件");
        if (info.nFileSizeHigh || info.nFileSizeLow>left)
            throw std::runtime_error("一次上传的文件合计不能超过 16 MiB");
        const std::uint32_t sizes[]={std::uint32_t(name.size()),info.nFileSizeLow};
        packet.append(reinterpret_cast<const char*>(sizes),sizeof(sizes));
        packet.append(name);
        size_t offset=packet.size();
        packet.resize(offset+sizes[1]);
        DWORD done=0;
        while (done<sizes[1]) {
            if (task.cancelled) return;
            DWORD received{};
            const DWORD chunk=std::min<DWORD>(sizes[1]-done,256*1024);
            if (!ReadFile(handle,packet.data()+offset+done,chunk,&received,nullptr)) {
                // A short-lived byte range lock can disappear while the same
                // open file is retained. Do not reopen the path on retry.
                if (GetLastError()!=ERROR_LOCK_VIOLATION) throw std::runtime_error("读取所选文件失败");
                Sleep(100);
                if (task.cancelled) return;
                LARGE_INTEGER position{};
                position.QuadPart=done;
                if (!SetFilePointerEx(handle,position,nullptr,FILE_BEGIN))
                    throw std::runtime_error("无法继续读取所选文件");
                continue;
            }
            if (!received) throw std::runtime_error("读取所选文件失败");
            done+=received;
        }
        left-=sizes[1];
    }
    if (task.cancelled) return;
    task.mapping.value=CreateFileMappingW(INVALID_HANDLE_VALUE,nullptr,PAGE_READWRITE,0,DWORD(packet.size()),nullptr);
    void* data=task.mapping.value?MapViewOfFile(task.mapping.value,FILE_MAP_WRITE,0,0,packet.size()):nullptr;
    if (!data) throw std::runtime_error("没有足够的内存读取所选文件");
    std::memcpy(data,packet.data(),packet.size());
    UnmapViewOfFile(data);
    task.size=packet.size();
}

bool uploadEligible(DesktopTab* tab,const std::string& site) {
    return selected==tab && !checking && !quitting && !confirmingLeave &&
        IsWindowEnabled(window) && !IsIconic(window) && !tab->nav.loading && tab->nav.error.empty() &&
        !site.empty() && site.size()<512 && mini::sites::origin(tab->nav.current)==site;
}

void showUploadStatus(bool visible) {
    if (!visible && GetFocus()==cancelReadButton) SetFocus(window);
    ShowWindow(cancelReadButton,visible?SW_SHOWNOACTIVATE:SW_HIDE);
    layout();
    refreshCaption();
}

void cancelUpload(DesktopTab* tab) {
    if (!tab || !tab->reading) return;
    auto task=std::move(tab->reading);
    task->cancelled=true;
    if (uploadReader.joinable()) CancelSynchronousIo(uploadReader.native_handle());
    if (!quitting && tab->worker.process && GetProcessId(tab->worker.process)==task->process)
        tab->worker.send(ipc::Op::picked,{},task->number);
    if (tab==selected && !quitting) showUploadStatus(false);
}

bool readerFinished() {
    if (!uploadReader.joinable()) return true;
    if (WaitForSingleObject(uploadReader.native_handle(),0)!=WAIT_OBJECT_0) return false;
    uploadReader.join();
    return true;
}

void pollUpload() {
    if (!uploadReader.joinable()) return;
    auto* tab=selected;
    auto task=tab?tab->reading:nullptr;
    if (!task) {
        // A driver may have started another operation just as we cancelled.
        if (!readerFinished()) CancelSynchronousIo(uploadReader.native_handle());
        return;
    }
    auto& worker=tab->worker;
    if (!worker.process || GetProcessId(worker.process)!=task->process ||
        tab->navigationRevision!=task->revision || !uploadEligible(tab,task->site)) {
        cancelUpload(tab);
        return;
    }
    const auto elapsed=GetTickCount64()-task->started;
    if (elapsed>=30000) {
        cancelUpload(tab);
        report("读取文件超时，请检查文件是否被占用或存储设备是否可用");
        return;
    }
    if (!readerFinished()) {
        if (elapsed>=300 && !IsWindowVisible(cancelReadButton)) showUploadStatus(true);
        return;
    }
    // The join publishes the completed mapping. No handles cross processes
    // until the original tab, document and origin have all been rechecked.
    tab->reading.reset();
    ipc::Picked reply{};
    HANDLE copy{};
    if (task->size && DuplicateHandle(GetCurrentProcess(),task->mapping.value,worker.process,
                                      &copy,FILE_MAP_READ,FALSE,0))
        reply={reinterpret_cast<UINT_PTR>(copy),task->size};
    worker.send(ipc::Op::picked,{reinterpret_cast<const char*>(&reply),sizeof(reply)},task->number);
    if (IsWindowVisible(cancelReadButton)) showUploadStatus(false);
    if (!task->error.empty()) report(task->error.c_str());
    else if (!reply.mapping) report("未发送文件，请检查页面是否已切换或内存是否充足");
}

void finishUploadReader() {
    cancelUpload(selected);
    if (!uploadReader.joinable()) return;
    // Drivers need not honour cancellation. At process exit a remaining
    // reader owns only its private task, never any browser or window state.
    CancelSynchronousIo(uploadReader.native_handle());
    if (WaitForSingleObject(uploadReader.native_handle(),2000)==WAIT_OBJECT_0) uploadReader.join();
    else uploadReader.detach();
}

void pickFiles(DesktopTab* tab,LONG number,const std::string& site,bool multiple) {
    if (number<=0) return;
    auto& worker=tab->worker;
    auto* link=worker.link;
    if (!uploadEligible(tab,site) || tab->reading) { worker.send(ipc::Op::picked,{},number); return; }
    if (!readerFinished()) {
        worker.send(ipc::Op::picked,{},number);
        report("上次文件读取尚未结束，请稍后重试");
        return;
    }
    const auto revision=tab->navigationRevision;
    const DWORD pid=GetProcessId(worker.process);
    UploadPaths paths;
    confirmingLeave=true;
    try { paths=chooseUpload(site,multiple); }
    catch (const std::exception& error) { report(error.what()); }
    confirmingLeave=false;
    // A modal picker runs its own message loop. Never use a retired channel
    // or hand a different document a snapshot of the selected files.
    if (selected!=tab || worker.link!=link || !worker.process || GetProcessId(worker.process)!=pid) return;
    if (paths.empty() || revision!=tab->navigationRevision || !uploadEligible(tab,site)) {
        worker.send(ipc::Op::picked,{},number);
        if (!paths.empty()) report("未发送文件，请检查页面是否已切换");
        return;
    }
    try {
        auto task=std::make_shared<UploadRead>(number,pid,revision,site);
        uploadReader=std::thread([task,paths=std::move(paths)] {
            try { readUpload(*task,paths); }
            catch (const std::exception& e) { task->error=e.what(); }
        });
        tab->reading=std::move(task);
    } catch (const std::exception&) {
        worker.send(ipc::Op::picked,{},number);
        report("无法开始读取所选文件");
    }
}

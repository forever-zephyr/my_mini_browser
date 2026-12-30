// The chooser, source handles and absolute names stay in the host process.
// Only a read-only anonymous mapping travels to the requesting page.
std::string pickedData(const std::string& origin,bool multiple) {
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
    std::vector<mini::fs::path> paths;
    const mini::fs::path first=names.data();
    auto* next=names.data()+first.native().size()+1;
    if (!multiple || !*next) paths.push_back(first);
    else for (;*next;next+=wcslen(next)+1) {
        mini::fs::path leaf=next;
        if (leaf!=leaf.filename() || paths.size()==mini::picked::count)
            throw std::runtime_error("一次最多上传 16 个文件，请重新选择");
        paths.push_back(first/leaf);
    }
    std::string packet;
    size_t left=mini::picked::byteLimit;
    for (const auto& path:paths) {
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
        DWORD received{};
        if (sizes[1] && (!ReadFile(handle,packet.data()+offset,sizes[1],&received,nullptr) || received!=sizes[1]))
            throw std::runtime_error("读取所选文件失败");
        left-=sizes[1];
    }
    return packet;
}

void pickFiles(DesktopTab* tab,LONG number,const std::string& site,bool multiple) {
    if (number<=0) return;
    auto& worker=tab->worker;
    auto* link=worker.link;
    auto eligible=[&] {
        return selected==tab && !checking && !quitting && !confirmingLeave &&
            IsWindowEnabled(window) && !IsIconic(window) && !tab->nav.loading && tab->nav.error.empty() &&
            !site.empty() && site.size()<512 && mini::sites::origin(tab->nav.current)==site;
    };
    if (!eligible()) { worker.send(ipc::Op::picked,{},number); return; }
    const auto revision=tab->navigationRevision;
    const DWORD pid=GetProcessId(worker.process);
    std::string packet;
    confirmingLeave=true;
    try { packet=pickedData(site,multiple); }
    catch (const std::exception& error) { report(error.what()); }
    confirmingLeave=false;
    // A modal picker runs its own message loop. Never use a retired channel
    // or hand a different document a snapshot of the selected files.
    if (selected!=tab || worker.link!=link || !worker.process || GetProcessId(worker.process)!=pid) return;
    ipc::Picked reply{};
    if (!packet.empty() && revision==tab->navigationRevision && eligible()) {
        PageHandle mapping;
        mapping.value=CreateFileMappingW(INVALID_HANDLE_VALUE,nullptr,PAGE_READWRITE,0,DWORD(packet.size()),nullptr);
        HANDLE copy{};
        if (mapping.value) {
            if (void* data=MapViewOfFile(mapping.value,FILE_MAP_WRITE,0,0,packet.size())) {
                std::memcpy(data,packet.data(),packet.size());
                UnmapViewOfFile(data);
                if (DuplicateHandle(GetCurrentProcess(),mapping.value,worker.process,&copy,FILE_MAP_READ,FALSE,0))
                    reply={reinterpret_cast<UINT_PTR>(copy),packet.size()};
            }
        }
    }
    worker.send(ipc::Op::picked,{reinterpret_cast<const char*>(&reply),sizeof(reply)},number);
    if (!packet.empty() && !reply.mapping) report("未发送文件，请检查页面是否已切换或内存是否充足");
}

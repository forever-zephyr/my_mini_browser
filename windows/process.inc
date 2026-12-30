// Create a restricted copy of the host's own primary token. Keep the logon
// session for the native window, but do not grant access via Administrators.
struct PageHandle {
    HANDLE value{};
    PageHandle()=default;
    PageHandle(const PageHandle&)=delete;
    ~PageHandle() { reset(); }
    void reset() {
        if (value) CloseHandle(value);
        value=nullptr;
    }
};
bool pageToken(PageHandle& token) {
    PageHandle current;
    alignas(DWORD) BYTE admin[SECURITY_MAX_SID_SIZE];
    DWORD size=sizeof(admin);
    SID_AND_ATTRIBUTES disabled{admin,0};
    // CreateRestrictedToken preserves the handle access mask. The host must
    // be able to assign the copy as the primary token in CreateProcessAsUserW.
    constexpr DWORD access=TOKEN_DUPLICATE|TOKEN_QUERY|TOKEN_ASSIGN_PRIMARY|TOKEN_ADJUST_DEFAULT;
    if (!OpenProcessToken(GetCurrentProcess(),access,&current.value) ||
        !CreateWellKnownSid(WinBuiltinAdministratorsSid,nullptr,admin,&size)) return false;
    const char* stage{};
    if (!page_access::restrictToken(current.value,disabled,&token.value,stage)) {
        if (checking) std::fprintf(stderr,"Page token failed at %s: %lu\n",stage,GetLastError());
        return false;
    }
    return page_integrity::lower(token.value);
}

std::string pageCertificates;

std::vector<wchar_t> pageEnvironment() {
    // In particular, keep the profile sync URL and credentials in the host.
    std::vector<wchar_t> block;
    for (auto key:{L"ALLUSERSPROFILE",L"APPDATA",L"CommonProgramFiles",L"LOCALAPPDATA",
                   L"PATH",L"ProgramData",L"ProgramFiles",L"SystemDrive",
                   L"SystemRoot",L"TEMP",L"TMP",L"USERPROFILE",L"WINDIR"}) {
        DWORD size=GetEnvironmentVariableW(key,nullptr,0);
        if (!size) continue;
        std::wstring value(size,0);
        DWORD n=GetEnvironmentVariableW(key,value.data(),size);
        if (!n || n>=size) continue;
        std::wstring item=std::wstring(key)+L"="+value.substr(0,n);
        block.insert(block.end(),item.begin(),item.end());
        block.push_back(0);
    }
    block.push_back(0);
    return block;
}

HANDLE spawnPage(HANDLE mapping,PageHandle& job) {
    // Never allow the renderer to run outside its own one-process job.
    // Only the host holds the job handle, including during tab recovery.
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE|JOB_OBJECT_LIMIT_ACTIVE_PROCESS;
    limits.BasicLimitInformation.ActiveProcessLimit=1;
    PageHandle token;
    job.value=CreateJobObjectW(nullptr,nullptr);
    if (!job.value || !SetInformationJobObject(job.value,JobObjectExtendedLimitInformation,&limits,sizeof(limits))
        || !pageToken(token)) {
        if (checking) std::fprintf(stderr,"Cannot restrict renderer: %lu\n",GetLastError());
        return nullptr;
    }
    std::wstring exe(32768,0);
    DWORD length=GetModuleFileNameW(nullptr,exe.data(),DWORD(exe.size()));
    if (!length || length>=exe.size()) return nullptr;
    exe.resize(length);
    auto args=L"\""+exe+L"\" --renderer "+std::to_wstring(reinterpret_cast<UINT_PTR>(mapping));
    auto env=pageEnvironment();
    SIZE_T bytes=0;
    InitializeProcThreadAttributeList(nullptr,2,0,&bytes);
    std::vector<unsigned char> storage(bytes);
    STARTUPINFOEXW start{};
    start.StartupInfo.cb=sizeof(start);
    auto list=reinterpret_cast<PPROC_THREAD_ATTRIBUTE_LIST>(storage.data());
    if (!InitializeProcThreadAttributeList(list,2,0,&bytes)) return nullptr;
    start.lpAttributeList=list;
    PROCESS_INFORMATION info{};
    BOOL ok=UpdateProcThreadAttribute(list,0,PROC_THREAD_ATTRIBUTE_HANDLE_LIST,&mapping,sizeof(mapping),nullptr,nullptr)
        && UpdateProcThreadAttribute(list,0,PROC_THREAD_ATTRIBUTE_JOB_LIST,&job.value,sizeof(job.value),nullptr,nullptr)
        && CreateProcessAsUserW(token.value,exe.c_str(),args.data(),nullptr,nullptr,TRUE,
            EXTENDED_STARTUPINFO_PRESENT|CREATE_UNICODE_ENVIRONMENT,env.data(),nullptr,&start.StartupInfo,&info);
    DWORD error=GetLastError();
    DeleteProcThreadAttributeList(list);
    if (!ok) {
        if (checking) std::fprintf(stderr,"Cannot create renderer: %lu\n",error);
        return nullptr;
    }
    CloseHandle(info.hThread);
    return info.hProcess;
}

struct PageProcess {
    HANDLE process{};
    PageHandle job;
    ipc::Channel* link{};
    bool ready{};
    bool shown=true;
    ULONGLONG deadline{};
    // Only the first, application-supplied HTML document has a predictable
    // title callback and no user state. Never save a URL or replay navigation.
    std::string opening;
    bool fresh=true, retried=false, timedOut=false;
    ULONGLONG titleDeadline{};

    PageProcess()=default;
    PageProcess(const PageProcess&)=delete;
    ~PageProcess() { release(); }
    void release() {
        if (link) UnmapViewOfFile(link);
        if (process) CloseHandle(process);
        job.reset();
        process=nullptr;
        link=nullptr;
        ready=false;
        shown=true;
        opening.clear();
        fresh=true;
        retried=timedOut=false;
        deadline=titleDeadline=0;
    }
    bool start(HWND container) {
        if (process) return true;
        SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};
        HANDLE mapping=CreateFileMappingW(INVALID_HANDLE_VALUE,&sa,PAGE_READWRITE,0,sizeof(ipc::Channel),nullptr);
        if (!mapping) return false;
        link=ipc::map(mapping);
        if (link && pageCertificates.size()<=sizeof(link->attachment)) {
            link->trustBytes=DWORD(pageCertificates.size());
            std::memcpy(link->attachment,pageCertificates.data(),pageCertificates.size());
            link->container=reinterpret_cast<UINT_PTR>(container);
            link->host=GetCurrentProcessId();
            process=spawnPage(mapping,job);
        }
        CloseHandle(mapping);
        if (!process) { release(); return false; }
        deadline=GetTickCount64()+30000;
        if (checking) std::fprintf(stderr,"Started renderer %lu\n",GetProcessId(process));
        return true;
    }
    void cancelOpening() {
        opening.clear();
        titleDeadline=0;
        fresh=false;
    }
    void mounted() {
        ready=true;
        if (!ipc::read(link->stopping)) deadline=0;
        if (!opening.empty()) titleDeadline=GetTickCount64()+6000;
    }
    void send(ipc::Op op,std::string_view value={},LONG arg=0) {
        if (!link) return;
        if (op==ipc::Op::html && fresh) {
            fresh=false;
            opening=value;
            if (ready) titleDeadline=GetTickCount64()+6000;
        } else if (op==ipc::Op::load || op==ipc::Op::html || op==ipc::Op::reload ||
                   op==ipc::Op::back || op==ipc::Op::forward) cancelOpening();
        if (!link->commands.push(op,value,arg)) stop();
    }
    void visible(bool value) {
        if (!link || value==shown) return;
        shown=value;
        send(ipc::Op::visibility,{},value);
    }
    void stop() {
        cancelOpening();
        if (link) InterlockedExchange(&link->stopping,1);
        deadline=GetTickCount64()+3000;
    }
    // Called after draining the event queue so a queued title wins over a
    // late UI timer. Wait for the old process to exit before replacing it.
    void checkOpening() {
        if (!titleDeadline || GetTickCount64()<titleDeadline) return;
        if (checking) std::fprintf(stderr,"Built-in page title timeout, process %lu, retry %d, queue %ld/%ld\n",
            GetProcessId(process),int(retried),ipc::read(link->commands.head),ipc::read(link->commands.tail));
        if (TerminateProcess(process,31)) {
            timedOut=true;
            titleDeadline=0;
        }
    }
    bool reopen(HWND container,int zoom) {
        if (!timedOut || retried || opening.empty() || WaitForSingleObject(process,0)!=WAIT_OBJECT_0)
            return false;
        auto html=std::move(opening);
        bool visibleBefore=shown;
        release();
        if (!start(container)) return false;
        retried=true;
        visible(visibleBefore);
        send(ipc::Op::zoom,{},zoom);
        send(ipc::Op::html,html);
        if (checking) std::fputs("Restarted initial built-in document once\n",stderr);
        return true;
    }
    bool exited() {
        if (!process) return true;
        if (WaitForSingleObject(process,0)==WAIT_OBJECT_0) return true;
        if (deadline && GetTickCount64()>=deadline) {
            TerminateProcess(process,25);
            deadline=0;
        }
        return false;
    }
};

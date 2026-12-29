// One process per live tab. Only the tab's mapping is inheritable. Assign
// the Job at creation so even a host exit during startup cannot orphan it.
HANDLE pageJob;
bool createPageJob() {
    pageJob=CreateJobObjectW(nullptr,nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    return pageJob && SetInformationJobObject(pageJob,JobObjectExtendedLimitInformation,&limits,sizeof(limits));
}

std::vector<wchar_t> pageEnvironment() {
    // In particular, keep the profile sync URL and credentials in the host.
    std::vector<wchar_t> block;
    for (auto key:{L"ALLUSERSPROFILE",L"APPDATA",L"CommonProgramFiles",L"LOCALAPPDATA",
                   L"MMB_CA_FILE",L"PATH",L"ProgramData",L"ProgramFiles",L"SystemDrive",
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

HANDLE spawnPage(HANDLE mapping) {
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
        && UpdateProcThreadAttribute(list,0,PROC_THREAD_ATTRIBUTE_JOB_LIST,&pageJob,sizeof(pageJob),nullptr,nullptr)
        && CreateProcessW(exe.c_str(),args.data(),nullptr,nullptr,TRUE,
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
    ipc::Channel* link{};
    bool ready{};
    bool shown=true;
    ULONGLONG deadline{};

    PageProcess()=default;
    PageProcess(const PageProcess&)=delete;
    ~PageProcess() { release(); }
    void release() {
        if (link) UnmapViewOfFile(link);
        if (process) CloseHandle(process);
        process=nullptr;
        link=nullptr;
        ready=false;
        shown=true;
    }
    bool start(HWND container) {
        if (process) return true;
        SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};
        HANDLE mapping=CreateFileMappingW(INVALID_HANDLE_VALUE,&sa,PAGE_READWRITE,0,sizeof(ipc::Channel),nullptr);
        if (!mapping) return false;
        link=ipc::map(mapping);
        if (link) {
            link->container=reinterpret_cast<UINT_PTR>(container);
            link->host=GetCurrentProcessId();
            process=spawnPage(mapping);
        }
        CloseHandle(mapping);
        if (!process) { release(); return false; }
        deadline=GetTickCount64()+30000;
        if (checking) std::fprintf(stderr,"Started renderer %lu\n",GetProcessId(process));
        return true;
    }
    void send(ipc::Op op,std::string_view value={},LONG arg=0) {
        if (link && !link->commands.push(op,value,arg)) stop();
    }
    void visible(bool value) {
        if (!link || value==shown) return;
        shown=value;
        send(ipc::Op::visibility,{},value);
    }
    void stop() {
        if (link) InterlockedExchange(&link->stopping,1);
        deadline=GetTickCount64()+3000;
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

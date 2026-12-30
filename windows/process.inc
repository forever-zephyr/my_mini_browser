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

bool prepareTrust(ipc::Channel& link) {
    // A custom CA can be in a private directory. Share only its bytes,
    // never the path, file handle, or access to neighboring files.
    auto* path=_wgetenv(L"MMB_CA_FILE");
    if (!path || !*path) return true;
    HANDLE file=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
    if (file==INVALID_HANDLE_VALUE) return false;
    LARGE_INTEGER size{};
    bool ok=GetFileType(file)==FILE_TYPE_DISK && GetFileSizeEx(file,&size) &&
        size.QuadPart>0 && size.QuadPart<=sizeof(link.attachment) &&
        ReadFile(file,link.attachment,size.LowPart,&link.trustBytes,nullptr) &&
        link.trustBytes==size.LowPart;
    CloseHandle(file);
    return ok;
}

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
    }
    bool start(HWND container) {
        if (process) return true;
        SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};
        HANDLE mapping=CreateFileMappingW(INVALID_HANDLE_VALUE,&sa,PAGE_READWRITE,0,sizeof(ipc::Channel),nullptr);
        if (!mapping) return false;
        link=ipc::map(mapping);
        if (link && prepareTrust(*link)) {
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

// Use the browser's launcher with this small test program in place of Blink.
// No process launch command or permission probe is exposed to a web page.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <vector>
#include "../windows/channel.hpp"
#include "../windows/page_integrity.hpp"
#include "../windows/page_trust.hpp"
#include "../windows/storage_updates.hpp"
#pragma comment(lib,"user32.lib")
constexpr bool checking=true;
#include "../windows/process.inc"

DWORD startControl(const wchar_t* option=L"--control") {
    wchar_t exe[32768]{};
    const DWORD n=GetModuleFileNameW(nullptr,exe,32768);
    assert(n && n<32768);
    auto command=L"\""+std::wstring(exe)+L"\" "+option;
    STARTUPINFOW startup{sizeof(startup)};
    PROCESS_INFORMATION child{};
    if (!CreateProcessW(exe,command.data(),nullptr,nullptr,FALSE,0,nullptr,nullptr,&startup,&child))
        return GetLastError();
    CloseHandle(child.hThread);
    DWORD status=0;
    assert(WaitForSingleObject(child.hProcess,10000)==WAIT_OBJECT_0);
    assert(GetExitCodeProcess(child.hProcess,&status) && status==42);
    CloseHandle(child.hProcess);
    return ERROR_SUCCESS;
}

int checkPage(const wchar_t* number) {
    HANDLE mapping=reinterpret_cast<HANDLE>(_wcstoui64(number,nullptr,10));
    auto* shared=ipc::map(mapping);
    if (!shared || !shared->host || shared->host==GetCurrentProcessId()) return 11;
    CloseHandle(mapping);
    alignas(DWORD) BYTE admin[SECURITY_MAX_SID_SIZE];
    DWORD size=sizeof(admin);
    BOOL enabled=TRUE;
    if (!CreateWellKnownSid(WinBuiltinAdministratorsSid,nullptr,admin,&size) ||
        !CheckTokenMembership(nullptr,admin,&enabled) || enabled) return 12;
    PageHandle token;
    LUID traverse{};
    if (!OpenProcessToken(GetCurrentProcess(),TOKEN_QUERY,&token.value) ||
        !LookupPrivilegeValueW(nullptr,L"SeChangeNotifyPrivilege",&traverse)) return 13;
    size=0;
    GetTokenInformation(token.value,TokenPrivileges,nullptr,0,&size);
    std::vector<BYTE> buffer(size);
    if (!GetTokenInformation(token.value,TokenPrivileges,buffer.data(),size,&size)) return 14;
    auto* rights=reinterpret_cast<TOKEN_PRIVILEGES*>(buffer.data());
    for (DWORD i=0;i<rights->PrivilegeCount;++i) {
        const auto& item=rights->Privileges[i];
        if ((item.Attributes&SE_PRIVILEGE_ENABLED) &&
            (item.Luid.HighPart!=traverse.HighPart || item.Luid.LowPart!=traverse.LowPart)) return 15;
    }
    size=0;
    GetTokenInformation(token.value,TokenIntegrityLevel,nullptr,0,&size);
    buffer.resize(size);
    if (!GetTokenInformation(token.value,TokenIntegrityLevel,buffer.data(),size,&size) ||
        !IsWellKnownSid(reinterpret_cast<TOKEN_MANDATORY_LABEL*>(buffer.data())->Label.Sid,
                        WinLowLabelSid)) return 18;
    const DWORD denied=startControl();
    if (denied!=ERROR_ACCESS_DENIED && denied!=ERROR_NOT_ENOUGH_QUOTA) return 16;
    if (!IsTokenRestricted(token.value) || _wgetenv(L"MMB_CA_FILE") ||
        !shared->trustBytes || shared->trustBytes>sizeof(shared->attachment)) return 30;
    std::string_view bundle(shared->attachment,shared->trustBytes);
    std::string parsed;
    if (bundle.find("host-only")!=bundle.npos || !page_trust::certificates(bundle,parsed) ||
            parsed!=bundle || bundle.find("-----BEGIN CERTIFICATE-----",1)==bundle.npos) return 31;
    HANDLE file;
    DWORD got=0;
    const std::wstring root=_wgetenv(L"LOCALAPPDATA");
    desktop::StorageUpdates deniedJournal;
    if (deniedJournal.open((root+L"\\website").c_str())) return 44;
    DWORD deniedRead=70;
    for (auto name:{L"settings.mmb",L"attachment.bin",L"trust-test.txt",L"website\\unrelated.txt",
                    L"website\\linked.txt"}) {
        auto path=root+L"\\"+name;
        file=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
        if (file!=INVALID_HANDLE_VALUE || GetLastError()!=ERROR_ACCESS_DENIED) return deniedRead;
        file=CreateFileW(path.c_str(),FILE_READ_DATA,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
        if (file!=INVALID_HANDLE_VALUE || GetLastError()!=ERROR_ACCESS_DENIED) return deniedRead+10;
        ++deniedRead;
        file=CreateFileW(path.c_str(),GENERIC_WRITE,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
        if (file!=INVALID_HANDLE_VALUE || GetLastError()!=ERROR_ACCESS_DENIED) return 34;
    }
    file=CreateFileW((root+L"\\outside.tmp").c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,0,nullptr);
    if (file!=INVALID_HANDLE_VALUE || GetLastError()!=ERROR_ACCESS_DENIED) return 35;
    if (CreateDirectoryW((root+L"\\website\\nested").c_str(),nullptr) ||
        GetLastError()!=ERROR_ACCESS_DENIED) return 39;
    auto data=root+L"\\website\\"+std::to_wstring(GetCurrentProcessId());
    file=CreateFileW(data.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,0,nullptr);
    if (file==INVALID_HANDLE_VALUE || !WriteFile(file,"ok",2,&got,nullptr) || got!=2) return 36;
    CloseHandle(file);
    file=CreateFileW(data.c_str(),GENERIC_READ,0,nullptr,OPEN_EXISTING,0,nullptr);
    char content[2]{};
    if (file==INVALID_HANDLE_VALUE || !ReadFile(file,content,2,&got,nullptr) ||
            std::string_view(content,got)!="ok") return 38;
    CloseHandle(file);
    if (!MoveFileExW(data.c_str(),(data+L".saved").c_str(),MOVEFILE_WRITE_THROUGH) ||
            !DeleteFileW((data+L".saved").c_str())) return 37;
    auto parent=ipc::stagingWindow(80,60);
    if (!parent) return 42;
    auto child=CreateWindowExW(0,L"STATIC",L"",WS_CHILD|WS_CLIPCHILDREN|WS_CLIPSIBLINGS,
                               0,0,80,60,parent,nullptr,GetModuleHandleW(nullptr),nullptr);
    if (!child) return 1000+GetLastError();
    if (GetParent(child)!=parent) return 41;
    shared->control=reinterpret_cast<UINT_PTR>(child);
    if (!shared->events.push(ipc::Op::ready,{},LONG(denied))) return 17;
    while (!ipc::read(shared->stopping)) {
        MSG message{};
        while (PeekMessageW(&message,nullptr,0,0,PM_REMOVE)) DispatchMessageW(&message);
        Sleep(10);
    }
    if (!ipc::read(shared->attached) ||
        GetParent(child)!=reinterpret_cast<HWND>(shared->container)) return 43;
    DestroyWindow(child);
    DestroyWindow(parent);
    UnmapViewOfFile(shared);
    return 0;
}

void checkEmbeddedSignals() {
    using namespace mini::sites;
    const auto a="@"+std::string(64,'a'), b="@"+std::string(64,'b');
    const char* url="https://example.org/component";
    assert(valid("+"+a+url) && !matches("+"+a+url,url));
    assert(!valid("+"+a) && !valid("+"+a.substr(1)+url) && !valid("?"+a));
    assert(!valid("+@"+std::string(64,'Z')+url));
    changed(a.c_str(),nullptr,false);
    changed(a.c_str(),nullptr,false);
    changed(a.c_str(),url,false);
    changed(a.c_str(),url,true);
    changed(a.c_str(),nullptr,true);
    assert(take()=="?"+a && take()=="-"+a+url && take().empty());
    changed(a.c_str(),url,false);
    changed(a.c_str(),nullptr,true);
    assert(take()=="+"+a+url && take()=="~"+a && take().empty());
    changed(a.c_str(),url,false);
    assert(take().empty());
    std::vector<std::string> pending;
    desktop::StorageUpdates::merge(pending,"-"+a+url);
    desktop::StorageUpdates::merge(pending,"+"+b+url);
    desktop::StorageUpdates::merge(pending,std::string("+")+url);
    desktop::StorageUpdates::merge(pending,"+"+a+url+"?last");
    assert(pending.size()==3 && pending[0]=="-"+a+url+"?last" &&
           pending[1]=="+"+b+url && pending[2]==std::string("+")+url);
    // Stall the consumer until every active partition has written. A second
    // pass in reverse order must neither reorder nor displace earlier areas.
    std::vector<std::string> ids;
    pending.clear();
    const auto digits="0123456789abcdef";
    for (size_t i=0;i<maxTopics;++i) {
        auto id="@"+std::string(62,'0')+digits[i/16]+digits[i%16];
        ids.push_back(id);
        changed(id.c_str(),nullptr,false);
        changed(id.c_str(),url,i%2==0);
        desktop::StorageUpdates::merge(pending,"+"+id+url);
    }
    changed("","https://old.example/",false);
    changed("",url,false);
    desktop::StorageUpdates::merge(pending,"!");
    desktop::StorageUpdates::merge(pending,std::string("+")+url);
    assert(pending.size()==maxTopics+2 && pending.front()=="+"+ids.front()+url);
    for (auto it=ids.rbegin();it!=ids.rend();++it) {
        changed(it->c_str(),"https://example.org/final",false);
        changed(it->c_str(),nullptr,true);
    }
    for (const auto& id:ids) assert(take()=="?"+id);
    for (size_t i=0;i<ids.size();++i)
        assert(take()==(i%2==0?"-":"+")+ids[i]+"https://example.org/final");
    assert(take()==std::string("+")+url);
    for (const auto& id:ids) assert(take()=="~"+id);
    assert(take().empty() && !valid("*") && !valid("!"));
    // A navigation can replace every frame between host polls. Cancel
    // short-lived unannounced watches and free all previously held slots.
    for (const auto& id:ids) changed(id.c_str(),nullptr,false);
    for (const auto& id:ids) assert(take()=="?"+id);
    for (const auto& id:ids) changed(id.c_str(),nullptr,true);
    changed(a.c_str(),nullptr,false);
    changed(a.c_str(),nullptr,true);
    for (auto& id:ids) {
        id[1]='f';
        changed(id.c_str(),nullptr,false);
    }
    for (auto id:ids) {
        id[1]='0';
        assert(take()=="~"+id);
    }
    for (const auto& id:ids) assert(take()=="?"+id);
    for (const auto& id:ids) changed(id.c_str(),nullptr,true);
    for (const auto& id:ids) assert(take()=="~"+id);
    assert(take().empty());
    std::puts("All 64 embedded subscription slots reused between host polls");
    // A waiting document can leave, or share its partition with another
    // document. Neither case may steal the next available slot.
    for (const auto& id:ids) changed(id.c_str(),nullptr,false);
    for (const auto& id:ids) assert(take()=="?"+id);
    const auto gone="@"+std::string(64,'1');
    changed(gone.c_str(),nullptr,false);
    changed(b.c_str(),nullptr,false);
    changed(b.c_str(),nullptr,false);
    changed(a.c_str(),nullptr,false);
    changed(gone.c_str(),nullptr,true);
    changed(b.c_str(),nullptr,true);
    changed(a.c_str(),url,false);
    changed(a.c_str(),url,true);
    changed(a.c_str(),"https://example.org/final",false);
    assert(take().empty());
    // The retiring writer's final change must leave before its release.
    // A different writer still has a queued update when b is admitted.
    changed(ids[0].c_str(),url,true);
    changed(ids[0].c_str(),nullptr,true);
    changed(ids[1].c_str(),url,false);
    assert(take()=="-"+ids[0]+url && take()=="~"+ids[0] && take()=="?"+b);
    assert(take()=="+"+ids[1]+url && take().empty());
    changed(b.c_str(),nullptr,false);
    changed(b.c_str(),nullptr,true);
    changed(b.c_str(),url,false);
    assert(take()=="+"+b+url && take().empty());
    changed(b.c_str(),nullptr,true);
    assert(take()=="~"+b && take()=="?"+a);
    assert(take()=="-"+a+"https://example.org/final" && take().empty());
    changed(a.c_str(),nullptr,true);
    assert(take()=="~"+a);
    for (size_t i=1;i<ids.size();++i) {
        changed(ids[i].c_str(),nullptr,true);
        assert(take()=="~"+ids[i]);
    }
    assert(take().empty() && waiting.empty() && subscriptions.empty());
    std::puts("Embedded waiters promoted in order after cancellation, shared references and final writes");
    std::puts("All 64 embedded updates, latest URLs, clear flags, top-level update and releases verified");
    std::puts("Embedded storage subscriptions, final write, partition separation and clear flags verified");
}

int wmain(int argc,wchar_t** argv) {
    if (argc==2 && std::wstring_view(argv[1])==L"--control") return 42;
    if (argc==3 && std::wstring_view(argv[1])==L"--renderer") return checkPage(argv[2]);
    if (argc==2 && std::wstring_view(argv[1])==L"--publish") {
        desktop::StorageUpdates writer;
        auto path=std::wstring(_wgetenv(L"LOCALAPPDATA"))+L"\\website";
        if (!writer.open(path.c_str())) {
            std::fprintf(stderr,"Second host could not open storage notifications: %lu\n",GetLastError());
            return 41;
        }
        for (int i=0;i<40;++i) {
            writer.publish("+https://example.org/"+std::to_string(i));
            assert(writer.poll().changes.empty());
        }
        writer.publish("-https://example.org/clear");
        writer.publish("+https://example.org/after");
        writer.publish("+file:///ignore");
        writer.publish("+https://other.example/"+std::string(8200,'a'));
        assert(writer.poll().changes.empty());
        return 42;
    }
    assert(argc==1 && startControl()==ERROR_SUCCESS);
    checkEmbeddedSignals();
    assert(page_trust::load(pageCertificates));
    std::string discard;
    assert(!page_trust::certificates(pageCertificates+"-----BEGIN OTHER-----\n",discard));
    const std::wstring root=_wgetenv(L"LOCALAPPDATA");
    auto dir=root+L"\\website";
    HANDLE storage=CreateFileW(dir.c_str(),MAXIMUM_ALLOWED,
        FILE_SHARE_READ|FILE_SHARE_WRITE,nullptr,OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
    if (storage==INVALID_HANDLE_VALUE) {
        std::fprintf(stderr,"Failed to open test website directory: %lu\n",GetLastError());
        return 40;
    }
    bool low=false;
    if (!page_integrity::isLow(storage,low)) {
        std::fprintf(stderr,"Failed to read test website label: %lu\n",GetLastError());
        return 39;
    }
    if (!page_integrity::allowStorageWrites(storage,true) || !page_integrity::allowStorageWrites(storage,true)) {
        std::fprintf(stderr,"Failed to prepare test website directory: %lu\n",GetLastError());
        return 38;
    }
    CloseHandle(storage);
    desktop::StorageUpdates reader,separate,late;
    if (!reader.open(dir.c_str()) || !separate.open(root.c_str())) {
        std::fprintf(stderr,"First host could not open storage notifications: %lu\n",GetLastError());
        return 45;
    }
    assert(startControl(L"--publish")==ERROR_SUCCESS);
    assert(late.open(dir.c_str()) && late.poll().changes.empty());
    auto batch=reader.poll();
    assert(batch.missed && batch.changes.size()==1 && batch.changes.front()=="-https://example.org/after");
    assert(reader.poll().changes.empty());
    auto isolated=separate.poll();
    assert(!isolated.missed && isolated.changes.empty());
    std::puts("Storage notices verified across hosts, overflow, late join and separate profile");
    PageProcess first,second,stalled;
    auto host=CreateWindowW(L"STATIC",L"",WS_OVERLAPPEDWINDOW,0,0,400,300,
                            nullptr,nullptr,GetModuleHandleW(nullptr),nullptr);
    assert(host);
    for (auto* page:{&first,&second,&stalled}) {
        auto container=CreateWindowW(L"STATIC",L"",WS_CHILD|WS_CLIPCHILDREN,0,0,200,150,
                                     host,nullptr,GetModuleHandleW(nullptr),nullptr);
        assert(container && page->start(container));
        BOOL member=FALSE;
        assert(IsProcessInJob(page->process,page->job.value,&member) && member);
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
        assert(QueryInformationJobObject(page->job.value,JobObjectExtendedLimitInformation,
                                         &limits,sizeof(limits),nullptr));
        const auto& basic=limits.BasicLimitInformation;
        assert((basic.LimitFlags&JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE) &&
               (basic.LimitFlags&JOB_OBJECT_LIMIT_ACTIVE_PROCESS) && basic.ActiveProcessLimit==1);
        const auto end=GetTickCount64()+15000;
        ipc::Packet result{};
        while (!page->link->events.pop(result)) {
            MSG message{};
            while (PeekMessageW(&message,nullptr,0,0,PM_REMOVE)) DispatchMessageW(&message);
            DWORD code=0;
            if (!GetExitCodeProcess(page->process,&code) || code!=STILL_ACTIVE || GetTickCount64()>=end) {
                std::fprintf(stderr,"Page policy probe failed, exit %lu\n",code);
                return 1;
            }
            Sleep(10);
        }
        assert(result.op==ipc::Op::ready && result.argument);
        if (!ipc::attach(*page->link,container,page->process,L"Static")) {
            std::fprintf(stderr,"Failed to attach test page control: %lu\n",GetLastError());
            return 44;
        }
        DWORD owner{};
        assert(GetWindowThreadProcessId(GetWindow(container,GW_CHILD),&owner) &&
               owner==GetProcessId(page->process));
        page->mounted();
        std::printf("Restricted page %lu, administrator grant disabled, child creation denied %ld\n",
                    GetProcessId(page->process),result.argument);
        if (page==&stalled) {
            // This fixture attaches a real control but never reports a title.
            // Expire the host timer without delaying the CI job.
            constexpr auto html="<title>built-in</title>";
            page->visible(false);
            page->send(ipc::Op::html,html);
            assert(page->titleDeadline && !page->reopen(container,125));
            page->titleDeadline=GetTickCount64();
            page->checkOpening();
            assert(WaitForSingleObject(page->process,5000)==WAIT_OBJECT_0);
            assert(page->reopen(container,125) && !page->shown);
            assert(IsProcessInJob(page->process,page->job.value,&member) && member);
            ipc::Packet command{};
            auto& queue=page->link->commands;
            assert(queue.pop(command) && command.op==ipc::Op::visibility && !command.argument);
            assert(queue.pop(command) && command.op==ipc::Op::zoom && command.argument==125);
            assert(queue.pop(command) && command.op==ipc::Op::html &&
                   std::string_view(command.data,command.bytes)==html && !queue.pop(command));
            while (!page->link->events.pop(result)) {
                MSG message{};
                while (PeekMessageW(&message,nullptr,0,0,PM_REMOVE)) DispatchMessageW(&message);
                assert(!page->exited() && GetTickCount64()<end);
                Sleep(10);
            }
            assert(result.op==ipc::Op::ready && ipc::attach(*page->link,container,page->process,L"Static"));
            page->mounted();
            assert(page->titleDeadline);
            page->titleDeadline=GetTickCount64();
            page->checkOpening();
            assert(WaitForSingleObject(page->process,5000)==WAIT_OBJECT_0 && !page->reopen(container,125));
            std::puts("Stalled built-in document restarted once with original zoom and visibility");
        }
    }
    first.send(ipc::Op::html,"<title>start</title>");
    assert(first.titleDeadline);
    first.send(ipc::Op::load,"https://example.org/");
    assert(first.opening.empty() && !first.titleDeadline);
    first.send(ipc::Op::html,"<title>later</title>");
    assert(first.opening.empty() && !first.titleDeadline);
    second.send(ipc::Op::html,"<title>done</title>");
    assert(second.titleDeadline);
    second.cancelOpening();
    assert(second.opening.empty() && !second.titleDeadline);
    std::puts("Initial title and navigation cancelled automatic recovery");
    first.job.reset();
    assert(WaitForSingleObject(first.process,5000)==WAIT_OBJECT_0);
    assert(WaitForSingleObject(second.process,0)==WAIT_TIMEOUT);
    second.stop();
    const auto deadline=GetTickCount64()+5000;
    while (WaitForSingleObject(second.process,10)==WAIT_TIMEOUT && GetTickCount64()<deadline) {
        MSG message{};
        while (PeekMessageW(&message,nullptr,0,0,PM_REMOVE)) DispatchMessageW(&message);
    }
    DWORD status=1;
    assert(WaitForSingleObject(second.process,5000)==WAIT_OBJECT_0 &&
           GetExitCodeProcess(second.process,&status) && !status);
    assert(startControl()==ERROR_SUCCESS);
    DestroyWindow(host);
    std::puts("Restricted SID check denied reads of settings, attachment, CA source, unrelated and linked files");
    std::puts("Restricted SID check denied new website subdirectories");
    std::puts("Restricted pages could not open the host storage notifications");
    std::puts("CA bytes delivered: two public certificates without comments or path, website file reopened and removed");
    std::puts("Low integrity verified: page writes confined in fixture, host settings and attachment unchanged");
    std::puts("Host launches retained, two independent single-process jobs and cleanup verified");
}

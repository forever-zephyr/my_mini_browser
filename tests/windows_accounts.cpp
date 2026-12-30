// Only run as one of the two standard users in windows_accounts.ps1.
// Use the browser launcher, account-specific storage grant and notification
// channel without adding any file operations to the browser's command line.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <sddl.h>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include "../windows/channel.hpp"
#include "../windows/page_integrity.hpp"
#include "../windows/storage_updates.hpp"
constexpr bool checking=true;
#include "../windows/process.inc"

using Path=std::filesystem::path;
#define CHECK(test) do { if (!(test)) { \
    std::fprintf(stderr,"Fixture failed at line %d, Win32 error %lu\n",__LINE__,GetLastError()); \
    return __LINE__; } } while(0)

bool reads(const Path& path,char value) {
    PageHandle file;
    file.value=CreateFileW(path.c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
    DWORD count=0;
    char byte=0;
    return file.value!=INVALID_HANDLE_VALUE && ReadFile(file.value,&byte,1,&count,nullptr) &&
           count==1 && byte==value;
}

bool denied(const Path& path,DWORD access) {
    HANDLE file=CreateFileW(path.c_str(),access,FILE_SHARE_READ|FILE_SHARE_WRITE,
                            nullptr,OPEN_EXISTING,0,nullptr);
    if (file==INVALID_HANDLE_VALUE) return GetLastError()==ERROR_ACCESS_DENIED;
    CloseHandle(file);
    return false;
}

bool create(const Path& path,char value,bool grant=false) {
    PageHandle file;
    file.value=CreateFileW(path.c_str(),GENERIC_WRITE|READ_CONTROL|WRITE_OWNER|WRITE_DAC,
                           0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    DWORD count=0;
    return file.value!=INVALID_HANDLE_VALUE && WriteFile(file.value,&value,1,&count,nullptr) &&
           count==1 && (!grant || page_integrity::allowStorageWrites(file.value));
}

struct Fixture {
    const Path profile;
    const Path root=profile.parent_path();
    const std::string id=profile.filename().string();
    const std::string other=id=="a"?"b":"a";
    const Path own=root/("pair-"+id),peer=root/("pair-"+other);
    const Path ownCookie=profile/"MyMiniBrowser/LocalStorage/persistent.cookies";
    const Path peerCookie=root/other/"MyMiniBrowser/LocalStorage/persistent.cookies";
    bool barrier(const char* name) const {
        if (!create(own/name,id.front())) return false;
        const auto deadline=GetTickCount64()+20000;
        do {
            if (reads(peer/name,other.front())) return true;
            Sleep(10);
        } while (GetTickCount64()<deadline);
        return false;
    }
};

int pageChecks(const Fixture& f) {
    PageHandle token;
    alignas(TOKEN_MANDATORY_LABEL) BYTE buffer[sizeof(TOKEN_MANDATORY_LABEL)+SECURITY_MAX_SID_SIZE];
    DWORD size{};
    CHECK(OpenProcessToken(GetCurrentProcess(),TOKEN_QUERY,&token.value) && IsTokenRestricted(token.value));
    CHECK(GetTokenInformation(token.value,TokenIntegrityLevel,buffer,sizeof(buffer),&size));
    CHECK(IsWellKnownSid(reinterpret_cast<TOKEN_MANDATORY_LABEL*>(buffer)->Label.Sid,WinLowLabelSid));
    CHECK(denied(f.profile/"private.txt",FILE_READ_DATA));
    CHECK(denied(f.root/f.other/"private.txt",FILE_READ_DATA));
    CHECK(reads(f.root/f.other/"visible.txt",f.other.front()));
    const auto settings=f.root/"b"/"MyMiniBrowser";
    CHECK(denied(settings/"settings.mmb",FILE_READ_DATA));
    CHECK(denied(settings/"settings.mmb.dav",FILE_READ_DATA));
    CHECK(reads(f.ownCookie,'M') && denied(f.peerCookie,FILE_READ_DATA));
    // Both ordinary accounts have an individual read grant on both records.
    // Only the owner's page can satisfy the additional storage SID check.
    CHECK(reads(f.own/"record",f.id.front()));
    CHECK(denied(f.peer/"record",FILE_READ_DATA));
    for (auto sample:{"S-1-5-32-545.txt","S-1-1-0.txt"}) {
        CHECK(reads(f.root/sample,'s'));
        CHECK(denied(f.root/sample,FILE_WRITE_DATA));
    }
    return 0;
}

constexpr unsigned rounds=256;
std::string signal(const Fixture& f,unsigned index,bool writer) {
    return std::string(writer && index%16==0 ? "-" : "+")+"https://"+f.id+
           ".example.org/"+(writer?"write/":"ack/")+std::to_string(index);
}

int exchange(const Fixture& f,desktop::StorageUpdates& channel,bool writer) {
    const auto end=GetTickCount64()+30000;
    for (unsigned i=0;i<rounds;++i) {
        if (writer) {
            channel.publish(signal(f,i,true));
            if (i%32==0) channel.removed();
        }
        for (;;) {
            auto batch=channel.poll();
            CHECK(!batch.missed);
            if (!batch.changes.empty()) {
                CHECK(batch.changes.size()==1 && batch.changes[0]==signal(f,i,!writer));
                CHECK(batch.removed==(!writer && i%32==0));
                break;
            }
            CHECK(!batch.removed && GetTickCount64()<end);
            Sleep(1);
        }
        if (!writer) channel.publish(signal(f,i,false));
    }
    return 0;
}

int hostChecks(const Fixture& f) {
    wchar_t user[256]{},expected[256]{};
    DWORD length=256;
    DWORD count=GetEnvironmentVariableW(L"MMB_TEST_USER",expected,256);
    CHECK(count && count<256 && GetUserNameW(user,&length) && !_wcsicmp(user,expected));
    alignas(DWORD) BYTE admin[SECURITY_MAX_SID_SIZE];
    DWORD size=sizeof(admin);
    BOOL enabled=TRUE;
    CHECK(CreateWellKnownSid(WinBuiltinAdministratorsSid,nullptr,admin,&size));
    CHECK(CheckTokenMembership(nullptr,admin,&enabled) && !enabled);
    CHECK(reads(f.profile/"private.txt",f.id.front()) && denied(f.root/f.other/"private.txt",FILE_READ_DATA));
    const auto settings=f.root/"b"/"MyMiniBrowser";
    if (f.id=="b") {
        CHECK(reads(settings/"settings.mmb",'M') && reads(settings/"settings.mmb.dav",'h'));
    } else {
        CHECK(denied(settings/"settings.mmb",FILE_READ_DATA));
        CHECK(denied(settings/"settings.mmb.dav",FILE_READ_DATA));
    }
    CHECK(reads(f.ownCookie,'M') && denied(f.peerCookie,FILE_READ_DATA));
    CHECK(create(f.own/"record",f.id.front(),true));
    CHECK(f.barrier("prepared"));
    CHECK(reads(f.own/"record",f.id.front()) && reads(f.peer/"record",f.other.front()));
    PageProcess page;
    CHECK(page.start(nullptr));
    CHECK(WaitForSingleObject(page.process,15000)==WAIT_OBJECT_0);
    DWORD result{};
    CHECK(GetExitCodeProcess(page.process,&result));
    std::fprintf(stderr,"Restricted page check exit %lu\n",result);
    CHECK(!result);
    std::fputs("OWNER RIGHTS settings and WebDAV metadata readable by their host only\n",stderr);
    std::fputs("Private records isolated, Users and Everyone samples readable but not writable\n",stderr);

    // Both sessions use exactly the same directory ID. Start the same-logon
    // writer only once both readers are attached, and keep both readers alive
    // until all messages have been acknowledged.
    desktop::StorageUpdates channel;
    CHECK(channel.open(f.root.c_str()) && f.barrier("reader"));
    const auto exe=f.root/"accounts-check.exe";
    auto command=L"\""+exe.wstring()+L"\" --writer";
    STARTUPINFOW startup{sizeof(startup)};
    PROCESS_INFORMATION child{};
    CHECK(CreateProcessW(exe.c_str(),command.data(),nullptr,nullptr,FALSE,CREATE_NO_WINDOW,
                         nullptr,nullptr,&startup,&child));
    CloseHandle(child.hThread);
    PageHandle process;
    process.value=child.hProcess;
    int code=exchange(f,channel,false);
    if (code) return code;
    const auto end=GetTickCount64()+5000;
    while (WaitForSingleObject(process.value,5)==WAIT_TIMEOUT) {
        auto batch=channel.poll(); // Flush the last acknowledgement.
        CHECK(!batch.missed && !batch.removed && batch.changes.empty() && GetTickCount64()<end);
    }
    CHECK(GetExitCodeProcess(process.value,&result) && !result);
    CHECK(f.barrier("finished"));
    auto batch=channel.poll();
    CHECK(!batch.missed && !batch.removed && batch.changes.empty());
    std::fprintf(stderr,"Account %s verified %u ordered notifications and replies on a shared directory\n",
                 f.id.c_str(),rounds);
    return 0;
}

int wmain(int argc,wchar_t** argv) {
    wchar_t folder[MAX_PATH]{};
    DWORD count=GetEnvironmentVariableW(L"LOCALAPPDATA",folder,MAX_PATH);
    if (argc<2 || !count || count>=MAX_PATH) return 1;
    const std::wstring_view mode=argv[1];
    if (argc==3 && mode==L"--loaded-profile") {
        // Verify the account hive while the process is alive. Do not read
        // any registry values. The test server has already seen both saves.
        LPWSTR sid{};
        CHECK(page_access::accountSid() && ConvertSidToStringSidW(page_access::accountSid(),&sid));
        HKEY hive{};
        auto result=RegOpenKeyExW(HKEY_USERS,sid,0,KEY_QUERY_VALUE,&hive);
        LocalFree(sid);
        CHECK(result==ERROR_SUCCESS);
        RegCloseKey(hive);
        CHECK(Path(folder).is_absolute() && Path(folder)!=std::filesystem::current_path());
        CHECK(reads(Path(folder)/"MyMiniBrowser/LocalStorage/persistent.cookies",'M'));
        CHECK(denied(argv[2],FILE_READ_DATA));
        CHECK(create("loaded.log",'M'));
        return 0;
    }
    const Fixture fixture{Path(folder)};
    if ((fixture.id!="a" && fixture.id!="b") || fixture.profile!=std::filesystem::current_path()) return 2;
    // Create the old profile as the actual standard user, including its
    // normal owner and inherited grants. Use only synthetic settings.
    if (argc==2 && mode==L"--legacy") {
        CHECK(CreateDirectoryW((fixture.profile/"MyMiniBrowser").c_str(),nullptr));
        CHECK(create(fixture.profile/"legacy.log",'b'));
        return 0;
    }
    if (argc==2 && mode==L"--settings") {
        auto dir=fixture.profile/"MyMiniBrowser";
        std::ofstream settings(dir/"settings.mmb",std::ios::binary);
        std::ofstream dav(dir/"settings.mmb.dav",std::ios::binary);
        settings<<"MMB/1\nhome=\nzoom=125\nbookmark=https://example.org/\n";
        dav<<"https://example.org/profile.mmb\n\"v1\"";
        settings.close();
        dav.close();
        CHECK(settings && dav);
        CHECK(create(fixture.profile/"settings.log",'b'));
        return 0;
    }
    if (argc==3 && mode==L"--renderer") return pageChecks(fixture);
    if (argc==2 && mode==L"--writer") {
        desktop::StorageUpdates channel;
        CHECK(channel.open(fixture.root.c_str()));
        return exchange(fixture,channel,true);
    }
    FILE* log{};
    if (argc!=2 || mode!=L"--host" || freopen_s(&log,"account.log","w",stderr)) return 3;
    std::setvbuf(stderr,nullptr,_IONBF,0);
    return hostChecks(fixture);
}

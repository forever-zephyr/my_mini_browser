// Check the new volume with the browser's page launcher before reserving
// space. Only the disposable profile, already prepared by the GUI, is used.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <cstdio>
#include <vector>
#include "../windows/channel.hpp"
#include "../windows/page_integrity.hpp"
constexpr bool checking=true;
#include "../windows/process.inc"

int wmain(int argc,wchar_t** argv) {
    if (argc==1) {
        if (!GetEnvironmentVariableW(L"MMB_TEST_VOLUME",nullptr,0) ||
            !GetEnvironmentVariableW(L"GITHUB_ACTIONS",nullptr,0)) return 1;
        PageProcess page;
        if (!page.start(nullptr) || WaitForSingleObject(page.process,10000)!=WAIT_OBJECT_0) return 2;
        DWORD code{};
        if (!GetExitCodeProcess(page.process,&code)) return 3;
        std::printf("NTFS page preflight stage %lu Windows error %lu\n",code>>16,code&0xffff);
        return code?1:0;
    }
    if (argc!=3 || std::wstring_view(argv[1])!=L"--renderer") return 4;
    auto* link=ipc::map(reinterpret_cast<HANDLE>(_wcstoui64(argv[2],nullptr,10)));
    wchar_t profile[MAX_PATH]{};
    DWORD count=GetEnvironmentVariableW(L"LOCALAPPDATA",profile,MAX_PATH);
    if (!link || !link->host || !count || count>=MAX_PATH) return 5;
    const auto root=std::wstring(profile)+L"\\MyMiniBrowser\\LocalStorage";
    auto error=[](int stage){ return (stage<<16)|int(GetLastError()&0xffff); };
    if (GetFileAttributesW(root.c_str())==INVALID_FILE_ATTRIBUTES) return error(1);
    const auto path=root+L"\\.mmb-data.lock";
    PageHandle lock;
    lock.value=CreateFileW(path.c_str(),GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,
                           nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
    if (lock.value==INVALID_HANDLE_VALUE) return error(2);
    OVERLAPPED range{};
    if (!LockFileEx(lock.value,LOCKFILE_EXCLUSIVE_LOCK|LOCKFILE_FAIL_IMMEDIATELY,
                    0,MAXDWORD,MAXDWORD,&range)) return error(3);
    const auto temp=root+L"\\volume-check.tmp",dest=root+L"\\volume-check.saved";
    PageHandle file;
    file.value=CreateFileW(temp.c_str(),GENERIC_WRITE|GENERIC_READ|DELETE,0,nullptr,
                          CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if (file.value==INVALID_HANDLE_VALUE) return error(4);
    file.reset();
    file.value=CreateFileW(temp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_ALWAYS,FILE_ATTRIBUTE_NORMAL,nullptr);
    if (file.value==INVALID_HANDLE_VALUE) return error(5);
    DWORD bytes=0;
    if (!WriteFile(file.value,"ok",2,&bytes,nullptr) || bytes!=2) return error(6);
    file.reset();
    if (!MoveFileW(temp.c_str(),dest.c_str())) return error(7);
    if (!DeleteFileW(dest.c_str())) return error(8);
    return 0;
}

#pragma once
#include <windows.h>
#include <aclapi.h>
#include <sddl.h>
#include <userenv.h>
#include <string>
#pragma comment(lib,"userenv.lib")

namespace page_access {
// Derive a stable, per-user name for the website data ACE. This is a SID
// calculation only. No AppContainer profile is created or registered.
struct StorageSid {
    PSID value{};
    StorageSid() {
        HANDLE token{};
        if (!OpenProcessToken(GetCurrentProcess(),TOKEN_QUERY,&token)) return;
        alignas(TOKEN_USER) BYTE user[sizeof(TOKEN_USER)+SECURITY_MAX_SID_SIZE];
        DWORD bytes{};
        BOOL ok=GetTokenInformation(token,TokenUser,user,sizeof(user),&bytes);
        CloseHandle(token);
        LPWSTR id{};
        if (!ok || !ConvertSidToStringSidW(reinterpret_cast<TOKEN_USER*>(user)->User.Sid,&id)) return;
        auto name=std::wstring(L"MMB.Site.")+id;
        LocalFree(id);
        if (FAILED(DeriveAppContainerSidFromAppContainerName(name.c_str(),&value))) value=nullptr;
    }
    StorageSid(const StorageSid&)=delete;
    ~StorageSid() { if (value) FreeSid(value); }
};
inline PSID storageSid() {
    static StorageSid sid;
    return sid.value;
}

// The second access check must never be satisfied by the user's SID.
// Keep shared system resources and the logon session's desktop accessible.
inline bool restrictToken(HANDLE source,SID_AND_ATTRIBUTES& disabled,HANDLE* result) {
    constexpr WELL_KNOWN_SID_TYPE shared[]={WinWorldSid,WinBuiltinUsersSid,WinRestrictedCodeSid};
    constexpr DWORD count=sizeof(shared)/sizeof(shared[0]);
    alignas(DWORD) BYTE buffers[count][SECURITY_MAX_SID_SIZE];
    SID_AND_ATTRIBUTES allow[count+2]{};
    for (DWORD i=0;i<count;++i) {
        DWORD bytes=sizeof(buffers[i]);
        if (!CreateWellKnownSid(shared[i],nullptr,buffers[i],&bytes)) return false;
        allow[i].Sid=buffers[i];
    }
    alignas(TOKEN_GROUPS) BYTE logon[sizeof(TOKEN_GROUPS)+SECURITY_MAX_SID_SIZE];
    DWORD bytes{};
    auto* groups=reinterpret_cast<TOKEN_GROUPS*>(logon);
    if (!GetTokenInformation(source,TokenLogonSid,logon,sizeof(logon),&bytes) ||
            groups->GroupCount!=1 || !storageSid()) return false;
    allow[count].Sid=groups->Groups[0].Sid;
    allow[count+1].Sid=storageSid();
    return CreateRestrictedToken(source,DISABLE_MAX_PRIVILEGE,1,&disabled,
                                 0,nullptr,count+2,allow,result) && IsTokenRestricted(*result);
}

struct Local {
    void* value{};
    ~Local() { if (value) LocalFree(value); }
};

// The directory handle is opened with MAXIMUM_ALLOWED so SetSecurityInfo
// does not propagate to existing children. Only newly created files inherit
// this grant. The host inspects and upgrades old records individually.
inline bool allowStorage(HANDLE object,bool directory) {
    auto sid=storageSid();
    if (!sid) return false;
    Local descriptor;
    PACL old=nullptr;
    DWORD error=GetSecurityInfo(object,SE_FILE_OBJECT,DACL_SECURITY_INFORMATION,
                                nullptr,nullptr,&old,nullptr,&descriptor.value);
    if (error || !old) { SetLastError(error?error:ERROR_INVALID_ACL); return false; }
    constexpr DWORD rights=FILE_GENERIC_READ|FILE_GENERIC_WRITE|DELETE;
    DWORD flags=directory ? OBJECT_INHERIT_ACE : 0;
    for (DWORD i=0;i<old->AceCount;++i) {
        void* raw{};
        if (!GetAce(old,i,&raw)) return false;
        auto* entry=static_cast<ACCESS_ALLOWED_ACE*>(raw);
        auto attributes=entry->Header.AceFlags;
        if (entry->Header.AceType==ACCESS_ALLOWED_ACE_TYPE && !(attributes&INHERIT_ONLY_ACE)
                && (attributes&flags)==flags && (entry->Mask&rights)==rights &&
                EqualSid(&entry->SidStart,sid)) return true;
    }
    EXPLICIT_ACCESSW grant{};
    grant.grfAccessPermissions=rights;
    grant.grfAccessMode=GRANT_ACCESS;
    grant.grfInheritance=flags;
    BuildTrusteeWithSidW(&grant.Trustee,sid);
    PACL acl=nullptr;
    error=SetEntriesInAclW(1,&grant,old,&acl);
    if (error) { SetLastError(error); return false; }
    Local release{acl};
    error=SetSecurityInfo(object,SE_FILE_OBJECT,DACL_SECURITY_INFORMATION,
                          nullptr,nullptr,acl,nullptr);
    if (error) SetLastError(error);
    return !error;
}
}

#pragma once
#include <windows.h>
#include <aclapi.h>
#include <cstring>
#include <vector>

namespace page_access {
// This is a restricting SID, never an account or an AppContainer. Use an
// application tag in the null authority and the full account identifier to
// keep this ACE stable across launches and separate between accounts.
struct StorageSid {
    alignas(DWORD) BYTE bytes[SECURITY_MAX_SID_SIZE]{};
    PSID value{};
    StorageSid() {
        HANDLE token{};
        if (!OpenProcessToken(GetCurrentProcess(),TOKEN_QUERY,&token)) return;
        alignas(TOKEN_USER) BYTE user[sizeof(TOKEN_USER)+SECURITY_MAX_SID_SIZE];
        DWORD size{};
        BOOL ok=GetTokenInformation(token,TokenUser,user,sizeof(user),&size);
        CloseHandle(token);
        if (!ok) return;
        auto account=reinterpret_cast<TOKEN_USER*>(user)->User.Sid;
        DWORD length=GetLengthSid(account);
        DWORD words=1+length/sizeof(DWORD);
        SID_IDENTIFIER_AUTHORITY authority=SECURITY_NULL_SID_AUTHORITY;
        if (words>SID_MAX_SUB_AUTHORITIES || !InitializeSid(bytes,&authority,BYTE(words))) return;
        *GetSidSubAuthority(bytes,0)=0x4d4d4201; // MMB, format 1
        std::memcpy(GetSidSubAuthority(bytes,1),account,length);
        if (IsValidSid(bytes)) value=bytes;
    }
    StorageSid(const StorageSid&)=delete;
};
inline PSID storageSid() {
    static StorageSid sid;
    return sid.value;
}

// The second access check must never be satisfied by the user's SID.
// Keep shared system resources and the logon session's desktop accessible.
inline bool restrictToken(HANDLE source,SID_AND_ATTRIBUTES& disabled,HANDLE* result,const char*& stage) {
    constexpr WELL_KNOWN_SID_TYPE shared[]={WinWorldSid,WinBuiltinUsersSid,WinRestrictedCodeSid};
    constexpr DWORD count=sizeof(shared)/sizeof(shared[0]);
    alignas(DWORD) BYTE buffers[count][SECURITY_MAX_SID_SIZE];
    SID_AND_ATTRIBUTES allow[count+2]{};
    stage="shared groups";
    for (DWORD i=0;i<count;++i) {
        DWORD bytes=sizeof(buffers[i]);
        if (!CreateWellKnownSid(shared[i],nullptr,buffers[i],&bytes)) return false;
        allow[i].Sid=buffers[i];
    }
    stage="logon group";
    DWORD bytes{};
    GetTokenInformation(source,TokenGroups,nullptr,0,&bytes);
    if (!bytes) return false;
    std::vector<BYTE> buffer(bytes);
    if (!GetTokenInformation(source,TokenGroups,buffer.data(),bytes,&bytes)) return false;
    auto* groups=reinterpret_cast<TOKEN_GROUPS*>(buffer.data());
    for (DWORD i=0;i<groups->GroupCount;++i) {
        auto& group=groups->Groups[i];
        if ((group.Attributes&SE_GROUP_LOGON_ID)==SE_GROUP_LOGON_ID)
            allow[count].Sid=group.Sid;
    }
    if (!allow[count].Sid) { SetLastError(ERROR_NO_SUCH_LOGON_SESSION); return false; }
    stage="website storage SID";
    allow[count+1].Sid=storageSid();
    if (!allow[count+1].Sid) return false;
    stage="CreateRestrictedToken";
    if (!CreateRestrictedToken(source,DISABLE_MAX_PRIVILEGE,1,&disabled,
                               0,nullptr,count+2,allow,result)) return false;
    stage="IsTokenRestricted";
    if (!IsTokenRestricted(*result)) { SetLastError(ERROR_ACCESS_DENIED); return false; }
    return true;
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
    // Files can be atomically replaced. On the directory itself grant only
    // listing, attribute reads and file creation. No subdirectories or
    // deletion of children by virtue of access to the parent.
    constexpr DWORD fileRights=FILE_GENERIC_READ|FILE_GENERIC_WRITE|DELETE;
    constexpr DWORD dirRights=FILE_GENERIC_READ|FILE_ADD_FILE;
    constexpr DWORD inherit=OBJECT_INHERIT_ACE|INHERIT_ONLY_ACE|NO_PROPAGATE_INHERIT_ACE;
    bool direct=false,children=!directory;
    for (DWORD i=0;i<old->AceCount;++i) {
        void* raw{};
        if (!GetAce(old,i,&raw)) return false;
        auto* entry=static_cast<ACCESS_ALLOWED_ACE*>(raw);
        auto attributes=entry->Header.AceFlags;
        if (entry->Header.AceType!=ACCESS_ALLOWED_ACE_TYPE || !EqualSid(&entry->SidStart,sid)) continue;
        if (directory && (attributes&inherit)==inherit && entry->Mask==fileRights) children=true;
        else if (!(attributes&INHERIT_ONLY_ACE) && entry->Mask==(directory?dirRights:fileRights)) direct=true;
        else { SetLastError(ERROR_INVALID_ACL); return false; }
    }
    if (direct && children) return true;
    EXPLICIT_ACCESSW grants[2]{};
    DWORD count=0;
    auto add=[&](DWORD rights,DWORD flags) {
        auto& grant=grants[count++];
        grant.grfAccessPermissions=rights;
        grant.grfAccessMode=GRANT_ACCESS;
        grant.grfInheritance=flags;
        BuildTrusteeWithSidW(&grant.Trustee,sid);
    };
    if (!direct) add(directory?dirRights:fileRights,0);
    if (!children) add(fileRights,inherit);
    PACL acl=nullptr;
    error=SetEntriesInAclW(count,grants,old,&acl);
    if (error) { SetLastError(error); return false; }
    Local release{acl};
    error=SetSecurityInfo(object,SE_FILE_OBJECT,DACL_SECURITY_INFORMATION,
                          nullptr,nullptr,acl,nullptr);
    if (error) SetLastError(error);
    return !error;
}
}

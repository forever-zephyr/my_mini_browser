#pragma once
#include <windows.h>
#include <aclapi.h>

namespace page_integrity {
// Lower only the restricted primary token, before CreateProcessAsUserW.
inline bool lower(HANDLE token) {
    alignas(DWORD) BYTE sid[SECURITY_MAX_SID_SIZE];
    DWORD size=sizeof(sid);
    TOKEN_MANDATORY_LABEL label{{sid,SE_GROUP_INTEGRITY}};
    return CreateWellKnownSid(WinLowLabelSid,nullptr,sid,&size) &&
           SetTokenInformation(token,TokenIntegrityLevel,&label,DWORD(sizeof(label))+size);
}

// Inspect the mandatory label separately from the discretionary ACL. An
// absent label has the usual medium level. Never change a caller's DACL.
inline bool isLow(HANDLE object,bool& low) {
    PACL acl=nullptr;
    PSECURITY_DESCRIPTOR descriptor=nullptr;
    DWORD error=GetSecurityInfo(object,SE_FILE_OBJECT,LABEL_SECURITY_INFORMATION,
                                nullptr,nullptr,nullptr,&acl,&descriptor);
    if (error!=ERROR_SUCCESS) { SetLastError(error); return false; }
    low=false;
    bool valid=true;
    for (DWORD i=0;acl && i<acl->AceCount;++i) {
        void* entry=nullptr;
        if (!GetAce(acl,i,&entry)) { valid=false; break; }
        auto* ace=static_cast<SYSTEM_MANDATORY_LABEL_ACE*>(entry);
        if (ace->Header.AceType!=SYSTEM_MANDATORY_LABEL_ACE_TYPE) continue;
        low=IsWellKnownSid(&ace->SidStart,WinLowLabelSid);
        // Never replace an explicit no-read-up or no-execute-up policy.
        if (!low && (!IsWellKnownSid(&ace->SidStart,WinMediumLabelSid) ||
                (ace->Mask & ~SYSTEM_MANDATORY_LABEL_NO_WRITE_UP))) valid=false;
        break;
    }
    LocalFree(descriptor);
    if (!valid) SetLastError(ERROR_INVALID_ACL);
    return valid;
}

// Use the object the host inspected, never a second path lookup. The label
// is not inheritable: do not change other files or subdirectories recursively.
inline bool allowStorageWrites(HANDLE object) {
    bool low=false;
    if (!isLow(object,low)) return false;
    if (low) return true;
    alignas(DWORD) BYTE sid[SECURITY_MAX_SID_SIZE];
    DWORD size=sizeof(sid);
    alignas(DWORD) BYTE buffer[sizeof(ACL)+sizeof(SYSTEM_MANDATORY_LABEL_ACE)+SECURITY_MAX_SID_SIZE];
    auto* acl=reinterpret_cast<PACL>(buffer);
    if (!CreateWellKnownSid(WinLowLabelSid,nullptr,sid,&size) ||
        !InitializeAcl(acl,sizeof(buffer),ACL_REVISION) ||
        !AddMandatoryAce(acl,ACL_REVISION,0,SYSTEM_MANDATORY_LABEL_NO_WRITE_UP,sid))
        return false;
    SECURITY_DESCRIPTOR descriptor{};
    if (!InitializeSecurityDescriptor(&descriptor,SECURITY_DESCRIPTOR_REVISION) ||
        !SetSecurityDescriptorSacl(&descriptor,TRUE,acl,FALSE)) return false;
    HANDLE writable=ReOpenFile(object,READ_CONTROL|WRITE_OWNER,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                               FILE_FLAG_BACKUP_SEMANTICS|FILE_FLAG_OPEN_REPARSE_POINT);
    if (writable==INVALID_HANDLE_VALUE) return false;
    // Set only this handle's label. A directory tree walk would require
    // unrelated rights on its children and could propagate inherited ACEs.
    BOOL applied=SetKernelObjectSecurity(writable,LABEL_SECURITY_INFORMATION,&descriptor);
    DWORD error=GetLastError();
    CloseHandle(writable);
    if (!applied) { SetLastError(error); return false; }
    if (!isLow(object,low)) return false;
    if (!low) SetLastError(ERROR_INVALID_SECURITY_DESCR);
    return low;
}
}

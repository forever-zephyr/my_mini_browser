#pragma once
#include <windows.h>
#include <aclapi.h>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include "../core/site_updates.hpp"

namespace desktop {
// A pagefile-backed journal shared only by hosts in the same logon session
// and profile. The disk store remains authoritative. Keep only the URL that
// StorageEvent.url needs and the clear flag, never storage keys or values.
class StorageUpdates {
    struct Handle {
        HANDLE value{};
        ~Handle() { if (value && value!=INVALID_HANDLE_VALUE) CloseHandle(value); }
    };
    struct Guard {
        HANDLE mutex;
        explicit Guard(HANDLE handle,DWORD timeout) : mutex(handle) {
            DWORD status=WaitForSingleObject(handle,timeout);
            if (status!=WAIT_OBJECT_0 && status!=WAIT_ABANDONED) mutex=nullptr;
        }
        ~Guard() { if (mutex) ReleaseMutex(mutex); }
    };
    static constexpr unsigned capacity=32;
    struct Entry {
        volatile LONG64 sequence;
        DWORD sender, size;
        char data[8192];
    };
    struct Journal {
        volatile LONG64 last;
        Entry slots[capacity];
    };
    Handle mapping,mutex;
    Journal* journal{};
    LONG64 seen{};
    std::vector<std::string> pending;

    // Create* can open an existing named object, in which case the supplied
    // attributes are ignored. Verify the owner and the sole grant on both.
    static bool privateObject(HANDLE object,PSID user) {
        if (!object) return false;
        PSID owner=nullptr;
        PACL acl=nullptr;
        PSECURITY_DESCRIPTOR sd=nullptr;
        if (GetSecurityInfo(object,SE_KERNEL_OBJECT,OWNER_SECURITY_INFORMATION|DACL_SECURITY_INFORMATION,
                &owner,nullptr,&acl,nullptr,&sd)!=ERROR_SUCCESS) return false;
        void* raw=nullptr;
        bool ok=owner && EqualSid(owner,user) && acl && acl->AceCount==1 && GetAce(acl,0,&raw);
        if (ok) {
            auto* ace=static_cast<ACCESS_ALLOWED_ACE*>(raw);
            ok=ace->Header.AceType==ACCESS_ALLOWED_ACE_TYPE && EqualSid(&ace->SidStart,user);
        }
        LocalFree(sd);
        return ok;
    }
public:
    static void merge(std::vector<std::string>& queue,std::string signal) {
        // A single refresh reads the final state for this partition. Preserve
        // clear() even when another change follows it before the next tick.
        const auto key=mini::sites::scope(signal);
        for (auto& item:queue) {
            if (mini::sites::scope(item)!=key) continue;
            if (item.front()=='-') signal.front()='-';
            item=std::move(signal);
            return;
        }
        // In-process buffering is independent of the shared journal size.
        // Allow a top-level update and a user deletion alongside all topics.
        if (queue.size()>=mini::sites::maxTopics+2) queue.erase(queue.begin());
        queue.push_back(std::move(signal));
    }
    StorageUpdates()=default;
    StorageUpdates(const StorageUpdates&)=delete;
    StorageUpdates& operator=(const StorageUpdates&)=delete;
    ~StorageUpdates() { if (journal) UnmapViewOfFile(journal); }

    bool open(const wchar_t* profile) {
        Handle directory,token;
        directory.value=CreateFileW(profile,FILE_READ_ATTRIBUTES,
            FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
            FILE_FLAG_BACKUP_SEMANTICS|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
        FILE_ID_INFO id{};
        FILE_ATTRIBUTE_TAG_INFO info{};
        if (directory.value==INVALID_HANDLE_VALUE ||
            !GetFileInformationByHandleEx(directory.value,FileAttributeTagInfo,&info,sizeof(info)) ||
            !(info.FileAttributes&FILE_ATTRIBUTE_DIRECTORY) || (info.FileAttributes&FILE_ATTRIBUTE_REPARSE_POINT) ||
            !GetFileInformationByHandleEx(directory.value,FileIdInfo,&id,sizeof(id))) return false;
        TOKEN_STATISTICS stats{};
        alignas(TOKEN_USER) BYTE buffer[sizeof(TOKEN_USER)+SECURITY_MAX_SID_SIZE];
        DWORD size=0;
        if (!OpenProcessToken(GetCurrentProcess(),TOKEN_QUERY,&token.value) ||
            !GetTokenInformation(token.value,TokenStatistics,&stats,sizeof(stats),&size) ||
            !GetTokenInformation(token.value,TokenUser,buffer,sizeof(buffer),&size)) return false;
        auto user=reinterpret_cast<TOKEN_USER*>(buffer)->User.Sid;
        alignas(DWORD) BYTE storage[sizeof(ACL)+sizeof(ACCESS_ALLOWED_ACE)+SECURITY_MAX_SID_SIZE];
        auto* acl=reinterpret_cast<PACL>(storage);
        SECURITY_DESCRIPTOR sd{};
        if (!InitializeAcl(acl,sizeof(storage),ACL_REVISION) ||
            !AddAccessAllowedAce(acl,ACL_REVISION,GENERIC_ALL,user) ||
            !InitializeSecurityDescriptor(&sd,SECURITY_DESCRIPTOR_REVISION) ||
            !SetSecurityDescriptorOwner(&sd,user,FALSE) || !SetSecurityDescriptorDacl(&sd,TRUE,acl,FALSE)) return false;
        SECURITY_ATTRIBUTES sa{sizeof(sa),&sd,FALSE};
        auto name=L"Local\\MMB.Storage.1."+std::to_wstring(stats.AuthenticationId.HighPart)+L"."+
            std::to_wstring(stats.AuthenticationId.LowPart)+L"."+std::to_wstring(id.VolumeSerialNumber)+L".";
        constexpr auto digits=L"0123456789abcdef";
        for (auto byte:id.FileId.Identifier) {
            name+=digits[byte>>4];
            name+=digits[byte&15];
        }
        mutex.value=CreateMutexW(&sa,FALSE,(name+L".lock").c_str());
        if (!privateObject(mutex.value,user)) return false;
        Guard guard(mutex.value,100);
        if (!guard.mutex) return false;
        mapping.value=CreateFileMappingW(INVALID_HANDLE_VALUE,&sa,PAGE_READWRITE,0,sizeof(Journal),name.c_str());
        if (!privateObject(mapping.value,user)) return false;
        journal=static_cast<Journal*>(MapViewOfFile(mapping.value,FILE_MAP_WRITE,0,0,sizeof(Journal)));
        if (!journal) return false;
        // The new window will load committed data directly from disk.
        seen=journal->last;
        return true;
    }
    void publish(const std::string& signal) {
        if (journal && mini::sites::valid(signal)) merge(pending,signal);
    }
    // A user deletion spans partitions. Keep it separate from a script's
    // clear() so that the latter retains its source URL and partition.
    void removed() {
        if (journal) merge(pending,"!");
    }
    struct Batch {
        std::vector<std::string> changes;
        bool missed=false, removed=false;
    };
    Batch poll() {
        Batch result;
        if (!journal || (pending.empty() && InterlockedCompareExchange64(&journal->last,0,0)==seen))
            return result;
        // An occupied journal must never stall window input. Try again on
        // the next host timer. Do not call page code while holding the lock.
        Guard guard(mutex.value,0);
        if (!guard.mutex) return result;
        const auto self=GetCurrentProcessId();
        LONG64 last=journal->last;
        if (last<0 || last>INT64_MAX-capacity) return result;
        if (seen<0 || last<seen || last-seen>capacity) {
            result.missed=true;
            seen=last>capacity?last-capacity:0;
        }
        while (seen<last) {
            auto& record=journal->slots[seen%capacity];
            ++seen;
            // An abandoned mutex can leave a wraparound slot half-written.
            const DWORD size=record.size;
            if (record.sequence!=seen || size>sizeof(record.data)) { result.missed=true; continue; }
            if (record.sender==self) continue;
            std::string signal(record.data,size);
            if (signal=="!") result.removed=true;
            else if (mini::sites::valid(signal)) merge(result.changes,std::move(signal));
        }
        for (const auto& signal:pending) {
            auto& record=journal->slots[last%capacity];
            InterlockedExchange64(&record.sequence,0);
            record.sender=self;
            record.size=static_cast<DWORD>(signal.size());
            std::memcpy(record.data,signal.data(),signal.size());
            InterlockedExchange64(&record.sequence,++last);
            InterlockedExchange64(&journal->last,last);
        }
        pending.clear();
        seen=last;
        return result;
    }
};
}

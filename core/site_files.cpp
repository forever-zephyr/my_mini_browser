#include "site_files.hpp"
#include <cerrno>
#include <chrono>
#include <ctime>
#include <memory>
#include <thread>
#ifdef __ANDROID__
#include <mutex>
#include <poll.h>
#include <sys/socket.h>
#endif
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "../windows/page_integrity.hpp"
#else
#include <dirent.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif
#define CURL_STATICLIB
#include <curl/curl.h>

namespace mini::sites {
namespace {
// Match the pinned StorageAreaImplMgr::buildFileNameStringByStorageKey.
// Split from the right: the host may contain underscores. The final tag
// is a legacy signed decimal or 'p' plus a lowercase SHA-256 site digest.
std::string file_origin(std::string_view name) {
    constexpr std::string_view suffix=".localsto";
    if (!name.starts_with("local_") || !name.ends_with(suffix)) return {};
    name.remove_prefix(6);
    name.remove_suffix(suffix.size());
    auto hash=name.rfind('_');
    if (hash==name.npos) return {};
    auto tag=name.substr(hash+1);
    if (tag.starts_with('p')) {
        if (tag.size()!=65 || tag.find_first_not_of("0123456789abcdef",1)!=tag.npos) return {};
    } else {
        std::int32_t id{};
        auto parsed=std::from_chars(tag.data(),tag.data()+tag.size(),id);
        if (parsed.ec!=std::errc{} || std::to_string(id)!=tag) return {};
    }
    name=name.substr(0,hash);
    auto split=name.rfind('_');
    if (split==name.npos) return {};
    auto port=name.substr(split+1);
    if (!valid_port(port) || port.front()=='0') return {};
    name=name.substr(0,split);
    bool tls=name.starts_with("https_");
    if (!tls && !name.starts_with("http_")) return {};
    auto host=name.substr(tls?6:5);
    if (host.empty() || host.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-._[]:")!=host.npos)
        return {};
    if (host.front()!='[' && host.find(':')!=host.npos) return {};
    std::string result=tls?"https://":"http://";
    result.append(host);
    if (port!=(tls?"443":"80")) result.append(":").append(port);
    return address(result)==result?result:std::string{};
}

constexpr std::string_view magic="\xffMMBLS1\n";
constexpr std::string_view legacy="--mb-sep--\n";
constexpr std::string_view cookieMagic="MMBC2\n";
constexpr std::string_view oldCookieMagic="MMBC1\n";
bool recognizedCookies(std::string_view bytes) {
    return bytes.starts_with(cookieMagic) || bytes.starts_with(oldCookieMagic);
}
constexpr auto cookieName="persistent.cookies";
constexpr auto cookieLock=".mmb-cookies.lock";
constexpr auto busy="Website data is busy or inaccessible. Try again";
constexpr auto failed="Could not clear website data. Check the remaining sites";
#ifdef _WIN32
struct Handle {
    HANDLE value=INVALID_HANDLE_VALUE;
    ~Handle() { if (value!=INVALID_HANDLE_VALUE) CloseHandle(value); }
};
// Check the old profile before creating locks or upgrading a single grant.
// A complete pass avoids partially upgrading an installation on refusal.
void checkExistingFile(const fs::path& path,const wchar_t* item,bool website,bool draft=false) {
    Handle file{CreateFileW(path.c_str(),READ_CONTROL|FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
        FILE_FLAG_OPEN_REPARSE_POINT|FILE_FLAG_BACKUP_SEMANTICS,nullptr)};
    if (file.value==INVALID_HANDLE_VALUE) {
        if (GetLastError()==ERROR_FILE_NOT_FOUND) return;
        throw std::runtime_error(busy);
    }
    BY_HANDLE_FILE_INFORMATION info{};
    if (!GetFileInformationByHandle(file.value,&info) || (info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT))
        throw std::runtime_error(busy);
    // A directory with a draft-like name is not a site record. The existing
    // migration also skips multiply linked drafts without changing them.
    if (draft && (info.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY)) return;
    if ((info.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY) || (!draft && info.nNumberOfLinks!=1))
        throw std::runtime_error(busy);
    page_access::requirePrivate(file.value,item,website);
}
struct Directory {
    fs::path root;
    Handle dir, lock;
    enum class Purpose { normal, profile, upgrade };
    bool open(const fs::path& path,bool writing,bool cookies=false,Purpose purpose=Purpose::normal) {
        root=path;
        bool prepare=purpose==Purpose::upgrade;
        DWORD access=prepare?MAXIMUM_ALLOWED:FILE_READ_ATTRIBUTES;
        if (purpose==Purpose::profile) access|=READ_CONTROL;
        // Preparing permissions can obtain DELETE through MAXIMUM_ALLOWED.
        // Keep the directory pinned against rename while inspecting its
        // children. Wait for another host to release its short-lived handle.
        const auto deadline=GetTickCount64()+(prepare?2000:200);
        for (;;) {
            dir.value=CreateFileW(root.c_str(),access,
                    FILE_SHARE_READ|FILE_SHARE_WRITE,nullptr,OPEN_EXISTING,
                    FILE_FLAG_BACKUP_SEMANTICS|FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
            if (dir.value!=INVALID_HANDLE_VALUE) break;
            auto error=GetLastError();
            if (error==ERROR_FILE_NOT_FOUND || error==ERROR_PATH_NOT_FOUND) return false;
            if (error!=ERROR_SHARING_VIOLATION) throw std::runtime_error(busy);
            if (GetTickCount64()>=deadline)
                throw std::runtime_error("Website directory sharing conflict timed out");
            Sleep(5);
        }
        BY_HANDLE_FILE_INFORMATION info{};
        if (!GetFileInformationByHandle(dir.value,&info) ||
                !(info.dwFileAttributes&FILE_ATTRIBUTE_DIRECTORY) ||
                (info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT)) throw std::runtime_error(busy);
        if (!writing) return true;
        lock.value=CreateFileW((root/(cookies?cookieLock:".mmb-data.lock")).c_str(),GENERIC_WRITE,FILE_SHARE_READ|FILE_SHARE_WRITE,
                               nullptr,OPEN_ALWAYS,FILE_FLAG_OPEN_REPARSE_POINT,nullptr);
        OVERLAPPED range{};
        if (lock.value==INVALID_HANDLE_VALUE || !GetFileInformationByHandle(lock.value,&info) ||
                (info.dwFileAttributes&FILE_ATTRIBUTE_REPARSE_POINT) || info.nNumberOfLinks!=1)
            throw std::runtime_error(busy);
        for (int i=0;!LockFileEx(lock.value,LOCKFILE_EXCLUSIVE_LOCK|LOCKFILE_FAIL_IMMEDIATELY,0,MAXDWORD,MAXDWORD,&range);++i) {
            if (!cookies || i==100 || GetLastError()!=ERROR_LOCK_VIOLATION) throw std::runtime_error(busy);
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
        return true;
    }
    template<class Fn> void each(Fn fn) {
        for (auto& entry:fs::directory_iterator(root)) {
            auto raw=entry.path().filename().wstring();
            if (std::all_of(raw.begin(),raw.end(),[](auto c){return c<128;}))
                fn(std::string(raw.begin(),raw.end()));
        }
    }
    std::uint64_t inspect(const std::string& name,bool remove,std::string* cookies=nullptr,bool prepare=false) {
        // CreateFileW can deny a directory open before we get a handle.
        // Filter those entries first, then recheck the actual opened file.
        const auto path=root/name;
        const auto attrs=GetFileAttributesW(path.c_str());
        constexpr DWORD skip=FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT;
        if (attrs!=INVALID_FILE_ATTRIBUTES && (attrs&skip)) {
            if (cookies) throw std::runtime_error(busy);
            return 0;
        }
        // Delete through the same handle that supplied the type and marker.
        Handle file{CreateFileW(path.c_str(),GENERIC_READ|(remove?DELETE:0)|(prepare?WRITE_OWNER|WRITE_DAC:0),
                    FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,OPEN_EXISTING,
                    FILE_FLAG_OPEN_REPARSE_POINT,nullptr)};
        BY_HANDLE_FILE_INFORMATION info{};
        if (file.value==INVALID_HANDLE_VALUE) {
            if ((remove || cookies) && GetLastError()!=ERROR_FILE_NOT_FOUND) throw std::runtime_error(failed);
            return 0;
        }
        if (!GetFileInformationByHandle(file.value,&info)) throw std::runtime_error(busy);
        if ((info.dwFileAttributes&skip) || info.nNumberOfLinks!=1 || info.nFileSizeHigh) {
            if (cookies) throw std::runtime_error(busy);
            return 0;
        }
        auto match=[&](DWORD pos,std::string_view marker) {
            char buf[16]; DWORD got=0;
            LARGE_INTEGER offset{};
            offset.QuadPart=pos;
            return SetFilePointerEx(file.value,offset,nullptr,FILE_BEGIN) &&
                ReadFile(file.value,buf,DWORD(marker.size()),&got,nullptr) &&
                std::string_view(buf,got)==marker;
        };
        auto size=info.nFileSizeLow;
        if (prepare && name==cookieName) {
            if (!match(0,cookieMagic) && !match(0,oldCookieMagic)) return 0;
        } else if (cookies) {
            DWORD got=0;
            if (size>max_profile_size) throw std::runtime_error(busy);
            cookies->resize(size);
            if (!ReadFile(file.value,cookies->data(),size,&got,nullptr) || got!=size ||
                    !recognizedCookies(*cookies)) throw std::runtime_error(busy);
        } else if (!match(0,magic) && (size<legacy.size()*2 || !match(DWORD(size-legacy.size()),legacy))) return 0;
        if (prepare) {
            page_access::requirePrivate(file.value,L"LocalStorage 网站记录",true);
            if (!page_integrity::allowStorageWrites(file.value)) throw std::runtime_error(busy);
        }
        if (remove) {
            FILE_DISPOSITION_INFO disposition{TRUE};
            if (!SetFileInformationByHandle(file.value,FileDispositionInfo,&disposition,sizeof(disposition)))
                throw std::runtime_error(failed);
        }
        return size;
    }
};
#else
struct File {
    int fd=-1;
    ~File() { if (fd>=0) close(fd); }
};
struct Directory {
#ifdef __ANDROID__
    // POSIX record locks do not exclude a second worker in this process.
    // Destroy the lock descriptor before releasing this mutex.
    std::unique_lock<std::mutex> writerGuard;
#endif
    File dir, lock;
    bool open(const fs::path& path,bool writing,bool cookies=false) {
        dir.fd=::open(path.c_str(),O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
        if (dir.fd<0) {
            if (errno==ENOENT) return false;
            throw std::runtime_error(busy);
        }
        if (!writing) return true;
#ifdef __ANDROID__
        static std::mutex cookiesMutex, storageMutex;
        writerGuard=std::unique_lock<std::mutex>(cookies ? cookiesMutex : storageMutex);
#endif
        lock.fd=openat(dir.fd,cookies?cookieLock:".mmb-data.lock",O_WRONLY|O_CREAT|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK,0600);
        struct stat status{};
        struct flock range{};
        range.l_type=F_WRLCK;
        range.l_whence=SEEK_SET;
        if (lock.fd<0 || fstat(lock.fd,&status) || !S_ISREG(status.st_mode) || status.st_nlink!=1)
            throw std::runtime_error(busy);
        for (int i=0;fcntl(lock.fd,F_SETLK,&range);++i) {
#ifndef __ANDROID__
            if (!cookies) throw std::runtime_error(busy);
#endif
            if (i==100 || (errno!=EACCES && errno!=EAGAIN)) throw std::runtime_error(busy);
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
        }
        return true;
    }
    template<class Fn> void each(Fn fn) {
        File copy{dup(dir.fd)};
        if (copy.fd<0) throw std::runtime_error(busy);
        struct Stream {
            DIR* ptr;
            ~Stream() { if (ptr) closedir(ptr); }
        } stream{fdopendir(copy.fd)};
        if (!stream.ptr) throw std::runtime_error(busy);
        copy.fd=-1;
        for (;;) {
            errno=0;
            auto* entry=readdir(stream.ptr);
            if (!entry) {
                if (errno) throw std::runtime_error(busy);
                return;
            }
            fn(std::string(entry->d_name));
        }
    }
    std::uint64_t inspect(const std::string& name,bool remove,std::string* cookies=nullptr) {
        struct stat info{};
        if (fstatat(dir.fd,name.c_str(),&info,AT_SYMLINK_NOFOLLOW)) {
            if (errno==ENOENT) return 0;
            throw std::runtime_error(busy);
        }
        if (!S_ISREG(info.st_mode) || info.st_nlink!=1) {
            if (cookies) throw std::runtime_error(busy);
            return 0;
        }
        File file{openat(dir.fd,name.c_str(),O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC)};
        if (file.fd<0) {
            if (errno==ENOENT) return 0;
            throw std::runtime_error(busy);
        }
        if (fstat(file.fd,&info) || !S_ISREG(info.st_mode) || info.st_nlink!=1) {
            if (cookies) throw std::runtime_error(busy);
            return 0;
        }
        auto match=[&](off_t offset,std::string_view marker) {
            char buf[16];
            return pread(file.fd,buf,marker.size(),offset)==ssize_t(marker.size()) &&
                    std::string_view(buf,marker.size())==marker;
        };
        auto size=info.st_size;
        if (cookies) {
            if (size<0 || size>off_t(max_profile_size)) throw std::runtime_error(busy);
            cookies->resize(size);
            if (pread(file.fd,cookies->data(),size,0)!=size || !recognizedCookies(*cookies))
                throw std::runtime_error(busy);
        } else if (!match(0,magic) && (size<off_t(legacy.size()*2) || !match(size-legacy.size(),legacy))) return 0;
        if (remove) {
            struct stat current{};
            if (fstatat(dir.fd,name.c_str(),&current,AT_SYMLINK_NOFOLLOW) ||
                    info.st_dev!=current.st_dev || info.st_ino!=current.st_ino ||
                    unlinkat(dir.fd,name.c_str(),0)) throw std::runtime_error(failed);
        }
        return size;
    }
};
#endif
#ifdef __ANDROID__
#include "../android/channel-io.inc"
#endif
#include "cookie_store.inc"
#ifdef __ANDROID__
#include "../android/storage-channel.inc"
#endif
}

#ifdef _WIN32
// The host prepares only its website directory. Never lower the integrity of
// the profile itself, a linked file or an unrecognized pre-existing object.
void preparePageStorage(const fs::path& profile) {
    Directory parent,storage;
    if (!profile.is_absolute()) throw std::runtime_error(busy);
    if (!page_access::createPrivateDirectory(profile.c_str()) ||
        !parent.open(profile,false,false,Directory::Purpose::profile))
        throw std::runtime_error(busy);
    page_access::requirePrivate(parent.dir.value,L"MyMiniBrowser 配置目录",false);
    checkExistingFile(profile/L"settings.mmb",L"settings.mmb 配置文件",false);
    checkExistingFile(profile/L"settings.mmb.dav",L"settings.mmb.dav 同步记录",false);
    const auto root=profile/L"LocalStorage";
    if (!page_access::createPrivateDirectory(root.c_str()) ||
        !storage.open(root,false,false,Directory::Purpose::upgrade))
        throw std::runtime_error(busy);
    page_access::requirePrivate(storage.dir.value,L"LocalStorage 网站目录",true);
    for (auto name:{cookieLock,".mmb-data.lock"})
        checkExistingFile(root/name,L"LocalStorage 锁文件",true);
    checkExistingFile(root/cookieName,L"LocalStorage 持久 Cookie",true);
    storage.each([&](const std::string& name) {
        if (!file_origin(name).empty()) checkExistingFile(root/name,L"LocalStorage 网页存储文件",true,true);
    });
    // Create the two stable locks before the page starts. Files created
    // subsequently by a low-integrity page receive its own level by default.
    for (auto name:{cookieLock,".mmb-data.lock"}) {
        Handle file{CreateFileW((root/name).c_str(),READ_CONTROL|WRITE_OWNER|WRITE_DAC|FILE_READ_ATTRIBUTES,
            FILE_SHARE_READ|FILE_SHARE_WRITE,nullptr,OPEN_ALWAYS,FILE_FLAG_OPEN_REPARSE_POINT,nullptr)};
        BY_HANDLE_FILE_INFORMATION info{};
        if (file.value==INVALID_HANDLE_VALUE || !GetFileInformationByHandle(file.value,&info) ||
            info.nNumberOfLinks!=1 || info.nFileSizeHigh || info.nFileSizeLow ||
            (info.dwFileAttributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)))
            throw std::runtime_error(busy);
        page_access::requirePrivate(file.value,L"LocalStorage 锁文件",true);
        if (!page_integrity::allowStorageWrites(file.value)) throw std::runtime_error(busy);
    }
    // Older browser versions created medium-integrity files. Use the same
    // file type, link count and format checks as the site data manager.
    storage.each([&](const std::string& name) {
        if (name==cookieName || !file_origin(name).empty())
            storage.inspect(name,false,nullptr,true);
    });
    if (!page_integrity::allowStorageWrites(storage.dir.value,true)) throw std::runtime_error(busy);
}
#endif

#ifdef __ANDROID__
MmbStorageRecords::Exchange storageChannel(int fd) {
    if (fd<0) throw std::runtime_error("Missing storage channel");
    storageSocket=fd;
    return exchangeStorage;
}

void serveStorage(const fs::path& directory,int fd) noexcept {
    if (fd>=0 && directory.is_absolute()) serveStorageChannel(directory,fd);
}

CookieSync cookieChannel(int fd) {
    if (fd<0) throw std::runtime_error("Missing cookie channel");
    cookieSocket=fd;
    return syncCookies;
}

void serveCookies(const fs::path& directory,int fd) noexcept {
    if (fd>=0 && directory.is_absolute()) serveCookieChannel(directory,fd);
}
#else
CookieSync cookieStore(const fs::path& directory) {
    if (!directory.is_absolute()) return nullptr;
    fs::create_directories(directory);
    cookieDirectory=directory;
    return syncCookies;
}
#endif

Usage cookieScopes(const fs::path& directory) {
    return manageCookieScopes(directory,nullptr);
}

void eraseCookieScope(const fs::path& directory,const std::string& scope) {
    manageCookieScopes(directory,&scope);
}

void erasePersistentCookies(const fs::path& directory) {
    Directory dir;
    std::string contents;
    if (dir.open(directory,true,true)) dir.inspect(cookieName,true,&contents);
}

Usage list(const fs::path& directory) {
    Directory dir;
    Usage sites;
    if (dir.open(directory,false)) dir.each([&](const std::string& name) {
        auto key=file_origin(name);
        if (!key.empty()) {
            auto bytes=dir.inspect(name,false);
            if (bytes) sites[key]+=bytes;
        }
    });
    return sites;
}

void erase(const fs::path& directory,const std::string& origin) {
    // Select only matching entries from this directory. Never form a file
    // path from the user's argument. Serialize with StorageAreaImpl::commit.
    Directory dir;
    std::vector<std::string> names;
    if (!origin.empty() && dir.open(directory,true)) dir.each([&](const std::string& name) {
        if (file_origin(name)==origin) names.push_back(name);
    });
    bool removed=false;
    for (const auto& name:names) if (dir.inspect(name,true)) removed=true;
    if (!removed) throw std::runtime_error("No matching website data. Choose an origin from the site list");
}
}

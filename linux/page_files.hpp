#pragma once
#include <cerrno>
#include <cstdlib>
#include <fcntl.h>
#include <linux/landlock.h>
#include <stdexcept>
#include <string>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

namespace worker {
// Install before mbInit creates any threads. The CLI supervisor does not join
// this domain and remains responsible for settings, WebDAV and file output.
inline int restrict_page_files() {
    if (prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0))
        throw std::runtime_error("Could not drop page privilege gains");
    int abi=syscall(SYS_landlock_create_ruleset,nullptr,0,LANDLOCK_CREATE_RULESET_VERSION);
    if (abi<0 && errno!=ENOSYS && errno!=EOPNOTSUPP)
        throw std::runtime_error("Cannot query Landlock support");
    // ABI 3 covers truncate(2) as well as open-for-write and rename.
    if (abi<3) return 0;
    constexpr auto read=LANDLOCK_ACCESS_FS_READ_FILE;
    constexpr auto tree=read|LANDLOCK_ACCESS_FS_READ_DIR;
    constexpr auto store=tree|LANDLOCK_ACCESS_FS_WRITE_FILE|LANDLOCK_ACCESS_FS_TRUNCATE|
        LANDLOCK_ACCESS_FS_MAKE_REG|LANDLOCK_ACCESS_FS_MAKE_DIR|
        LANDLOCK_ACCESS_FS_REMOVE_FILE|LANDLOCK_ACCESS_FS_REMOVE_DIR;
    landlock_ruleset_attr rules{};
    rules.handled_access_fs=store|LANDLOCK_ACCESS_FS_EXECUTE|LANDLOCK_ACCESS_FS_REFER|
        LANDLOCK_ACCESS_FS_MAKE_CHAR|LANDLOCK_ACCESS_FS_MAKE_BLOCK|LANDLOCK_ACCESS_FS_MAKE_SYM|
        LANDLOCK_ACCESS_FS_MAKE_SOCK|LANDLOCK_ACCESS_FS_MAKE_FIFO;
    int fd=syscall(SYS_landlock_create_ruleset,&rules,sizeof(rules),0);
    if (fd<0) throw std::runtime_error("Cannot create page file rules");
    struct Close { int fd; ~Close() { close(fd); } } cleanup{fd};
    auto allow=[&](const char* path, unsigned long long access, bool required=false) {
        if (!path || !*path) {
            if (required) throw std::runtime_error("Missing page storage");
            return;
        }
        int flags=O_PATH|O_CLOEXEC;
        if (access==store) flags|=O_NOFOLLOW;
        if (access&LANDLOCK_ACCESS_FS_READ_DIR) flags|=O_DIRECTORY;
        int file=open(path,flags);
        if (file<0) {
            if (!required && (errno==ENOENT || errno==ENOTDIR)) return;
            throw std::runtime_error("Cannot open page file rule target");
        }
        Close release{file};
        struct stat info{};
        if (fstat(file,&info) || (access==read && S_ISDIR(info.st_mode)))
            throw std::runtime_error("Invalid page file rule target");
        landlock_path_beneath_attr attr{};
        attr.allowed_access=access;
        attr.parent_fd=file;
        if (syscall(SYS_landlock_add_rule,fd,LANDLOCK_RULE_PATH_BENEATH,&attr,0))
            throw std::runtime_error("Cannot add page file rule");
    };
    allow(std::getenv("MMB_STORAGE_DIR"),store,true);
    auto fonts=std::getenv("MMB_FONT_DIR");
    allow(fonts && *fonts ? fonts : "/usr/share/fonts",tree,true);
    for (auto dir:{"/etc/ssl/certs","/usr/share/ca-certificates","/usr/local/share/ca-certificates",
                  "/usr/share/zoneinfo"}) allow(dir,tree);
    for (auto path:{"/dev/urandom","/dev/random","/etc/localtime","/etc/hosts","/etc/resolv.conf",
                   "/etc/host.conf","/etc/nsswitch.conf","/etc/gai.conf","/etc/ssl/openssl.cnf",
                   "/proc/meminfo","/proc/cpuinfo","/proc/self/maps","/proc/self/status",
                   "/proc/self/stat","/proc/self/statm"}) allow(path,read);
    allow(std::getenv("MMB_CA_FILE"),read);
    allow(std::getenv("SSL_CERT_FILE"),read);
    if (auto dirs=std::getenv("SSL_CERT_DIR")) {
        std::string paths=dirs;
        for (size_t pos=0;pos<paths.size();) {
            auto end=paths.find(':',pos);
            allow(paths.substr(pos,end-pos).c_str(),tree);
            if (end==paths.npos) break;
            pos=end+1;
        }
    }
    if (syscall(SYS_landlock_restrict_self,fd,0))
        throw std::runtime_error("Cannot enforce page file rules");
    return abi;
}
}

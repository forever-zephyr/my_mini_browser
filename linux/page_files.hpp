#pragma once
#include "command.hpp"
#include <cerrno>
#include <cstddef>
#include <cstdint>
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
// The build machine can have older UAPI headers than the runtime kernel.
// Linux v6.12 include/uapi/linux/landlock.h appends one u64 for each
// extension. Pass only the prefix understood by the running kernel.
namespace landlock {
struct Rules { std::uint64_t handled_access_fs,handled_access_net,scoped; };
struct Port { std::uint64_t allowed_access,port; };
constexpr int net_port=2;
constexpr std::uint64_t bind_tcp=1,connect_tcp=2,abstract_unix=1,signal_scope=2;
#ifdef LANDLOCK_ACCESS_NET_BIND_TCP
static_assert(net_port==LANDLOCK_RULE_NET_PORT && bind_tcp==LANDLOCK_ACCESS_NET_BIND_TCP &&
              connect_tcp==LANDLOCK_ACCESS_NET_CONNECT_TCP && sizeof(Port)==sizeof(landlock_net_port_attr));
#endif
#ifdef LANDLOCK_SCOPE_SIGNAL
static_assert(abstract_unix==LANDLOCK_SCOPE_ABSTRACT_UNIX_SOCKET && signal_scope==LANDLOCK_SCOPE_SIGNAL &&
              offsetof(Rules,scoped)==offsetof(landlock_ruleset_attr,scoped));
#endif
}
// Install before mbInit creates any threads. The CLI supervisor does not join
// this domain and remains responsible for settings, WebDAV and file output.
inline int restrict_page(const mini::TcpPorts& ports) {
    if (prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0))
        throw std::runtime_error("Could not drop page privilege gains");
    int abi=syscall(SYS_landlock_create_ruleset,nullptr,0,LANDLOCK_CREATE_RULESET_VERSION);
    if (abi<0 && errno!=ENOSYS && errno!=EOPNOTSUPP)
        throw std::runtime_error("Cannot query Landlock support");
    if (abi<4 && ports.any())
        throw std::runtime_error("--allow-tcp-port requires Landlock ABI 4 or newer");
    // ABI 3 covers truncate(2) as well as open-for-write and rename.
    if (abi<3) return 0;
    constexpr auto read=LANDLOCK_ACCESS_FS_READ_FILE;
    constexpr auto tree=read|LANDLOCK_ACCESS_FS_READ_DIR;
    constexpr auto store=tree|LANDLOCK_ACCESS_FS_WRITE_FILE|LANDLOCK_ACCESS_FS_TRUNCATE|
        LANDLOCK_ACCESS_FS_MAKE_REG|LANDLOCK_ACCESS_FS_MAKE_DIR|
        LANDLOCK_ACCESS_FS_REMOVE_FILE|LANDLOCK_ACCESS_FS_REMOVE_DIR;
    landlock::Rules rules{};
    rules.handled_access_fs=store|LANDLOCK_ACCESS_FS_EXECUTE|LANDLOCK_ACCESS_FS_REFER|
        LANDLOCK_ACCESS_FS_MAKE_CHAR|LANDLOCK_ACCESS_FS_MAKE_BLOCK|LANDLOCK_ACCESS_FS_MAKE_SYM|
        LANDLOCK_ACCESS_FS_MAKE_SOCK|LANDLOCK_ACCESS_FS_MAKE_FIFO;
    size_t bytes=offsetof(landlock::Rules,handled_access_net);
    if (abi>=4) {
        bytes=offsetof(landlock::Rules,scoped);
        rules.handled_access_net=landlock::bind_tcp;
        if (ports.any()) rules.handled_access_net|=landlock::connect_tcp;
    }
    if (abi>=6) {
        bytes=sizeof(rules);
        rules.scoped=landlock::abstract_unix|landlock::signal_scope;
    }
    int fd=syscall(SYS_landlock_create_ruleset,&rules,bytes,0);
    if (fd<0) throw std::runtime_error("Cannot create page restrictions");
    struct Close { int fd; ~Close() { close(fd); } } cleanup{fd};
    if (ports.any()) for (size_t port=1;port<ports.size();++port) {
        if (!ports[port]) continue;
        landlock::Port attr{landlock::connect_tcp,port};
        if (syscall(SYS_landlock_add_rule,fd,landlock::net_port,&attr,0))
            throw std::runtime_error("Cannot add page TCP port rule");
    }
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
        throw std::runtime_error("Cannot enforce page restrictions");
    return abi;
}
}

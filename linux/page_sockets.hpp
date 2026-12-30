#pragma once
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <linux/audit.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <netinet/in.h>
#include <stdexcept>
#include <sys/socket.h>
#include <sys/syscall.h>
#include <unistd.h>

namespace worker {
// Called after restrict_page sets no_new_privs, before creating engine threads.
// Preserve the host channel and local socket pairs used by the engine. Only
// new network sockets are affected. Landlock separately handles TCP ports.
inline void tcp_only() {
#if defined(__x86_64__) && !defined(__ILP32__)
    constexpr unsigned deny=SECCOMP_RET_ERRNO|EACCES;
    // socket(2) takes three int arguments. On x86-64 the low word of each
    // seccomp_data argument is at the beginning of its 64-bit slot.
    constexpr unsigned load=BPF_LD|BPF_W|BPF_ABS;
    constexpr unsigned equal=BPF_JMP|BPF_JEQ|BPF_K;
    constexpr unsigned ret=BPF_RET|BPF_K;
    sock_filter filter[]={
        BPF_STMT(load,offsetof(seccomp_data,arch)),
        BPF_JUMP(equal,AUDIT_ARCH_X86_64,1,0),
        BPF_STMT(ret,deny),
        BPF_STMT(load,offsetof(seccomp_data,nr)),
        BPF_JUMP(BPF_JMP|BPF_JSET|BPF_K,__X32_SYSCALL_BIT,0,1),
        BPF_STMT(ret,deny),
        // Keep socket creation on the filtered syscall path.
        BPF_JUMP(equal,SYS_io_uring_setup,0,1),
        BPF_STMT(ret,deny),
        BPF_JUMP(equal,SYS_io_uring_enter,0,1),
        BPF_STMT(ret,deny),
        BPF_JUMP(equal,SYS_io_uring_register,0,1),
        BPF_STMT(ret,deny),

        BPF_JUMP(equal,SYS_socketpair,0,4),
        BPF_STMT(load,offsetof(seccomp_data,args[0])),
        BPF_JUMP(equal,AF_UNIX,1,0),
        BPF_STMT(ret,deny),
        BPF_STMT(ret,SECCOMP_RET_ALLOW),
        BPF_JUMP(equal,SYS_socket,1,0),
        BPF_STMT(ret,SECCOMP_RET_ALLOW),

        BPF_STMT(load,offsetof(seccomp_data,args[0])),
        BPF_JUMP(equal,AF_INET,2,0),
        BPF_JUMP(equal,AF_INET6,1,0),
        BPF_STMT(ret,deny),
        BPF_STMT(load,offsetof(seccomp_data,args[1])),
        BPF_STMT(BPF_ALU|BPF_AND|BPF_K,~std::uint32_t(SOCK_CLOEXEC|SOCK_NONBLOCK)),
        BPF_JUMP(equal,SOCK_STREAM,1,0),
        BPF_STMT(ret,deny),
        BPF_STMT(load,offsetof(seccomp_data,args[2])),
        BPF_JUMP(equal,0,2,0),
        BPF_JUMP(equal,IPPROTO_TCP,1,0),
        BPF_STMT(ret,deny),
        BPF_STMT(ret,SECCOMP_RET_ALLOW),
    };
    sock_fprog program{static_cast<unsigned short>(sizeof(filter)/sizeof(filter[0])),filter};
    if (syscall(SYS_seccomp,SECCOMP_SET_MODE_FILTER,SECCOMP_FILTER_FLAG_TSYNC,&program)!=0)
        throw std::runtime_error("Cannot install --tcp-only page socket restrictions");
#else
    throw std::runtime_error("--tcp-only requires Linux x86-64 seccomp");
#endif
}
}

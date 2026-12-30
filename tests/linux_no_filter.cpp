// Emulate a host which disallows installing seccomp filters. This test
// launcher is separate from the unmodified CLI and applies only to its tree.
#include <cerrno>
#include <cstddef>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>

int main(int argc,char** argv) {
    if (argc<2) return 125;
    sock_filter filter[]={
        BPF_STMT(BPF_LD|BPF_W|BPF_ABS,offsetof(seccomp_data,nr)),
        BPF_JUMP(BPF_JMP|BPF_JEQ|BPF_K,SYS_seccomp,0,1),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ERRNO|EACCES),
        BPF_STMT(BPF_RET|BPF_K,SECCOMP_RET_ALLOW)
    };
    sock_fprog program{static_cast<unsigned short>(sizeof(filter)/sizeof(filter[0])),filter};
    if (prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0) ||
        syscall(SYS_seccomp,SECCOMP_SET_MODE_FILTER,0,&program)) return 125;
    execv(argv[1],argv+1);
    return 126;
}

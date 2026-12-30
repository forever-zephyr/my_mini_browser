// PID 1 in a disposable initramfs. No shell or external network.
#define _GNU_SOURCE
#include <fcntl.h>
#include <grp.h>
#include <net/if.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

static void check(int rc, const char *what) {
    if (rc >= 0) return;
    perror(what);
    _exit(1);
}

int main(void) {
    if (getpid() != 1 || getuid() != 0) return 1;
    check(mount("devtmpfs", "/dev", "devtmpfs", 0, NULL), "devtmpfs");
    int console = open("/dev/console", O_RDWR);
    for (int i = 0; i <= 2; i++) check(dup2(console, i), "console");
    if (console > 2) close(console);
    check(mount("proc", "/proc", "proc", 0, NULL), "proc");
    check(mount("sysfs", "/sys", "sysfs", 0, NULL), "sysfs");
    mkdir("/dev/pts", 0755);
    check(mount("devpts", "/dev/pts", "devpts", 0, "ptmxmode=0666"), "devpts");
    mkdir("/dev/shm", 0755);
    check(mount("tmpfs", "/dev/shm", "tmpfs", 0, "mode=1777"), "shm");
    check(chmod("/tmp", 01777), "tmp");
    check(chown("/work", 1000, 1000), "work");
    int fd = socket(AF_INET, SOCK_DGRAM, 0);
    struct ifreq lo = {.ifr_name = "lo"};
    check(ioctl(fd, SIOCGIFFLAGS, &lo), "read lo");
    lo.ifr_flags |= IFF_UP;
    check(ioctl(fd, SIOCSIFFLAGS, &lo), "enable lo");
    close(fd);
    pid_t pid = fork();
    check(pid, "fork");
    if (!pid) {
        check(setgroups(0, NULL), "groups");
        check(setgid(1000), "gid");
        check(setuid(1000), "uid");
        check(chdir("/work"), "chdir");
        char *env[] = {"HOME=/work", "LANG=C.UTF-8", "PATH=/usr/bin", "PYTHONDONTWRITEBYTECODE=1", NULL};
        execle("/usr/bin/python3", "python3", "-u", "-S", "/tests/check.py", (char *)NULL, env);
        check(-1, "exec python");
    }
    int status;
    check(waitpid(pid, &status, 0), "wait");
    if (WIFEXITED(status) && WEXITSTATUS(status) == 0)
        puts("MMB guest verification passed");
    else
        printf("Guest suite failed with wait status %d\n", status);
    fflush(stdout);
    check(reboot(RB_AUTOBOOT), "reboot");
    return 1;
}

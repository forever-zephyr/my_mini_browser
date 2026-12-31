// The ordinary APK names each atomic replacement with getpid() and a serial.
// Watch only these renames on our disposable emulator. Never read file data.
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/system_properties.h>
#include <unistd.h>

#if !defined(__ANDROID__) || !defined(__x86_64__)
#error Only build for the Actions emulator
#endif

int main(int argc, char **argv) {
    int storage = argc == 2 && !strcmp(argv[1], "storage");
    if (argc != 1 && !storage) return 1;
    char qemu[PROP_VALUE_MAX];
    if (getuid() || __system_property_get("ro.kernel.qemu", qemu) != 1 || strcmp(qemu, "1")) return 1;
    int fd = inotify_init1(IN_CLOEXEC);
    if (fd < 0 || inotify_add_watch(fd, "/data/user/0/org.minibrowser.mmb.dev/files",
                                    IN_MOVED_FROM | IN_MOVED_TO) < 0) return 2;
    struct pollfd wait[] = {{fd, POLLIN, 0}, {STDIN_FILENO, POLLIN, 0}};
    unsigned cookie = 0, pid = 0, serial;
    puts("ready");
    fflush(stdout);
    for (;;) {
        if (poll(wait, 2, 360000) < 1) return 3;
        if (wait[0].revents & POLLIN) {
            _Alignas(struct inotify_event) char buf[4096];
            ssize_t count = read(fd, buf, sizeof(buf));
            if (count < 1) return 4;
            for (ssize_t pos = 0; pos < count;) {
                struct inotify_event *event = (struct inotify_event *)(buf + pos);
                pos += sizeof(*event) + event->len;
                if (!event->len || (event->mask & (IN_Q_OVERFLOW | IN_IGNORED))) return 5;
                if (event->mask & IN_MOVED_FROM) {
                    const char *format = storage ? ".mmb-site.tmp.%u.%u" : "persistent.cookies.tmp.%u.%u";
                    if (sscanf(event->name, format, &pid, &serial) != 2) pid = 0;
                    cookie = event->cookie;
                }
                size_t length = strlen(event->name);
                int match = storage ? (length > 9 && !strcmp(event->name+length-9, ".localsto"))
                                    : !strcmp(event->name, "persistent.cookies");
                if ((event->mask & IN_MOVED_TO) && match) {
                    if (!cookie || cookie != event->cookie) return 6;
                    // Zero denotes an older build's unidentifiable temporary name.
                    printf("%u\n", pid);
                    fflush(stdout);
                    cookie = pid = 0;
                }
            }
        } else if (wait[1].revents) {
            return 0;
        } else return 7;
    }
}

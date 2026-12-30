// Runs only in the disposable API 34 x86_64 emulator. No path or size from
// the command line. The open descriptor is the sole owner of the reservation.
#include <fcntl.h>
#include <inttypes.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/system_properties.h>
#include <unistd.h>

#if !defined(__ANDROID__) || !defined(__x86_64__)
#error Only build for the Actions emulator
#endif

static int property(const char *key, const char *expected) {
    char value[PROP_VALUE_MAX];
    return __system_property_get(key, value) > 0 && !strcmp(value, expected);
}

static uint64_t available(int fd) {
    struct statvfs fs;
    if (fstatvfs(fd, &fs)) exit(10);
    return (uint64_t)fs.f_bavail * fs.f_frsize;
}

int main(void) {
    const uint64_t mib = 1024 * 1024;
    const char *profile = "/data/user/0/org.minibrowser.mmb.dev/files";
    struct stat directory, file;
    struct statvfs fs;
    if (getuid() || !property("ro.kernel.qemu", "1") || !property("ro.debuggable", "1") ||
        !property("ro.build.version.sdk", "34") || stat(profile, &directory) ||
        !S_ISDIR(directory.st_mode) || directory.st_uid < 10000) return 1;
    char name[] = "/data/local/tmp/mmb-space-XXXXXX";
    int fd = mkstemp(name);
    if (fd < 0 || unlink(name) || fstat(fd, &file) || file.st_nlink ||
        file.st_dev != directory.st_dev || fstatvfs(fd, &fs)) return 2;
    uint64_t capacity = (uint64_t)fs.f_blocks * fs.f_frsize, start = available(fd);
    fprintf(stderr, "AVD data volume capacity %" PRIu64 " available %" PRIu64 "\n", capacity, start);
    if (capacity > 8 * 1024 * mib || start < 128 * mib || start > capacity) return 3;
    signal(SIGALRM, SIG_DFL);
    alarm(75);
    // Android may reclaim cached files while the exit dialog is being opened.
    // Allow one bounded adjustment just before the user retries, under the
    // same alarm. Never keep allocating in response to background cleanup.
    uint64_t reserved = 0;
    for (int attempt = 0; attempt < 2; ++attempt) {
        uint64_t free_bytes = available(fd);
        if (free_bytes > 4 * mib) {
            uint64_t extra = free_bytes - 4 * mib;
            if (extra > capacity - reserved) return 3;
            int error = posix_fallocate(fd, (off_t)reserved, (off_t)extra);
            if (error) { fprintf(stderr, "AVD reservation: %s\n", strerror(error)); return 4; }
            reserved += extra;
        }
        uint64_t remaining = available(fd);
        printf("remaining %" PRIu64 "\n", remaining);
        fflush(stdout);
        if (remaining < mib || remaining >= 6 * mib) return 5;
        char command;
        if (read(STDIN_FILENO, &command, 1) != 1) return 6;
        if (command == 'r') break;
        if (command != 'c' || attempt != 0) return 6;
    }
    uint64_t before = available(fd);
    if (close(fd) || statvfs(profile, &fs)) return 7;
    uint64_t after = (uint64_t)fs.f_bavail * fs.f_frsize;
    printf("release %" PRIu64 " %" PRIu64 "\n", before, after);
    return before < 6 * mib && after >= 64 * mib ? 0 : 8;
}

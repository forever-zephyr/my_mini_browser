// Linux sync_file descriptors are readable once every point has signalled.
#include <cerrno>
#include <linux/sync_file.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <vector>
static int wait_for_fence(int fd, int timeout) {
    pollfd descriptor{fd, POLLIN, 0};
    int result;
    do {
        result = poll(&descriptor, 1, timeout);
    } while (result < 0 && errno == EINTR);
    return result == 1 && (descriptor.revents & POLLIN) &&
        !(descriptor.revents & (POLLERR | POLLNVAL)) ? 0 : -1;
}

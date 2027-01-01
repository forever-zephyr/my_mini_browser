"""Route Android page-engine shared memory through the embedding host."""


def replace_once(code, old, new):
    if code.count(old) != 1:
        raise RuntimeError("Review Android shared memory at " + old.splitlines()[0])
    return code.replace(old, new)


def apply(patch):
    def region(code):
        callbacks = """#include <cstddef>

namespace {
using MmbAllocateSharedMemory = int (*)(size_t);
using MmbProtectSharedMemory = bool (*)(int);
using MmbSharedMemorySize = size_t (*)(int);
MmbAllocateSharedMemory mmb_allocate_shared_memory = nullptr;
MmbProtectSharedMemory mmb_protect_shared_memory = nullptr;
MmbSharedMemorySize mmb_shared_memory_size = nullptr;
}

extern "C" void mmbSetPageSharedMemoryCallbacks(MmbAllocateSharedMemory allocate,
    MmbProtectSharedMemory protect, MmbSharedMemorySize size)
{
    mmb_allocate_shared_memory = allocate;
    mmb_protect_shared_memory = protect;
    mmb_shared_memory_size = size;
}

"""
        code = replace_once(code, '#include "base/memory/platform_shared_memory_region.h"\n',
                            '#include "base/memory/platform_shared_memory_region.h"\n\n' + callbacks)
        code = replace_once(code, """    CHECK_NE(mode, Mode::kReadOnly) << "Creating a region in read-only mode will "
                                       "lead to this region being non-modifiable";

    // This function theoretically can block on the disk, but realistically""", """    CHECK_NE(mode, Mode::kReadOnly) << "Creating a region in read-only mode will "
                                       "lead to this region being non-modifiable";

    // The APK registers all three callbacks before starting Blink. Once
    // registered, an allocation failure must not fall back to a filesystem
    // path that an isolated page process could access unexpectedly.
    if (mmb_allocate_shared_memory) {
        if (!mmb_protect_shared_memory || !mmb_shared_memory_size)
            return {};
        ScopedFD fd(mmb_allocate_shared_memory(size));
        if (!fd.is_valid() || mmb_shared_memory_size(fd.get()) != size)
            return {};
        ScopedFD readonly_fd;
        if (mode == Mode::kWritable) {
            readonly_fd.reset(HANDLE_EINTR(dup(fd.get())));
            if (!readonly_fd.is_valid())
                return {};
        }
        return PlatformSharedMemoryRegion({ std::move(fd), std::move(readonly_fd) },
            mode, size, UnguessableToken::Create());
    }

    // This function theoretically can block on the disk, but realistically""")
        code = replace_once(code, """    handle_.fd.reset(handle_.readonly_fd.release());
    mode_ = Mode::kReadOnly;
    return true;""", """    if (mmb_protect_shared_memory &&
        (!mmb_shared_memory_size || mmb_shared_memory_size(handle_.fd.get()) != size_ ||
         !mmb_protect_shared_memory(handle_.fd.get()))) {
        handle_.fd.reset();
        handle_.readonly_fd.reset();
        return false;
    }

    handle_.fd.reset(handle_.readonly_fd.release());
    mode_ = Mode::kReadOnly;
    return true;""")
        code = replace_once(code, """#if !BUILDFLAG(IS_NACL)
    if (!CheckFDAccessMode(handle.fd, mode == Mode::kReadOnly ? O_RDONLY : O_RDWR)) {""", """#if !BUILDFLAG(IS_NACL)
    // Android anonymous shared-memory descriptors remain O_RDWR even after
    // their region protection has been reduced. Validate size and protection
    // instead of applying the ordinary file access-mode check to those FDs.
    if (mmb_shared_memory_size && mmb_shared_memory_size(handle.fd) == size) {
        if (mode == Mode::kWritable)
            return handle.readonly_fd >= 0 && mmb_shared_memory_size(handle.readonly_fd) == size;
        if (handle.readonly_fd != -1)
            return false;
        return mode != Mode::kReadOnly ||
            (mmb_protect_shared_memory && mmb_protect_shared_memory(handle.fd));
    }

    if (!CheckFDAccessMode(handle.fd, mode == Mode::kReadOnly ? O_RDONLY : O_RDWR)) {""")
        return code

    patch("base/memory/platform_shared_memory_region_posix.cc", region)

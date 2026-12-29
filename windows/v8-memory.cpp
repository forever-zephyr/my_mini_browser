// Compile this unit with the same layout and feature macros as the V8 archive.
#include "src/flags/flags.h"
#include <windows.h>
#include <cstdio>

extern "C" bool checkFlagPages(bool initialized, bool verbose) {
    auto* flags = &v8::internal::v8_flags;
    MEMORY_BASIC_INFORMATION info{};
    if (!VirtualQuery(flags, &info, sizeof(info))) return false;
    if (verbose) std::fprintf(stderr, "V8 flags protection %lx, initialized=%d\n", info.Protect, initialized);
    if (initialized) return info.Protect == PAGE_READONLY;

    // A packed PE can leave writable data executable. Remove execute access
    // solely from V8's page-aligned flag storage before V8 freezes it.
    if (info.Protect == PAGE_EXECUTE_READWRITE || info.Protect == PAGE_EXECUTE_WRITECOPY) {
        DWORD previous = 0;
        if (!VirtualProtect(flags, sizeof(*flags), PAGE_READWRITE, &previous)) return false;
        if (!VirtualQuery(flags, &info, sizeof(info))) return false;
    }
    return info.Protect == PAGE_READWRITE || info.Protect == PAGE_WRITECOPY;
}

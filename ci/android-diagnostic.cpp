// Developer APK only. Preserve abort() semantics and report up to 32 native
// code offsets, including when the emulator tombstone contains translator frames.
#include <android/log.h>
#include <cstdint>
#include <dlfcn.h>
#include <unwind.h>

extern "C" [[noreturn]] void __real_abort();

static _Unwind_Reason_Code frame(_Unwind_Context* context, void* user) {
    auto& left = *static_cast<int*>(user);
    if (!left--) return _URC_END_OF_STACK;
    auto pc = _Unwind_GetIP(context);
    Dl_info info{};
    if (pc && dladdr(reinterpret_cast<void*>(pc), &info) && info.dli_fbase) {
        auto offset = pc - reinterpret_cast<uintptr_t>(info.dli_fbase);
        __android_log_print(ANDROID_LOG_ERROR, "MiniBrowser", "native frame %s + 0x%lx",
                            info.dli_fname, static_cast<unsigned long>(offset));
    }
    return _URC_NO_REASON;
}

extern "C" [[noreturn]] void __wrap_abort() {
    int limit = 32;
    _Unwind_Backtrace(frame, &limit);
    __real_abort();
}

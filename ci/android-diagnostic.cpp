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

#ifdef MMB_TRACE_MUTEX
// Optional CI diagnostics. The translator's abort stack can contain only
// system frames. Remember recent successful destroys and collect the caller
// before entering libc. Never dereference the mutex or change libc's result.
#include <atomic>
#include <pthread.h>
namespace {
std::atomic<pthread_mutex_t*> retired[65521]{};
auto& slot(pthread_mutex_t* mutex) {
    return retired[(reinterpret_cast<uintptr_t>(mutex) >> 3) % 65521];
}
}
extern "C" int __real_pthread_mutex_init(pthread_mutex_t*, const pthread_mutexattr_t*);
extern "C" int __real_pthread_mutex_destroy(pthread_mutex_t*);
extern "C" int __real_pthread_mutex_trylock(pthread_mutex_t*);
extern "C" int __wrap_pthread_mutex_init(pthread_mutex_t* mutex, const pthread_mutexattr_t* attr) {
    int status = __real_pthread_mutex_init(mutex, attr);
    auto* expected = mutex;
    if (!status) slot(mutex).compare_exchange_strong(expected, nullptr);
    return status;
}
extern "C" int __wrap_pthread_mutex_destroy(pthread_mutex_t* mutex) {
    int status = __real_pthread_mutex_destroy(mutex);
    if (!status) slot(mutex).store(mutex);
    return status;
}
extern "C" int __wrap_pthread_mutex_trylock(pthread_mutex_t* mutex) {
    auto* expected = mutex;
    if (slot(mutex).load(std::memory_order_relaxed) == mutex &&
        slot(mutex).compare_exchange_strong(expected, nullptr)) {
        int limit = 32;
        __android_log_print(ANDROID_LOG_ERROR, "MiniBrowser", "Checking recently retired mutex address");
        _Unwind_Backtrace(frame, &limit);
    }
    return __real_pthread_mutex_trylock(mutex);
}
#endif

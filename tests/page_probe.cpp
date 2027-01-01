#include "../android/page_probe.hpp"

#include <cassert>
#include <cstdint>

using namespace mini::page_probe;

int main() {
#if defined(__ANDROID__) && defined(__aarch64__)
    // Bionic requires a 64-byte TLS alignment for static ARM64 executables.
    alignas(64) static thread_local volatile unsigned char tls_alignment = 1;
    assert(tls_alignment == 1);
#endif
    Record failed{};
    initialize(&failed);
    Snapshot first{};
    assert(read(&failed, first));
    assert(first.pid == 0 && first.phase == Phase::host_created &&
           first.failure == Phase{} && !first.clean);
    assert(set_pid(&failed, 4242));
    assert(set_pid(&failed, 4242));
    assert(!set_pid(&failed, 4243));
    assert(advance(&failed, Phase::native_entered));
    assert(advance(&failed, Phase::trust_mapped));
    assert(!advance(&failed, Phase::native_entered));
    assert(fail(&failed, Phase::channels_attached));
    assert(!fail(&failed, Phase::engine_initialized));
    assert(!advance(&failed, Phase::channels_attached));
    assert(!finish(&failed));
    Snapshot stopped{};
    assert(read(&failed, stopped));
    assert(stopped.pid == 4242 && stopped.phase == Phase::trust_mapped &&
           stopped.failure == Phase::channels_attached && !stopped.clean);

    Record complete{};
    initialize(&complete);
    assert(set_pid(&complete, 7));
    for (std::uint32_t phase = number(Phase::native_entered);
         phase <= number(Phase::engine_uninitialized); ++phase)
        assert(advance(&complete, static_cast<Phase>(phase)));
    assert(finish(&complete));
    assert(!fail(&complete, Phase::engine_uninitialized));
    assert(!advance(&complete, Phase::engine_uninitialized));
    Snapshot done{};
    assert(read(&complete, done));
    assert(done.pid == 7 && done.phase == Phase::engine_uninitialized &&
           done.failure == Phase{} && done.clean);

    Record damaged{};
    initialize(&damaged);
    damaged.magic ^= 1;
    assert(!read(&damaged, done));
    initialize(&damaged);
    damaged.version++;
    assert(!read(&damaged, done));
    initialize(&damaged);
    damaged.size--;
    assert(!read(&damaged, done));
    initialize(&damaged);
    __atomic_store_n(&damaged.state, state(99), __ATOMIC_RELEASE);
    assert(!read(&damaged, done));
    initialize(&damaged);
    __atomic_store_n(&damaged.state,
                     state(number(Phase::host_created), clean_terminal), __ATOMIC_RELEASE);
    assert(!read(&damaged, done));
}

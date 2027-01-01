#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace mini::page_probe {

constexpr std::uint32_t magic = 0x50424d4d; // "MMBP" in little-endian memory.
constexpr std::uint16_t version = 1;
constexpr std::uint32_t clean_terminal = 0xffffffffu;

enum class Phase : std::uint32_t {
    host_created = 1,
    native_entered = 2,
    trust_mapped = 3,
    channels_attached = 4,
    engine_initialized = 5,
    web_view_created = 6,
    message_loop_running = 7,
    message_loop_exited = 8,
    web_view_destroyed = 9,
    engine_uninitialized = 10,
};

// The phase and terminal condition share one atomic word so a failure or clean
// exit cannot race with a later phase update. The host maps the same 64 bytes
// read-only; no page address, content or profile data is recorded here.
struct alignas(8) Record {
    std::uint32_t magic;
    std::uint16_t version;
    std::uint16_t size;
    std::uint32_t pid;
    std::uint32_t reserved0;
    std::uint64_t state;
    std::uint32_t reserved[10];
};
static_assert(sizeof(Record) == 64);
static_assert(alignof(Record) >= alignof(std::uint64_t));

struct Snapshot {
    std::uint32_t pid{};
    Phase phase{};
    Phase failure{};
    bool clean{};
};

constexpr std::uint32_t number(Phase phase) {
    return static_cast<std::uint32_t>(phase);
}

constexpr bool known_phase(std::uint32_t value) {
    return value >= number(Phase::host_created) &&
           value <= number(Phase::engine_uninitialized);
}

constexpr std::uint64_t state(std::uint32_t phase, std::uint32_t terminal = 0) {
    return (static_cast<std::uint64_t>(terminal) << 32) | phase;
}

inline bool valid(const Record* record) {
    if (!record) return false;
    const auto observed = __atomic_load_n(&record->magic, __ATOMIC_ACQUIRE);
    return observed == magic && record->version == version && record->size == sizeof(Record);
}

inline void initialize(Record* record) {
    std::memset(record, 0, sizeof(*record));
    record->version = version;
    record->size = sizeof(Record);
    __atomic_store_n(&record->state, state(number(Phase::host_created)), __ATOMIC_RELAXED);
    __atomic_store_n(&record->magic, magic, __ATOMIC_RELEASE);
}

inline bool set_pid(Record* record, std::uint32_t pid) {
    if (!valid(record) || !pid) return false;
    std::uint32_t expected = 0;
    return __atomic_compare_exchange_n(&record->pid, &expected, pid, false,
                                       __ATOMIC_RELEASE, __ATOMIC_ACQUIRE) || expected == pid;
}

inline bool advance(Record* record, Phase next) {
    if (!valid(record) || !known_phase(number(next))) return false;
    auto observed = __atomic_load_n(&record->state, __ATOMIC_ACQUIRE);
    for (;;) {
        const auto phase = static_cast<std::uint32_t>(observed);
        const auto terminal = static_cast<std::uint32_t>(observed >> 32);
        if (terminal || number(next) <= phase) return false;
        const auto desired = state(number(next));
        if (__atomic_compare_exchange_n(&record->state, &observed, desired, true,
                                        __ATOMIC_RELEASE, __ATOMIC_ACQUIRE)) return true;
    }
}

inline bool fail(Record* record, Phase attempted) {
    const auto failure = number(attempted);
    if (!valid(record) || failure < number(Phase::native_entered) || !known_phase(failure)) return false;
    auto observed = __atomic_load_n(&record->state, __ATOMIC_ACQUIRE);
    for (;;) {
        if (static_cast<std::uint32_t>(observed >> 32)) return false;
        const auto desired = state(static_cast<std::uint32_t>(observed), failure);
        if (__atomic_compare_exchange_n(&record->state, &observed, desired, true,
                                        __ATOMIC_RELEASE, __ATOMIC_ACQUIRE)) return true;
    }
}

inline bool finish(Record* record) {
    if (!valid(record)) return false;
    auto observed = __atomic_load_n(&record->state, __ATOMIC_ACQUIRE);
    for (;;) {
        if (static_cast<std::uint32_t>(observed) != number(Phase::engine_uninitialized) ||
            static_cast<std::uint32_t>(observed >> 32)) return false;
        const auto desired = state(number(Phase::engine_uninitialized), clean_terminal);
        if (__atomic_compare_exchange_n(&record->state, &observed, desired, true,
                                        __ATOMIC_RELEASE, __ATOMIC_ACQUIRE)) return true;
    }
}

inline bool read(const Record* record, Snapshot& result) {
    if (!valid(record)) return false;
    const auto observed = __atomic_load_n(&record->state, __ATOMIC_ACQUIRE);
    const auto phase = static_cast<std::uint32_t>(observed);
    const auto terminal = static_cast<std::uint32_t>(observed >> 32);
    if (!known_phase(phase) || (terminal && terminal != clean_terminal &&
                                (terminal < number(Phase::native_entered) || !known_phase(terminal))))
        return false;
    if (terminal == clean_terminal && phase != number(Phase::engine_uninitialized)) return false;
    result.pid = __atomic_load_n(&record->pid, __ATOMIC_ACQUIRE);
    result.phase = static_cast<Phase>(phase);
    result.failure = terminal && terminal != clean_terminal ? static_cast<Phase>(terminal) : Phase{};
    result.clean = terminal == clean_terminal;
    return true;
}

} // namespace mini::page_probe

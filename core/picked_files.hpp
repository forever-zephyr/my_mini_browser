#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string_view>

// Only the two native hosts can create this payload. Each record is a pair
// of little-endian uint32 lengths, a UTF-8 basename and the actual contents.
// Cancellation has no records. A zero-length file still has a name.
namespace mini::picked {
inline constexpr std::size_t count = 16, nameLimit = 1024, byteLimit = 16 * 1024 * 1024;
inline constexpr std::size_t packetLimit = byteLimit + count * (8 + nameLimit);

inline bool validName(std::string_view name) {
    if (name.empty() || name.size()>nameLimit || name=="." || name=="..") return false;
    for (unsigned char c:name) if (c<32 || c==127 || c=='/' || c=='\\') return false;
    return true;
}

template<class Add>
bool decode(std::string_view packet,bool multiple,Add add) {
    if (packet.empty() || packet.size()>packetLimit) return false;
    std::size_t remaining=byteLimit, n=0;
    while (!packet.empty()) {
        if (++n>(multiple?count:1) || packet.size()<8) return false;
        std::uint32_t lengths[2];
        std::memcpy(lengths,packet.data(),8);
        packet.remove_prefix(8);
        if (lengths[0]>packet.size()) return false;
        const auto name=packet.substr(0,lengths[0]);
        packet.remove_prefix(lengths[0]);
        if (!validName(name) || lengths[1]>remaining || lengths[1]>packet.size() ||
                !add(name,packet.substr(0,lengths[1]))) return false;
        packet.remove_prefix(lengths[1]);
        remaining-=lengths[1];
    }
    return true;
}
}

extern "C" int mmbPendingFiles(char* origin, std::size_t capacity, bool* multiple);
extern "C" void mmbAnswerFiles(int request, const void* bytes, std::size_t size);

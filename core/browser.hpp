#pragma once
#include <algorithm>
#include <charconv>
#include <string>
#include <string_view>

namespace mini {
inline constexpr char version[] = "0.1.0-dev";
inline constexpr std::size_t max_attachment_size = 16 * 1024 * 1024;

inline bool valid_utf8(std::string_view text) {
    for (std::size_t i = 0; i < text.size();) {
        unsigned char a = text[i++];
        if (a < 128) continue;
        if (a < 0xc2 || a > 0xf4) return false;
        unsigned extra = a < 0xe0 ? 1 : a < 0xf0 ? 2 : 3;
        if (text.size() - i < extra) return false;
        unsigned char b = text[i];
        if ((a == 0xe0 && b < 0xa0) || (a == 0xed && b >= 0xa0) ||
            (a == 0xf0 && b < 0x90) || (a == 0xf4 && b >= 0x90)) return false;
        while (extra--) if ((text[i++] & 0xc0) != 0x80) return false;
    }
    return true;
}

inline bool valid_port(std::string_view port) {
    if (port.empty() || port.size() > 5) return false;
    unsigned number{};
    auto rc = std::from_chars(port.data(), port.data() + port.size(), number);
    return rc.ec == std::errc{} && rc.ptr == port.data() + port.size() && number && number <= 65535;
}

// Keep the address field restricted to network URLs. Never pass arbitrary
// script, shell or filesystem schemes from this field into the engine.
inline std::string address(std::string_view value) {
    while (!value.empty() && value.front() == ' ') value.remove_prefix(1);
    while (!value.empty() && value.back() == ' ') value.remove_suffix(1);
    if (value.empty() || value.size() > 8192 || !valid_utf8(value)) return {};
    for (unsigned char c : value)
        if (c <= 32 || c == 127 || c == '\\') return {};
    std::string result(value);
    auto colon = result.find(':');
    auto boundary = value.find_first_of("/?#");
    const auto host_part = value.substr(0, boundary);
    bool with_port = (host_part.starts_with("[") || host_part.starts_with("localhost:") ||
                      host_part.substr(0, colon).find('.') != std::string_view::npos) &&
                     colon < host_part.size() && !value.substr(colon).starts_with("://");
    if (!with_port && colon != std::string::npos && colon < boundary) {
        auto scheme = result.substr(0, colon);
        for (auto& c : scheme)
            if (c >= 'A' && c <= 'Z') c += 'a' - 'A';
        if ((scheme != "http" && scheme != "https") || value.substr(colon, 3) != "://") return {};
        result.replace(0, colon, scheme);
    } else {
        result.insert(0, "https://");
    }
    const auto host = result.find("://") + 3;
    const auto end = result.find_first_of("/?#", host);
    const auto authority = result.substr(host, end - host);
    if (authority.empty() || authority.front() == ':' || authority.find_first_of("@%<>\"^|") != std::string::npos) return {};
    if (authority.front() == '[') {
        const auto close = authority.find(']');
        if (close == std::string::npos || close < 3 || authority.find(':') >= close ||
            authority.substr(1, close - 1).find_first_not_of("0123456789abcdefABCDEF:.") != std::string::npos) return {};
        if (close + 1 < authority.size() && (authority[close+1] != ':' || !valid_port(authority.substr(close+2)))) return {};
    } else {
        if (authority.find_first_of("[]") != std::string::npos) return {};
        auto split = authority.find(':');
        if (split != std::string::npos && !valid_port(authority.substr(split + 1))) return {};
    }
    if (result.size() > 8192) return {};
    return result;
}
}

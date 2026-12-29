#pragma once
#include <algorithm>
#include <string>
#include <string_view>

namespace mini {
inline constexpr char version[] = "0.1.0-dev";

// Keep the address field restricted to network URLs. Never pass arbitrary
// script, shell or filesystem schemes from this field into the engine.
inline std::string address(std::string_view value) {
    while (!value.empty() && value.front() == ' ') value.remove_prefix(1);
    while (!value.empty() && value.back() == ' ') value.remove_suffix(1);
    if (value.empty() || value.size() > 8192) return {};
    for (unsigned char c : value)
        if (c <= 32 || c == 127 || c == '\\') return {};
    std::string result(value);
    auto colon = result.find(':');
    if (colon != std::string::npos && colon < result.find_first_of("/?#")) {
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
    if (authority.empty() || authority.front() == ':' || authority.find('@') != std::string::npos) return {};
    return result;
}
}

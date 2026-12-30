#pragma once
#include "command.hpp"
#include <atomic>
#include <cstdlib>
#define CURL_STATICLIB
#include <curl/curl.h>

extern "C" void mmbPageSocketPolicy(void (*configure)(void*));

namespace worker {
// Single-page process. Publish a copy before mbInit, then only read it from
// the network threads. No DNS lookup or additional connection in this hook.
inline mini::IpRules page_addresses;
inline std::atomic<unsigned> denied_addresses{};

inline curl_socket_t open_peer(void*,curlsocktype purpose,curl_sockaddr* peer) noexcept {
    if (purpose!=CURLSOCKTYPE_IPCXN || !peer || peer->addrlen<sizeof(sa_family_t) ||
        peer->family!=peer->addr.sa_family || !page_addresses.permits(&peer->addr,peer->addrlen)) {
        denied_addresses.fetch_add(1,std::memory_order_relaxed);
        return CURL_SOCKET_BAD;
    }
    return socket(peer->family,peer->socktype,peer->protocol);
}

inline void restrict_addresses(const mini::IpRules& rules) {
    page_addresses=rules;
    mmbPageSocketPolicy([](void* handle) {
        // Never start a transfer on an unconfigured handle. Failure here
        // terminates only the page worker, before output can be published.
        curl_opensocket_callback callback=open_peer;
        if (curl_easy_setopt(static_cast<CURL*>(handle),CURLOPT_OPENSOCKETFUNCTION,callback)!=CURLE_OK) {
            mini::log_line("Cannot install --allow-ip on a page connection");
            std::_Exit(2);
        }
    });
    mini::log_line("Page IP rules: "+std::to_string(rules.count),true);
}
}

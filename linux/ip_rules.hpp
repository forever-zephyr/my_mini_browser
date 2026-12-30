#pragma once
#include <arpa/inet.h>
#include <array>
#include <charconv>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>

namespace mini {
// Fixed-size value sent over the private host/worker channel. IPv4-mapped
// IPv6 peers use the same four-byte representation as native IPv4 peers.
struct IpRules {
    struct Network {
        std::array<std::uint8_t,16> bytes{};
        unsigned width{},prefix{};
        bool operator==(const Network&) const = default;
        bool canonical() const {
            if ((width!=4 && width!=16) || prefix>width*8) return false;
            for (unsigned i=prefix;i<128;++i)
                if (bytes[i/8] & (0x80u>>(i%8))) return false;
            return true;
        }
        bool matches(const std::uint8_t* peer,unsigned length) const {
            if (width!=length) return false;
            const unsigned whole=prefix/8, tail=prefix%8;
            if (std::memcmp(bytes.data(),peer,whole)!=0) return false;
            return !tail || ((bytes[whole]^peer[whole])>>(8-tail))==0;
        }
    };
    std::array<Network,64> entries{};
    unsigned count{};

    bool valid() const {
        if (count>entries.size()) return false;
        for (unsigned i=0;i<count;++i) if (!entries[i].canonical()) return false;
        return true;
    }
    void add(const std::string& text) {
        auto error=[] { throw std::runtime_error("--allow-ip needs an IPv4 or IPv6 address or a network with zero host bits"); };
        auto slash=text.find('/');
        auto host=text.substr(0,slash);
        Network rule;
        in6_addr ipv6{};
        if (inet_pton(AF_INET,host.c_str(),rule.bytes.data())==1) rule.width=4;
        else if (inet_pton(AF_INET6,host.c_str(),&ipv6)==1) {
            rule.width=16;
            std::memcpy(rule.bytes.data(),ipv6.s6_addr,16);
        } else error();
        rule.prefix=rule.width*8;
        if (slash!=text.npos) {
            auto end=text.data()+text.size();
            auto parsed=std::from_chars(text.data()+slash+1,end,rule.prefix);
            if (parsed.ec!=std::errc{} || parsed.ptr!=end) error();
        }
        if (!rule.canonical()) error();
        if (rule.width==16 && IN6_IS_ADDR_V4MAPPED(&ipv6)) {
            if (rule.prefix<96) error();
            rule.width=4;
            rule.prefix-=96;
            rule.bytes={};
            std::memcpy(rule.bytes.data(),ipv6.s6_addr+12,4);
        }
        for (unsigned i=0;i<count;++i) if (entries[i]==rule) return;
        if (count==entries.size()) throw std::runtime_error("--allow-ip supports at most 64 distinct networks");
        entries[count++]=rule;
    }
    bool permits(const sockaddr* address,unsigned size) const {
        if (!address || size<sizeof(sa_family_t)) return false;
        const std::uint8_t* peer;
        unsigned length;
        if (address->sa_family==AF_INET && size==sizeof(sockaddr_in)) {
            peer=reinterpret_cast<const std::uint8_t*>(&reinterpret_cast<const sockaddr_in*>(address)->sin_addr);
            length=4;
        } else if (address->sa_family==AF_INET6 && size==sizeof(sockaddr_in6)) {
            const auto& ip=reinterpret_cast<const sockaddr_in6*>(address)->sin6_addr;
            peer=ip.s6_addr;
            length=16;
            if (IN6_IS_ADDR_V4MAPPED(&ip)) { peer+=12; length=4; }
        } else return false;
        for (unsigned i=0;i<count;++i) if (entries[i].matches(peer,length)) return true;
        return count==0;
    }
};
}

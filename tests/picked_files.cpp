#include "../core/picked_files.hpp"
#include <cassert>
#include <cstdio>
#include <string>

// Encode lengths independently of the host implementations.
static std::string record(std::string_view name, std::string_view contents) {
    std::string result;
    for (auto n : {name.size(), contents.size()})
        for (int i=0; i<4; ++i) result.push_back(char((n>>(8*i))&255));
    result.append(name);
    result.append(contents);
    return result;
}

int main() {
#ifdef __ANDROID__
    // Bionic requires a 64-byte TLS alignment for static ARM64 executables.
    alignas(64) static thread_local volatile unsigned char tls_alignment = 1;
    assert(tls_alignment == 1);
#endif
    using namespace mini::picked;
    auto accept=[](std::string_view,std::string_view) { return true; };
    const auto one=record("读本.bin",std::string_view("\0\xff\0",3));
    assert(decode(one,false,[](auto name,auto data) {
        return name=="读本.bin" && data==std::string_view("\0\xff\0",3);
    }));
    assert(!decode(one,true,[](auto,auto){return false;}));
    for (std::size_t i=0; i<one.size(); ++i)
        assert(!decode(std::string_view(one).substr(0,i),true,accept));
    for (auto bad : {"", ".", "..", "a/b", "a\\b", "a\nb", "bad\x7f"})
        assert(!decode(record(bad,""),false,accept));
    assert(!decode(record(std::string_view("a\0b",3),""),true,accept));
    assert(!decode(record(std::string(1025,'x'),""),true,accept));
    assert(!decode(std::string(8,'\xff'),true,accept));
    assert(!decode(one+one,false,accept));
    assert(!decode(one+"trailing",true,accept));
    std::string packet;
    const auto empty=record(std::string(1024,'x'),"");
    for (int i=0; i<15; ++i) packet+=empty;
    assert(decode(packet+empty,true,accept));
    assert(!decode(packet+empty+empty,true,accept));
    packet+=record(std::string(1024,'y'),std::string(16*1024*1024,'z'));
    std::size_t files=0, bytes=0;
    assert(decode(packet,true,[&](auto name,auto data){
        ++files;
        bytes+=data.size();
        return name.size()==1024;
    }));
    assert(files==16 && bytes==16*1024*1024 && packet.size()==packetLimit);
    packet=record("a",std::string(bytes,'x'));
    assert(!decode(packet+record("b","x"),true,accept));
    std::puts("Verified upload framing, truncation, names, 16 files and 16 MiB aggregate limit");
}

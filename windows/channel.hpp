#pragma once
#include <windows.h>
#include <cstdint>
#include <cstring>
#include <string_view>
#include "../core/browser.hpp"
#include "../core/site_updates.hpp"

namespace ipc {
// Each anonymous mapping belongs to one tab generation. There are no C++
// pointers in the wire format. Each queue has just one writer and one reader.
enum class Op : LONG {
    load, html, back, forward, reload, zoom, focus, blur, click,
    ready, title, address, failure, file, fileError, storage, visibility
};
struct Packet {
    Op op;
    LONG argument;
    DWORD bytes;
    char data[8192];
};
inline LONG read(volatile LONG& value) {
    return InterlockedCompareExchange(&value,0,0);
}
struct Queue {
    static constexpr DWORD count=128;
    volatile LONG head,tail;
    Packet slots[count];

    bool push(Op op,std::string_view data={},LONG arg=0) {
        DWORD i=read(tail);
        if (i>=count || (i+1)%count==DWORD(read(head)) || data.size()>sizeof(Packet::data)) return false;
        auto& p=slots[i];
        p.op=op;
        p.argument=arg;
        p.bytes=static_cast<DWORD>(data.size());
        if (!data.empty()) std::memcpy(p.data,data.data(),data.size());
        InterlockedExchange(&tail,(i+1)%count);
        return true;
    }
    bool pop(Packet& result) {
        DWORD i=read(head);
        if (i>=count || i==DWORD(read(tail))) return false;
        std::memcpy(&result,&slots[i],sizeof(result));
        InterlockedExchange(&head,(i+1)%count);
        return true;
    }
};
struct Channel {
    std::uintptr_t container;
    DWORD host;
    volatile LONG stopping,extent,filePending,startup;
    Queue commands,events;
    char attachment[mini::max_attachment_size];
};
inline Channel* map(HANDLE handle) {
    return static_cast<Channel*>(MapViewOfFile(handle,FILE_MAP_WRITE,0,0,sizeof(Channel)));
}
}

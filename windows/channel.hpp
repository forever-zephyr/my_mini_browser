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
    load, html, back, forward, reload, zoom, focus, click,
    ready, title, address, failure, file, fileError, storage, visibility,
    addressKey, newTabKey, closeTabKey, nextTabKey, retryStorage, form, pick, pickMany, picked, tabLink,
    document, stopDocument, stopped
};
struct Picked {
    std::uintptr_t mapping;
    std::uint64_t size;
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
    std::uintptr_t container,control;
    DWORD host,trustBytes;
    volatile LONG stopping,extent,filePending,startup,attached,storageStatus;
    Queue commands,events;
    // Before startup the host may supply the selected public CA bundle in
    // this buffer. The page copies it before handling any downloads.
    char attachment[mini::max_attachment_size];
};
inline Channel* map(HANDLE handle) {
    return static_cast<Channel*>(MapViewOfFile(handle,FILE_MAP_WRITE,0,0,sizeof(Channel)));
}

// The renderer creates its child locally. Only the host can attach the
// child to a tab. Do not change any window message filters.
inline HWND stagingWindow(int width,int height) {
    return CreateWindowExW(WS_EX_TOOLWINDOW,L"STATIC",L"",WS_POPUP|WS_CLIPCHILDREN,
                           0,0,width,height,nullptr,nullptr,GetModuleHandleW(nullptr),nullptr);
}
inline bool attach(Channel& channel,HWND container,HANDLE process,std::wstring_view kind) {
    if (read(channel.attached) || GetWindow(container,GW_CHILD)) return false;
    const auto pid=GetProcessId(process);
    auto control=reinterpret_cast<HWND>(channel.control);
    auto staging=GetParent(control);
    DWORD owner{},parentOwner{};
    wchar_t name[80]{};
    if (!pid || !GetWindowThreadProcessId(control,&owner) || owner!=pid ||
        !GetWindowThreadProcessId(staging,&parentOwner) || parentOwner!=pid ||
        !(GetWindowLongPtrW(control,GWL_STYLE)&WS_CHILD) ||
        !GetClassNameW(control,name,80) || kind!=name ||
        WaitForSingleObject(process,0)!=WAIT_TIMEOUT) return false;
    if (SetParent(control,container)!=staging || GetParent(control)!=container ||
        !GetWindowThreadProcessId(control,&owner) || owner!=pid) return false;
    InterlockedExchange(&channel.attached,1);
    return true;
}
}

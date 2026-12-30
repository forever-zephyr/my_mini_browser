#pragma once
#include "browser.hpp"
#include <deque>
#include <mutex>

// Only GUI page processes subscribe. Neither values nor filesystem paths
// cross the host channel. Blink rechecks the source and reads its own area.
extern "C" void mmbWatchStorage(void (*notify)(const char*, bool));
extern "C" void mmbRefreshStorage(const char* url, bool cleared);

namespace mini::sites {
inline std::string_view origin(std::string_view url) {
    auto split=url.find("://");
    if (split==url.npos) return {};
    return url.substr(0,url.find_first_of("/?#",split+3));
}

inline bool valid(std::string_view update) {
    if (update.size()<2 || update.size()>8192 || (update[0]!='+' && update[0]!='-')) return false;
    auto url=update.substr(1);
    return address(url)==url;
}
inline bool matches(std::string_view update,std::string_view current) {
    return valid(update) && origin(update.substr(1))==origin(current);
}

// The producer runs on Blink's sequence. The host-facing consumer runs on
// the page's UI thread. Repeated edits between frames need one disk refresh.
inline std::mutex mutex;
inline std::deque<std::string> changes;
inline void changed(const char* source,bool cleared) {
    std::string url=address(source);
    if (url.empty() || url.size()>8191) return;
    std::lock_guard lock(mutex);
    if (!changes.empty() && std::string_view(changes.back()).substr(1)==url) {
        if (cleared) changes.back()[0]='-';
        return;
    }
    if (changes.size()>=32) changes.pop_front();
    changes.push_back((cleared?"-":"+")+url);
}
inline std::string take() {
    std::lock_guard lock(mutex);
    if (changes.empty()) return {};
    auto value=std::move(changes.front());
    changes.pop_front();
    return value;
}
inline void receive(const std::string& update) {
    // Host-only maintenance message. A page cannot publish it via valid().
    if (update=="!")
        mmbRefreshStorage("",true);
    else if (valid(update))
        mmbRefreshStorage(update.c_str()+1,update[0]=='-');
}
}

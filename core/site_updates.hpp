#pragma once
#include "browser.hpp"
#include <algorithm>
#include <cstddef>
#include <deque>
#include <map>
#include <mutex>

// Only GUI page processes subscribe. Neither values nor filesystem paths
// cross the host channel. Blink rechecks the source and reads its own area.
extern "C" void mmbWatchStorage(void (*notify)(const char*, const char*, bool));
extern "C" void mmbRefreshStorage(const char* topic, const char* url, bool cleared);

namespace mini::sites {
inline std::string_view origin(std::string_view url) {
    auto split=url.find("://");
    if (split==url.npos) return {};
    return url.substr(0,url.find_first_of("/?#",split+3));
}

// +/- [@<64 lowercase hex digits>] <writer URL>. The ? and ~ control
// records contain only a topic and are consumed by the local host.
inline constexpr std::size_t topicSize=65, maxTopics=64;
inline std::string_view topic(std::string_view update) {
    if (update.size()<topicSize+1 || update[1]!='@') return {};
    auto id=update.substr(1,topicSize);
    return id.find_first_not_of("0123456789abcdef",1)==id.npos?id:std::string_view{};
}
inline std::string_view scope(std::string_view update) {
    if (auto id=topic(update); !id.empty()) return id;
    return update.empty()?std::string_view{}:origin(update.substr(1));
}
inline bool valid(std::string_view update) {
    if (update.size()<2 || update.size()>8192 || (update[0]!='+' && update[0]!='-')) return false;
    auto url=update.substr(1+topic(update).size());
    return !url.empty() && address(url)==url;
}
inline bool matches(std::string_view update,std::string_view current) {
    return valid(update) && topic(update).empty() && origin(update.substr(1))==origin(current);
}

// The producer runs on Blink's sequence. The host-facing consumer runs on
// the page's UI thread. Repeated edits between frames need one disk refresh.
inline std::mutex mutex;
inline std::deque<std::string> changes;
inline std::deque<std::string> releases;
struct Interest { unsigned references=0; bool announced=false; };
inline std::map<std::string,Interest> subscriptions;
// Waiting writers retain one coalesced notice per live partition. An
// iframe can disappear before a slot opens, so also bound the final
// notices retained for writers without a document.
struct Waiting { std::string id; unsigned references; std::string notice; };
inline std::deque<Waiting> waiting;
inline auto findWaiting(const std::string& id) {
    return std::find_if(waiting.begin(),waiting.end(),[&](const auto& w){ return w.id==id; });
}
inline void mergeNotice(std::string& queued,std::string notice) {
    if (!queued.empty() && queued.front()=='-') notice.front()='-';
    queued=std::move(notice);
}
// Call only with the queue locked and the topic admitted.
inline void enqueue(std::string notice) {
    // Keep one place in the queue for every subscribed partition. A fast
    // writer must not evict another area's only outstanding refresh. Reuse
    // the original place in line, the latest URL and any intervening clear.
    const auto key=scope(notice);
    for (auto& queued:changes) {
        if (scope(queued)!=key) continue;
        mergeNotice(queued,std::move(notice));
        return;
    }
    // Across navigations only the current top-level origin is routable.
    // At most maxTopics entries can have a topic, so a full queue always
    // has an unpartitioned entry to retire.
    if (changes.size()>=maxTopics+1) {
        for (auto it=changes.begin();it!=changes.end();++it)
            if (topic(*it).empty()) { changes.erase(it); break; }
    }
    changes.push_back(std::move(notice));
}
inline bool hasChange(const std::string& id) {
    return std::any_of(changes.begin(),changes.end(),[&](const auto& notice){ return topic(notice)==id; });
}
inline void promoteWaiting() {
    if (waiting.empty()) return;
    auto& next=waiting.front();
    subscriptions.emplace(std::move(next.id),Interest{next.references,false});
    // take() always announces the topic before draining its notice.
    if (!next.notice.empty()) enqueue(std::move(next.notice));
    waiting.pop_front();
}
inline void releaseWaiting(std::deque<Waiting>::iterator entry) {
    if (!entry->references || --entry->references) return;
    if (entry->notice.empty()) {
        waiting.erase(entry);
        return;
    }
    // A churn of short-lived writers cannot accumulate an unlimited
    // backlog while all 64 original readers stay alive. Only the oldest
    // detached notice can be dropped, never a live registration.
    const auto retired=[](const Waiting& w){ return !w.references; };
    if (std::count_if(waiting.begin(),waiting.end(),retired)>static_cast<std::ptrdiff_t>(maxTopics))
        waiting.erase(std::find_if(waiting.begin(),waiting.end(),retired));
}
inline void changed(const char* channel,const char* source,bool cleared) {
    std::string id(channel);
    if (!id.empty() && topic("?"+id).size()!=id.size()) return;
    if (!source) {
        if (id.empty()) return;
        std::lock_guard lock(mutex);
        auto it=subscriptions.find(id);
        if (it==subscriptions.end()) {
            auto pending=findWaiting(id);
            if (pending!=waiting.end()) {
                if (!cleared) ++pending->references;
                else releaseWaiting(pending);
            } else if (!cleared) {
                if (subscriptions.size()<maxTopics) subscriptions.emplace(std::move(id),Interest{1,false});
                else waiting.push_back({std::move(id),1,{}});
            }
            return;
        }
        if (cleared) {
            if (!it->second.references || --it->second.references) return;
            // Keep a final committed change routable until the host sees it.
            if (hasChange(id)) return;
            // Reuse a detached frame's slot immediately, even if the host
            // has not polled since navigation. Only announced topics need
            // a release. They drain before any new announcements (at most 64).
            if (it->second.announced) releases.push_back("~"+id);
            subscriptions.erase(it);
            promoteWaiting();
        } else ++it->second.references;
        return;
    }
    std::string url=address(source);
    if (url.empty() || url.size()+id.size()>8191) return;
    auto notice=(cleared?"-":"+")+id+url;
    std::lock_guard lock(mutex);
    if (!id.empty() && !subscriptions.contains(id)) {
        auto entry=findWaiting(id);
        if (entry!=waiting.end() && entry->references) mergeNotice(entry->notice,std::move(notice));
        return;
    }
    enqueue(std::move(notice));
}
inline std::string take() {
    std::lock_guard lock(mutex);
    if (!releases.empty()) {
        auto release=std::move(releases.front());
        releases.pop_front();
        return release;
    }
    // Registration cannot be displaced by a burst of writes. Drain the
    // final committed changes before sending a release for their topic.
    for (auto& [id,entry]:subscriptions) if (!entry.announced) {
        entry.announced=true;
        return "?"+id;
    }
    // Other writers may keep the queue busy. A waiting document can use
    // a slot as soon as that particular partition's final update has left.
    if (changes.empty() || !waiting.empty()) {
        for (auto it=subscriptions.begin();it!=subscriptions.end();++it)
            if (!it->second.references && !hasChange(it->first)) {
                auto remove="~"+it->first;
                subscriptions.erase(it);
                promoteWaiting();
                return remove;
            }
    }
    if (changes.empty()) return {};
    auto value=std::move(changes.front());
    changes.pop_front();
    return value;
}
inline void receive(const std::string& update) {
    // Host-only maintenance message. A page cannot publish it via valid().
    if (update=="!")
        mmbRefreshStorage("","",true);
    else if (update=="*")
        mmbRefreshStorage("","",false);
    else if (valid(update)) {
        std::string id(topic(update));
        mmbRefreshStorage(id.c_str(),update.c_str()+1+id.size(),update[0]=='-');
    }
}
}

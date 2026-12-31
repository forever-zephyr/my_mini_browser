// Exercise the page's actual Blink producer and UI consumer queue on two
// threads. Each generation replaces every frame before its last write drains.
#include "../core/site_updates.hpp"
#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <thread>

int main() {
#if defined(__ANDROID__) && defined(__aarch64__)
    // Match the static Bionic executables used by the other ARM64 checks.
    alignas(64) static thread_local volatile unsigned char tls_alignment=1;
    assert(tls_alignment==1);
#endif
    using namespace mini::sites;
    constexpr size_t batches=64, total=batches*maxTopics;
    const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(30);
    const auto idle=[&] {
        assert(std::chrono::steady_clock::now()<deadline);
        std::this_thread::yield();
    };
    std::atomic<size_t> registered{0};
    std::thread host([&] {
        std::map<std::string,bool> live;
        size_t released=0;
        while (released<total) {
            auto message=take();
            if (message.empty()) { idle(); continue; }
            const std::string id(topic(message));
            assert(!id.empty());
            if (message[0]=='?') {
                assert(live.size()<maxTopics && live.emplace(id,false).second);
                ++registered;
            } else if (message[0]=='~') {
                assert(live.at(id));
                live.erase(id);
                ++released;
            } else {
                assert(valid(message) && message=="+"+id+"https://example.org/"+id.substr(1));
                assert(!live.at(id));
                live.at(id)=true;
            }
        }
        assert(live.empty());
    });
    auto key=[](size_t number) {
        auto digits=std::to_string(number);
        return "@"+std::string(64-digits.size(),'0')+digits;
    };
    auto subscribe=[&](size_t first) {
        for (size_t n=first;n<first+maxTopics;++n) {
            auto id=key(n);
            changed(id.c_str(),nullptr,false);
            changed(id.c_str(),nullptr,false);
            changed(id.c_str(),nullptr,true);
        }
    };
    auto writeBatch=[&](size_t first) {
        for (size_t n=first;n<first+maxTopics;++n) {
            auto id=key(n);
            auto url="https://example.org/"+id.substr(1);
            changed(id.c_str(),url.c_str(),false);
        }
    };
    subscribe(0);
    writeBatch(0);
    for (size_t first=0;first<total;first+=maxTopics) {
        while (registered.load()<first+maxTopics) idle();
        // All slots are occupied. Put a short-lived document ahead of the
        // next generation, then remove it before any slot can open.
        auto canceled=key(total+first);
        changed(canceled.c_str(),nullptr,false);
        if (first+maxTopics<total) {
            subscribe(first+maxTopics);
            // All subsequent batches write while still waiting. There is
            // no second write after admission to rescue a missing notice.
            writeBatch(first+maxTopics);
        }
        changed(canceled.c_str(),nullptr,true);
        for (size_t n=first;n<first+maxTopics;++n) {
            auto id=key(n);
            changed(id.c_str(),nullptr,true);
        }
    }
    host.join();
    assert(registered==total && take().empty() && waiting.empty() && subscriptions.empty());
    std::printf("Verified %zu registrations, final writes and releases across %zu batches\n",total,batches);

    // Leave one live writer ahead of more than a full window of detached
    // writers. Only the first detached writer's final notice may be lost.
    subscribe(0);
    for (size_t n=0;n<maxTopics;++n) assert(take()=="?"+key(n));
    const char* url="https://example.org/final";
    for (size_t n=maxTopics;n<=2*maxTopics+1;++n) {
        auto id=key(n);
        changed(id.c_str(),nullptr,false);
        changed(id.c_str(),url,false);
        if (n==maxTopics) continue;
        changed(id.c_str(),nullptr,true);
        changed(id.c_str(),nullptr,true);
        changed(id.c_str(),"https://example.org/late",true);
    }
    assert(take().empty() && waiting.size()==maxTopics+1);
    changed(key(0).c_str(),nullptr,true);
    assert(take()=="~"+key(0));
    for (size_t n=maxTopics;n<=2*maxTopics+1;++n) {
        if (n==maxTopics+1) continue;
        auto id=key(n);
        assert(take()=="?"+id && take()=="+"+id+url);
        if (n==maxTopics) changed(id.c_str(),nullptr,true);
        assert(take()=="~"+id);
    }
    for (size_t n=1;n<maxTopics;++n) {
        changed(key(n).c_str(),nullptr,true);
        assert(take()=="~"+key(n));
    }
    assert(take().empty() && waiting.empty() && subscriptions.empty());
    std::puts("Verified bounded final notices for detached writers without evicting a live writer");
}

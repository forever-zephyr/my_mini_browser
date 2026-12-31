#include <cstring>
#include <mutex>
#include <string>
#include "net/cookies/site_for_cookies.h"
#include "third_party/blink/renderer/core/frame/local_frame.h"

// One view per GUI renderer. The UI consumes an offer once. Neither a frame
// pointer nor an opener handle can outlive the click or cross processes.
namespace {
struct TabLink {
    std::mutex lock;
    std::string url;
    int kind = 0;
};
TabLink& tabLink()
{
    static auto* link = new TabLink;
    return *link;
}
void offerTabLink(const std::string& target, bool same)
{
    auto& link = tabLink();
    std::lock_guard<std::mutex> guard(link.lock);
    if (link.kind) return;
    link.url = target;
    link.kind = same ? 1 : 2;
}
}

extern "C" int mmbTakeTabLink(char* target, size_t capacity)
{
    auto& link = tabLink();
    std::lock_guard<std::mutex> guard(link.lock);
    const int kind = link.kind;
    if (!kind) return 0;
    link.kind = 0;
    if (link.url.size() >= capacity) return 0;
    std::memcpy(target, link.url.c_str(), link.url.size() + 1);
    link.url.clear();
    return kind;
}

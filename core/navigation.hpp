#pragma once
#include "browser.hpp"
#include <utility>
#include <vector>

// The value is only valid during the top-level failure callback on the UI thread.
extern "C" int mmbNavigationError();
// The original form is retained only by Blink in the page process.
extern "C" int mmbPendingForm(char* destination, size_t capacity);
extern "C" void mmbAnswerForm(int number, bool accept);

namespace mini {
// Chromium net/base/net_error_list.h at the pinned MiniBlink revision.
inline const char* navigation_error(int reason) {
    switch (reason) {
    case -7: return "连接超时，请稍后重试";
    case -101: return "连接被重置，请检查网络后重试";
    case -104: return "无法连接服务器，请检查地址和网络";
    case -105: return "无法解析域名，请检查网址和 DNS";
    case -107: return "无法建立安全连接，请检查服务器的 TLS 设置";
    case -207: return "证书验证失败，已停止访问";
    case -310: return "重定向次数过多";
    case -330: return "服务器返回的压缩格式无法解码";
    default: return "网页加载失败，请检查网址和网络";
    }
}

// Own this on the host UI thread, or hold the host's metadata lock. The
// address of an unsuccessful request must never become a bookmark or a visit.
struct Navigation {
    std::string current, requested, error;
    std::vector<std::string>& recent;
    explicit Navigation(std::vector<std::string>& visits) : recent(visits) {}
    bool loading = false;
    bool back = false, forward = false;

    const std::string& display() const {
        return requested.empty() ? current : requested;
    }
    void begin(std::string_view url) {
        requested = address(url);
        error.clear();
        loading = true;
    }
    void dismiss() {
        loading = false;
        requested.clear();
        error.clear();
    }
    void commit(const char* url, bool can_back, bool can_forward) {
        auto dest = address(url ? url : "");
        // The engine can still report the initial empty document after the
        // host has already submitted its first network request.
        if (loading && !requested.empty() && dest.empty() && current.empty()) return;
        dismiss();
        current = std::move(dest);
        back = can_back;
        forward = can_forward;
        if (current.empty()) return;
        std::erase(recent, current);
        recent.insert(recent.begin(), current);
        if (recent.size() > 32) recent.pop_back();
    }
    void fail(const char* url, int reason) {
        if (reason == -3) return; // The old request was cancelled.
        auto dest = address(url ? url : "");
        if (!dest.empty()) requested = std::move(dest);
        loading = false;
        error = navigation_error(reason);
    }
};
}

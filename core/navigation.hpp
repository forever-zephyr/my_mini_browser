#pragma once

// The value is only valid during the top-level failure callback on the UI thread.
extern "C" int mmbNavigationError();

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
}

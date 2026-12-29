#include "mbvip/core/mb.h"
#include <cstdio>
#include <cstring>

namespace {
bool title_ok, pixels_ok;
const char* network_url;
void finish() {
    if (title_ok && pixels_ok) mbExitMessageLoop();
}
void MB_CALL_TYPE title(mbWebView, void*, const utf8* value) {
    if (value && std::strcmp(value, network_url ? "Mini-42" : "Blink-42") == 0) title_ok = true;
    finish();
}
void MB_CALL_TYPE paint(mbWebView, void*, const void* data, const mbRect*, int w, int h) {
    if (!data || w != 640 || h != 480) return;
    const auto* pixel = static_cast<const unsigned char*>(data) + (240 * w + 320) * 4;
    if (pixel[0] == 0 && pixel[1] == 255 && pixel[2] == 0 && pixel[3] == 255) pixels_ok = true;
    finish();
}
void MB_CALL_TYPE load(void* handle, void*) {
    auto view = *static_cast<mbWebView*>(handle);
    mbResize(view, 640, 480);
    if (network_url) {
        mbLoadURL(view, network_url);
        return;
    }
    mbLoadHtmlWithBaseUrl(view, "<!doctype html><style>html{background:#00ff00}</style><p id=x>7</p>"
        "<script>document.title='Blink-'+(Number(document.getElementById('x').textContent)*6)</script>", "about:blank");
}
}
int main(int argc, char** argv) {
    if (argc == 2) network_url = argv[1];
    else if (argc != 1) return 4;
#if defined(__ANDROID__)
    alignas(64) static thread_local volatile unsigned char tls_alignment = 1;
    if (!tls_alignment) return 3;
#endif
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    std::puts("Initializing MiniBlink");
    mbInit(nullptr);
    auto view = mbCreateWebView();
    if (!view) return 1;
    mbOnTitleChanged(view, title, nullptr);
    mbOnLoadUrlFail(view, [](mbWebView, void*, const char*, void*) {
        std::puts("Top-level navigation failed");
        mbExitMessageLoop();
    }, nullptr);
    mbOnPaintBitUpdated(view, paint, nullptr);
    mbCallUiThreadAsync(load, &view, nullptr);
    if (network_url)
        mbPostToUiThreadDelay([](mbWebView, void*) { mbExitMessageLoop(); }, nullptr, 12000);
    std::puts("Running view loop");
    mbRunMessageLoop();
    mbDestroyWebView(view);
    mbUninit();
    std::printf("DOM title %d, green center %d\n", title_ok, pixels_ok);
    return title_ok && pixels_ok ? 0 : 2;
}

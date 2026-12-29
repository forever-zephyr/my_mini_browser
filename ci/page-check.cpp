#include <cstdio>
#include <cstring>
#include "mb.h"

static bool passed = false;

static void MB_CALL_TYPE on_title(mbWebView, void*, const utf8* title) {
    if (!title) return;
    std::printf("Page title: %s\n", title);
    if (std::strcmp(title, "Blink-42") == 0) {
        passed = true;
        mbExitMessageLoop();
    }
}

int main() {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    std::puts("Initializing the statically linked engine");
    mbInit(nullptr);
    mbWebView view = mbCreateWebWindow(MB_WINDOW_TYPE_POPUP, nullptr, 0, 0, 640, 480);
    if (!view) return 1;
    mbOnTitleChanged(view, on_title, nullptr);
    mbLoadHtmlWithBaseUrl(view,
        "<!doctype html><meta charset=utf-8><p id=x>7</p>"
        "<script>document.title='Blink-'+(6*Number(document.getElementById('x').textContent))</script>",
        "about:blank");
    mbRunMessageLoop();
    mbDestroyWebView(view);
    mbUninit();
    return passed ? 0 : 2;
}

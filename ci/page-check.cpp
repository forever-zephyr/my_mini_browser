#include <cstdio>
#include <cstring>
#include "mb.h"

static bool passed = false;

// Record the fault without handling it. The job still fails on any crash.
static LONG CALLBACK report(EXCEPTION_POINTERS* e) {
    auto code = e->ExceptionRecord->ExceptionCode;
    if (code != EXCEPTION_BREAKPOINT && code != EXCEPTION_ACCESS_VIOLATION &&
        code != EXCEPTION_ILLEGAL_INSTRUCTION) return EXCEPTION_CONTINUE_SEARCH;
    auto base = reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));
    std::fprintf(stderr, "Exception %lx\n", code);
    void* frames[40]{};
    auto count = CaptureStackBackTrace(0, 40, frames, nullptr);
    for (unsigned i = 0; i < count; ++i) {
        auto offset = reinterpret_cast<uintptr_t>(frames[i]) - base;
        if (offset < 0x10000000) std::fprintf(stderr, "Frame %llx\n", offset);
    }
    return EXCEPTION_CONTINUE_SEARCH;
}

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
    AddVectoredExceptionHandler(1, report);
    std::puts("Initializing the statically linked engine");
    mbInit(nullptr);
    std::puts("Creating the view");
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

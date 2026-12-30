#include <cstdio>
#include <cstring>
#include "mb.h"
#include <dbghelp.h>
#include <atomic>

extern "C" bool verifyPipeWait();
static std::atomic<bool> passed{}, pipe_ok{};

// Record the fault without handling it. The job still fails on any crash.
static LONG CALLBACK report(EXCEPTION_POINTERS* e) {
    auto code = e->ExceptionRecord->ExceptionCode;
    if (code != EXCEPTION_BREAKPOINT && code != EXCEPTION_ACCESS_VIOLATION &&
        code != EXCEPTION_ILLEGAL_INSTRUCTION) return EXCEPTION_CONTINUE_SEARCH;
    auto base = reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));
    std::fprintf(stderr, "Exception %lx\n", code);
    CONTEXT context = *e->ContextRecord;
    STACKFRAME64 frame{};
    frame.AddrPC = {context.Rip, 0, AddrModeFlat};
    frame.AddrStack = {context.Rsp, 0, AddrModeFlat};
    frame.AddrFrame = {context.Rbp, 0, AddrModeFlat};
    for (unsigned i = 0; i < 40; ++i) {
        auto offset = frame.AddrPC.Offset - base;
        if (offset < 0x10000000) std::fprintf(stderr, "Frame %llx\n", offset);
        if (!StackWalk64(IMAGE_FILE_MACHINE_AMD64, GetCurrentProcess(), GetCurrentThread(),
                         &frame, &context, nullptr, SymFunctionTableAccess64, SymGetModuleBase64, nullptr)) break;
    }
    return EXCEPTION_CONTINUE_SEARCH;
}

static void MB_CALL_TYPE on_title(mbWebView view, void*, const utf8* title) {
    if (!title) return;
    std::printf("Page title: %s\n", title);
    if (std::strcmp(title, "Blink-42") == 0) {
        // Exercise the engine's public keyboard API independently of focus
        // changes between the browser host and the native child window.
        mbSetFocus(view);
        mbFireKeyDownEvent(view, 'A', 0, FALSE);
        mbFireKeyPressEvent(view, 'a', 0, FALSE);
        mbFireKeyUpEvent(view, 'A', 0, FALSE);
    } else if (std::strcmp(title, "Edited-a-1-1-1") == 0) {
        passed = true;
        if (pipe_ok) mbExitMessageLoop();
    }
}

int main() {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    SymInitialize(GetCurrentProcess(), ".", TRUE);
    AddVectoredExceptionHandler(1, report);
    std::puts("Initializing the statically linked engine");
    mbInit(nullptr);
    std::puts("Creating the view");
    mbWebView view = mbCreateWebWindow(MB_WINDOW_TYPE_POPUP, nullptr, 0, 0, 640, 480);
    if (!view) return 1;
    mbOnTitleChanged(view, on_title, nullptr);
    mbOnDocumentReadyInBlinkThread(view, [](mbWebView,void*,mbWebFrameHandle) {
        pipe_ok=verifyPipeWait();
        if (!pipe_ok || passed) mbExitMessageLoop();
    },nullptr);
    mbShowWindow(view, SW_SHOWNOACTIVATE);
    mbLoadHtmlWithBaseUrl(view, R"HTML(<!doctype html><meta charset=utf-8><p id=x>7</p>
        <input id=draft><script>
        const field = document.getElementById('draft');
        const counts = [0, 0, 0];
        ['keydown','input','keyup'].forEach((name, i) => field.addEventListener(name, () => {
          counts[i]++;
          document.title = 'Edited-' + field.value + '-' + counts.join('-');
        }));
        requestAnimationFrame(() => requestAnimationFrame(() => {
          field.focus();
          document.title = 'Blink-' + (6 * Number(document.getElementById('x').textContent));
        }));
        </script>)HTML", "about:blank");
    auto timeout = SetTimer(nullptr, 0, 15000, [](HWND, UINT, UINT_PTR, DWORD) {
        std::puts("Timed out waiting for the edited document");
        mbExitMessageLoop();
    });
    if (!timeout) return 3;
    mbRunMessageLoop();
    KillTimer(nullptr, timeout);
    mbDestroyWebView(view);
    mbUninit();
    return passed && pipe_ok ? 0 : 2;
}

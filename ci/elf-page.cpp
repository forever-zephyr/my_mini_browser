#include "mbvip/core/mb.h"
#include "../core/attachment.hpp"
#include <cstdio>
#include <cstring>
#include "pipe-wait.inc"

#if defined(__ANDROID__)
#include <cstdlib>
extern "C" void mmbPageTrust(const void*,size_t);
extern "C" void mmbEdit(mbWebView, int, int, int, const char*);
extern "C" void mmbScroll(mbWebView, int, int, int, bool);
extern "C" void mmbPinch(mbWebView, int, int, int, bool);
extern "C" void mmbKeyboardMode(mbWebView,int mode,int,int,int,int,int) { std::printf("Keyboard mode %d\n",mode); }
#endif
namespace {
bool title_ok, pixels_ok;
bool editing;
bool scrolling;
bool pinching;
bool pipe_check;
bool tabs;
int cycles;
mbWebView active;
mbWebView second;
int phase;
const char* network_url;
void finish() {
    if (title_ok && pixels_ok) mbExitMessageLoop();
}
void openPaintedTab();
void clickFirst(mbWebView, void*) {
    mbSetFocus(active);
    mbFireMouseEvent(active,MB_MSG_MOUSEMOVE,320,240,0);
    mbFireMouseEvent(active,MB_MSG_LBUTTONDOWN,320,240,MB_LBUTTON);
    mbFireMouseEvent(active,MB_MSG_LBUTTONUP,320,240,0);
}
void MB_CALL_TYPE paintedTab(mbWebView source, void*, const void* data, const mbRect*, int w, int h) {
    if (source!=second || phase!=1 || !data || w!=640 || h!=480) return;
    const auto* pixel=static_cast<const unsigned char*>(data)+(240*w+320)*4;
    if (pixel[0]!=0 || pixel[1]!=255 || pixel[2]!=0 || pixel[3]!=255) return;
    phase=2;
    mbPostToUiThreadDelay([](mbWebView,void*) {
        mbDestroyWebView(second);
        second=0;
        std::printf("Painted tab closed, %d left\n", --cycles);
        if (cycles) openPaintedTab();
        else mbPostToUiThreadDelay(clickFirst,nullptr,2600);
    },nullptr,1 + (cycles%3)*25);
}
void openPaintedTab() {
    phase=1;
    second=mbCreateWebView();
    if (!second || second==active) { mbExitMessageLoop(); return; }
    mbOnPaintBitUpdated(second,paintedTab,nullptr);
    mbCallUiThreadAsync([](void*,void*) {
        mbResize(second,640,480);
        mbLoadHtmlWithBaseUrl(second,"<!doctype html><script>"
            "document.documentElement.style.background='#00ff00';"
            "function draw(){document.title=String(performance.now());requestAnimationFrame(draw)}draw()"
            "</script>","about:blank");
    },nullptr,nullptr);
}
void MB_CALL_TYPE title(mbWebView source, void*, const utf8* value) {
    if (tabs && value) {
        std::printf("Tab %lld: %s\n",static_cast<long long>(source),value);
        if (phase==0 && source==active && !std::strcmp(value,"First")) {
            if (cycles) { openPaintedTab(); return; }
            phase=1;
            second=mbCreateWebView();
            if (!second || second==active) { mbExitMessageLoop(); return; }
            mbOnTitleChanged(second,title,nullptr);
            mbCallUiThreadAsync([](void*,void*) {
                mbResize(second,640,480);
                mbLoadHtmlWithBaseUrl(second,"<!doctype html><script>window.count=100;document.title='Second'</script>","about:blank");
            },nullptr,nullptr);
        } else if (phase==1 && source==second && !std::strcmp(value,"Second")) {
            phase=2;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                mbDestroyWebView(second);
                second=0;
                // Exercise the first document again after deferred destruction.
                mbPostToUiThreadDelay(clickFirst,nullptr,2600);
            },nullptr,350);
        } else if (phase==2 && source==active && !std::strcmp(value,"Retained-42")) {
            title_ok=true;
            mbExitMessageLoop();
        }
        return;
    }
#if defined(__ANDROID__)
    if (pinching && value) {
        std::printf("Pinch title: %s\n",value);
        if (phase==0 && !std::strcmp(value,"Pinch-1000-640-480-0-0")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                // Scale by 1.25 and 1.6 around a noncentral point.
                mmbPinch(active,200,160,81920,true);
                mmbPinch(active,200,160,104858,false);
                mmbPinch(active,200,160,0,false);
            },nullptr,400);
        } else if (phase==1 && !std::strcmp(value,"Pinch-2000-320-240-100-80")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                mmbPinch(active,200,160,32768,true);
                mmbPinch(active,200,160,0,false);
            },nullptr,150);
        } else if (phase==2 && !std::strcmp(value,"Pinch-1000-640-480-0-0")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                // Also move the two fingers together by (40,20) while
                // zooming. The same CSS point must end up at (240,180).
                mmbPinch(active,200,160,81920,true);
                mmbScroll(active,200,160,(10<<16)|20,false);
                mmbPinch(active,220,170,104858,false);
                mmbScroll(active,220,170,(10<<16)|20,false);
                mmbPinch(active,240,180,0,false);
            },nullptr,150);
        } else if (phase==3 && !std::strcmp(value,"Pinch-2000-320-240-80-70")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                mmbPinch(active,240,180,32768,true);
                mmbPinch(active,240,180,0,false);
            },nullptr,150);
        } else if (phase==4 && !std::strcmp(value,"Pinch-1000-640-480-0-0")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                mbSetZoomFactor(active,1.25f);
            },nullptr,150);
        } else if (phase==5 && !std::strcmp(value,"Pinch-1000-512-384-0-0")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                mbResize(active,600,400);
            },nullptr,150);
        } else if (phase==6 && !std::strcmp(value,"Pinch-1000-480-320-0-0")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                mmbPinch(active,200,160,131072,true);
                mmbPinch(active,200,160,0,false);
            },nullptr,150);
        } else if (phase==7 && !std::strcmp(value,"Pinch-2000-240-160-80-64")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                // A new document inherits the 125% profile, not the pinch.
                mbLoadHtmlWithBaseUrl(active,R"HTML(<!doctype html><script>
                    const v=visualViewport, initialScale=v.scale;
                    v.onscroll=v.onresize=()=>document.title='Next-'+
                      [initialScale*1000,v.scale*1000,v.width,v.height,v.pageLeft,v.pageTop].map(Math.round).join('-');
                    v.onresize();</script>)HTML","https://example.org/next");
            },nullptr,150);
        } else if (phase==8 && !std::strcmp(value,"Next-1000-1000-480-320-0-0")) {
            title_ok=true;
            mbExitMessageLoop();
        }
        return;
    }
    if (scrolling && value) {
        std::printf("Scroll title: %s\n",value);
        if (phase==0 && !std::strcmp(value,"Scroll-ready")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                // Right-hand document: three updates of unequal distance.
                mmbScroll(active,480,240,-7*65536,true);
                mmbScroll(active,480,240,-42*65536,false);
                mmbScroll(active,480,240,-88*65536,false);
                mmbScroll(active,480,240,0,false);
            },nullptr,400);
        } else if (phase==1 && !std::strcmp(value,"Scroll-137-0")) {
            ++phase;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                // New gesture on another scroll node, moving horizontally.
                mmbScroll(active,100,240,static_cast<uint16_t>(-51),true);
                mmbScroll(active,100,240,0,false);
            },nullptr,150);
        } else if (phase==2 && !std::strcmp(value,"Scroll-137-51")) {
            title_ok=true;
            mbExitMessageLoop();
        }
        return;
    }
    if (editing && value) {
        static int step = 0;
        std::printf("Form title: %s\n",value);
        if (!std::strcmp(value, "Ready")) {
            mbPostToUiThreadDelay([](mbWebView,void*) {
                mbSetFocus(active);
                mbFireMouseEvent(active,MB_MSG_MOUSEMOVE,320,240,0);
                mbFireMouseEvent(active,MB_MSG_LBUTTONDOWN,320,240,MB_LBUTTON);
                mbFireMouseEvent(active,MB_MSG_LBUTTONUP,320,240,0);
            },nullptr,400);
        } else if (step == 0 && !std::strcmp(value,"Focused")) {
            ++step;
            mbPostToUiThreadDelay([](mbWebView,void*) {
                mmbEdit(active,11,1,0,"ceshi");
            },nullptr,250);
        } else if (step == 1 && !std::strcmp(value,"Typed-ceshi")) {
            ++step;
            mmbEdit(active,11,1,0,"测试");
        } else if (step == 2 && !std::strcmp(value,"Typed-测试")) {
            ++step;
            mmbEdit(active,7,1,0,"测试43");
        } else if (step == 3 && !std::strcmp(value,"Typed-测试43")) {
            ++step;
            mmbEdit(active,13,1,0,"");
        } else if (step == 4 && !std::strcmp(value,"Typed-测试4")) {
            ++step;
            mmbEdit(active,7,1,0,"2");
        } else if (step == 5 && !std::strcmp(value,"Typed-测试42")) {
            ++step;
            mmbEdit(active,7,1,0,"🚀");
        } else if (step == 6 && !std::strcmp(value,"Typed-测试42🚀")) {
            ++step;
            mmbEdit(active,7,0,0,"𠮷");
        } else if (step == 7 && !std::strcmp(value,"Typed-测试42🚀𠮷")) {
            ++step;
            mmbEdit(active,18,1,1,"");
        } else if (step == 8 && !std::strcmp(value,"Typed-测试42")) {
            title_ok=true;
            mbExitMessageLoop();
        }
        return;
    }
#endif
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
    if (tabs) {
        mbLoadHtmlWithBaseUrl(view,"<!doctype html><script>window.count=41;"
            "document.onclick=()=>document.title='Retained-'+(++count);document.title='First'</script>","about:blank");
        return;
    }
    if (pinching) {
        mbLoadHtmlWithBaseUrl(view,R"HTML(<!doctype html><style>body{margin:0}</style>
            <script>const v=visualViewport;
            v.onscroll=v.onresize=()=>document.title='Pinch-'+
              [v.scale*1000,v.width,v.height,v.pageLeft,v.pageTop].map(Math.round).join('-');
            v.onresize();</script>)HTML","about:blank");
        return;
    }
    if (scrolling) {
        mbLoadHtmlWithBaseUrl(view, R"HTML(<!doctype html><style>
            body{margin:0;height:4000px} #panel{position:fixed;inset:0 auto 0 0;width:200px;overflow:auto}
            #panel div{width:2000px;height:100px}</style>
            <div id="panel"><div></div></div><script>
            const box=document.querySelector('#panel');
            window.onscroll=box.onscroll=()=>document.title='Scroll-'+scrollY+'-'+box.scrollLeft;
            document.title='Scroll-ready';</script>)HTML","about:blank");
        return;
    }
    if (editing) {
        mbLoadHtmlWithBaseUrl(view, R"HTML(<!doctype html><meta charset="utf-8"><title>Ready</title>
            <input style="position:fixed;inset:10%;height:75%;width:75%"
                onfocus="document.title='Focused'" oninput="document.title='Typed-'+this.value">)HTML", "about:blank");
        return;
    }
    if (network_url) {
        mbLoadURL(view, network_url);
        return;
    }
    mbLoadHtmlWithBaseUrl(view, "<!doctype html><style>html{background:#00ff00}span{font:22px sans-serif}</style>"
        "<span id=x>MiniBlink 7</span><script>const label=document.getElementById('x');"
        "const box=label.getBoundingClientRect();"
        "if(box.width>40 && box.height>10) document.title='Blink-'+(Number(label.textContent.slice(-1))*6);"
        "else document.title='Missing font metrics'</script>", "about:blank");
}
}
int main(int argc, char** argv) {
    if (argc == 2) network_url = argv[1];
    else if (argc != 1) return 4;
    if (network_url && !std::strcmp(network_url,"--tabs")) { network_url=nullptr; tabs=true; }
    if (network_url && !std::strcmp(network_url,"--pipe-wait")) { network_url=nullptr; pipe_check=true; }
#if defined(__ANDROID__)
    if (network_url && !std::strcmp(network_url,"--tab-cycles")) { network_url=nullptr; tabs=true; cycles=24; }
    if (network_url && !std::strcmp(network_url,"--edit")) { network_url=nullptr; editing=true; }
    if (network_url && !std::strcmp(network_url,"--scroll")) { network_url=nullptr; scrolling=true; }
    if (network_url && !std::strcmp(network_url,"--pinch")) { network_url=nullptr; pinching=true; }
    alignas(64) static thread_local volatile unsigned char tls_alignment = 1;
    if (!tls_alignment) return 3;
    // Only the standalone test program reads a CA path. The APK receives
    // a read-only descriptor and uses this same registration before mbInit.
    static std::string trust;
    if (const char* path=std::getenv("MMB_CA_FILE"); path && *path) {
        auto input=std::fopen(path,"rb");
        if (!input) return 4;
        char block[4096];
        while (auto count=std::fread(block,1,sizeof(block),input)) {
            if (trust.size()+count>4*1024*1024) { std::fclose(input); return 4; }
            trust.append(block,count);
        }
        bool valid=!std::ferror(input) && !trust.empty();
        if (std::fclose(input) || !valid) return 4;
        mmbPageTrust(trust.data(),trust.size());
    }
#endif
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    std::puts("Initializing MiniBlink");
    mbInit(nullptr);
    auto view = mbCreateWebView();
    active = view;
    if (!view) return 1;
    if (pipe_check) {
        mbOnDocumentReadyInBlinkThread(view, [](mbWebView,void*,mbWebFrameHandle) {
            title_ok=checkPipeWait();
            mbExitMessageLoop();
        },nullptr);
    } else mbOnTitleChanged(view, title, nullptr);
    mini::Attachments attachments;
    attachments.listen(view, [](mini::Attachment file,void*) {
        bool ok=!file.error && file.data.size()==131072;
        for (size_t i=0;ok && i<file.data.size();++i)
            ok=static_cast<unsigned char>(file.data[i])==i%256;
        std::printf("Binary attachment %zu bytes, verified=%d\n",file.data.size(),ok);
        pixels_ok=title_ok=ok;
        mbExitMessageLoop();
    });
    mbOnLoadUrlFail(view, [](mbWebView, void*, const char*, void*) {
        std::puts("Top-level navigation failed");
        mbExitMessageLoop();
    }, nullptr);
    mbOnPaintBitUpdated(view, paint, nullptr);
    mbCallUiThreadAsync(load, &view, nullptr);
    mbPostToUiThreadDelay([](mbWebView, void*) { mbExitMessageLoop(); }, nullptr, cycles ? 45000 : 12000);
    std::puts("Running view loop");
    mbRunMessageLoop();
    if (second) mbDestroyWebView(second);
    mbDestroyWebView(view);
    mbUninit();
    if (editing || scrolling || pinching || tabs || pipe_check) return title_ok ? 0 : 2;
    std::printf("DOM title %d, green center %d\n", title_ok, pixels_ok);
    return title_ok && pixels_ok ? 0 : 2;
}

#include "command.hpp"
#include "worker.hpp"
#include "page_files.hpp"
#include "page_sockets.hpp"
#include "page_ip.hpp"
#include "mbvip/core/mb.h"
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <iostream>
#include <memory>
#include <unistd.h>
#include "../core/navigation.hpp"
#include "../core/attachment.hpp"
#include "../core/site_files.hpp"
#include <optional>

namespace {
struct Page;
struct Document { mbWebView view; mbWebFrameHandle frame; Page* page; unsigned generation; };
struct Page {
    mini::Request request;
    bool done=false;
    std::string result;
    std::atomic<unsigned> generation{};
    // Stable contexts owned until engine shutdown, including cancelled timers.
    std::deque<Document> documents;
    bool network_failed=false;
    std::optional<mini::Attachment> file;
};
void MB_CALL_TYPE extracted(mbWebView,void* data,mbJsExecState state,mbJsValue value) {
    const auto& doc=*static_cast<Document*>(data);
    auto& page=*doc.page;
    if (doc.generation!=page.generation.load()) return;
    const auto type=mbGetJsValueType(state,value);
    if (type!=kMbJsTypeString) {
        mini::log_line("Document script returned type "+std::to_string(type));
        return;
    }
    const char* result=mbJsToString(state,value);
    if (!result || !std::string_view(result).starts_with("MMB:")) {
        mini::log_line("Waiting for the first network document",true);
        return;
    }
    page.result=result+4;
    mini::log_line("Extracted "+std::to_string(page.result.size())+" bytes",true);
    page.done=true;
    mbExitMessageLoop();
}
void MB_CALL_TYPE extract(void* context,void*) {
    auto* doc=static_cast<Document*>(context);
    if (doc->generation!=doc->page->generation.load()) return;
    // A new view can emit a load callback for its initial blank document.
    // Enter V8 in a new task, after Blink finishes processing the load event.
    const char* script=(doc->page->request.title || !doc->page->request.download.empty()) ?
        "/^https?:$/.test(location.protocol) ? 'MMB:'+document.title : ''" :
        R"JS((() => {
            if (!/^https?:$/.test(location.protocol)) return '';
            const body = document.body || document.documentElement;
            const rendered = body.innerText;
            if (rendered) return 'MMB:' + rendered;
            // A document can finish loading before the first layout. Read
            // visible text nodes without including script, style or templates.
            const nodes = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
            const parts = [];
            while (nodes.nextNode()) {
                const node = nodes.currentNode;
                const parent = node.parentElement;
                if (!parent || parent.closest('script,style,noscript,template,[hidden]')) continue;
                if (getComputedStyle(parent).visibility !== 'visible') continue;
                let p = parent;
                while (p && getComputedStyle(p).display !== 'none') p = p.parentElement;
                if (!p && node.data.trim()) parts.push(node.data.trim());
            }
            return 'MMB:' + parts.join(' ');
        })())JS";
    mbRunJs(doc->view,doc->frame,script,FALSE,extracted,doc,nullptr);
}
void MB_CALL_TYPE ready(mbWebView view,void* data,mbWebFrameHandle frame) {
    if (!mbIsMainFrame(view,frame)) return;
    auto* page=static_cast<Page*>(data);
    auto& doc=page->documents.emplace_back(Document{view,frame,page,++page->generation});
    if (page->request.wait_ms) {
        mbPostToUiThreadDelay([](mbWebView, void* context) { extract(context,nullptr); },
                              &doc,page->request.wait_ms);
    } else mbCallUiThreadAsync(extract,&doc,nullptr);
}
void MB_CALL_TYPE load(void* context,void* handle) {
    auto& page=*static_cast<Page*>(context);
    auto view=*static_cast<mbWebView*>(handle);
    mbResize(view,1280,800);
    mbSetZoomFactor(view,page.request.zoom/100.f);
    mbLoadURL(view,page.request.url.c_str());
}
int render() {
    Page page{worker::receive(),false,{}};
    mini::log_line("Starting MiniBlink");
    mini::log_line("Offscreen viewport 1280 x 800",true);
    if(page.request.wait_ms) mini::log_line("Waiting after document ready (ms) "+std::to_string(page.request.wait_ms),true);
    // Keep vendor diagnostics out of the machine-readable document stream.
    if (!std::freopen("/dev/null","r",stdin) || !std::freopen("/dev/null","w",stdout)) return 3;
    int abi=worker::restrict_page(page.request.tcp_ports);
    if (abi) mini::log_line("Page file restrictions enabled, Landlock ABI "+std::to_string(abi),true);
    else if (page.request.require_landlock) throw std::runtime_error("Page requires Landlock ABI 3 or newer");
    else mini::log_line("Warning: Landlock ABI 3 unavailable, page files are unrestricted");
    if (abi>=4) mini::log_line("Page TCP bind restricted, outbound TCP ports: "+
        (page.request.tcp_ports.any()?std::to_string(page.request.tcp_ports.count()):std::string("unrestricted")),true);
    if (abi>=6) mini::log_line("Page signals and abstract Unix socket connections scoped",true);
    if (page.request.tcp_only) {
        worker::tcp_only();
        mini::log_line("Page network sockets restricted to TCP, DNS over TCP requested",true);
    }
    if (page.request.page_ips.count) worker::restrict_addresses(page.request.page_ips);
    if (auto storage=std::getenv("MMB_STORAGE_DIR"))
        mmbCookieProfile(mini::sites::cookieStore(storage));
    mbInit(nullptr);
    mbWebView view=mbCreateWebView();
    if (!view) throw std::runtime_error("View creation failed");
    mini::Attachments attachments;
    if (!page.request.download.empty()) {
        attachments.listen(view,[](mini::Attachment file,void* context) {
            auto& page=*static_cast<Page*>(context);
            page.file=std::move(file);
            page.done=true;
            ++page.generation;
            mbExitMessageLoop();
        },&page);
    }
    mbOnDocumentReadyInBlinkThread(view,ready,&page);
    mbOnLoadUrlFail(view,[](mbWebView, void* context, const char*, void*) {
        auto& page=*static_cast<Page*>(context);
        if (page.done || page.network_failed) return;
        page.network_failed=true;
        ++page.generation;
        auto reason=mmbNavigationError();
        mini::log_line(std::string("Main document request failed: ")+mini::navigation_error(reason));
        mini::log_line("Network error "+std::to_string(reason),true);
        mbExitMessageLoop();
    },&page);
    mini::log_line("Loading page");
    mbCallUiThreadAsync(load,&page,&view);
    mbPostToUiThreadDelay([](mbWebView, void*) { mbExitMessageLoop(); }, nullptr,
                          static_cast<size_t>(page.request.timeout)*1000);
    mbRunMessageLoop();
    char destination[512]{};
    if (mmbPendingForm(destination,sizeof(destination)))
        mini::log_line("Form resubmission skipped in non-interactive mode");
    mbDestroyWebView(view);
    mbUninit();
    if (mmbStorageStatus()) mini::log_line("Warning: website data not saved");
    if (auto denied=worker::denied_addresses.load(std::memory_order_relaxed))
        mini::log_line("Page --allow-ip rejected connection attempts: "+std::to_string(denied),!page.network_failed);
    if (page.network_failed) return 2;
    if (!page.done) throw std::runtime_error("Page timed out or extraction failed");
    if (!page.request.download.empty()) {
        if (!page.file) throw std::runtime_error("The server returned a document instead of an attachment");
        if (page.file->error) throw std::runtime_error(page.file->error);
        return worker::reply(page.file->data);
    }
    return worker::reply(page.result);
}
}
int main(int argc,char** argv) try {
    if (argc==2 && std::string_view(argv[1])=="--page-worker") return render();
    auto request=mini::command(argc,argv);
    if (request.url.empty()) return 0;
    std::cout.flush();
    std::string result;
    if (int error=worker::run(request,result)) return error;
    if (!request.download.empty()) {
        mini::save_attachment(request.download,result);
        mini::log_line("Saved attachment ("+std::to_string(result.size())+" bytes)");
        return 0;
    }
    for (char& ch:result) if ((static_cast<unsigned char>(ch)<32 && ch!='\n' && ch!='\t') || ch==127) ch=' ';
    std::cout<<result<<'\n'<<std::flush;
    if (!std::cout) return 4;
    mini::log_line("Document ready");
    return 0;
} catch (const std::exception& e) {
    mini::log_line(e.what());
    return 2;
}

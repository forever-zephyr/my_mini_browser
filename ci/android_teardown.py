"""Coordinate Android request cancellation and compositor shutdown on the CI copy."""


def replace_once(code, old, new):
    if code.count(old) != 1:
        raise RuntimeError("Review Android teardown at " + old.splitlines()[0])
    return code.replace(old, new)


def view(code):
    # VizHost and VizService finish on different runners. The last completion
    # schedules deletion on Blink. Both callbacks own the completion counter.
    return "#include <atomic>\n#include <memory>\n" + replace_once(code, """    int* aysnCount = (int*)malloc(sizeof(int));
    *aysnCount = 2;
    auto destroyCb = [self, aysnCount] {
        *aysnCount -= 1;
        if (0 != *aysnCount)
            return;
        ThreadCall::delayDestroySelf(self, RenderThreadImpl::get()->getTaskRunner(), 2000);
        free(aysnCount);
    };""", """    auto pending = std::make_shared<std::atomic<int>>(2);
    auto destroyCb = [self, pending] {
        if (pending->fetch_sub(1) == 1)
            ThreadCall::delayDestroySelf(self, RenderThreadImpl::get()->getTaskRunner(), 2000);
    };""")


# The server's member lock cannot protect the interval between reading its
# address on another thread and acquiring that lock. Use one process-lifetime
# lock for registration and detach only. SetServer and OnServerDestroy merely
# update the client's back pointer and are called with this lock already held.
guard = """#include "base/no_destructor.h"
#include "base/synchronization/lock.h"
namespace viz {
inline base::Lock& MiniBrowserSinkLinks() {
    static base::NoDestructor<base::Lock> links;
    return *links;
}
}
"""


def server(code):
    code = replace_once(code, """    if (client_) // for single process viz
        need_notif_client_destroy_ = client_->SetServer(this);""", """    if (client_) {
        base::AutoLock links(MiniBrowserSinkLinks());
        need_notif_client_destroy_ = client_->SetServer(this);
    }""")
    return guard + replace_once(code, """    base::AutoLock locker(client_lock_);
    if (need_notif_client_destroy_ && client_)
        client_->OnServerDestroy();""", """    {
        base::AutoLock links(MiniBrowserSinkLinks());
        base::AutoLock locker(client_lock_);
        if (need_notif_client_destroy_ && client_) {
            client_->OnServerDestroy();
            client_ = nullptr;
        }
    }""")


def client(code, pointer):
    detach = f"""    viz::CompositorFrameSinkSupport* sink = (viz::CompositorFrameSinkSupport*){pointer};
    {pointer} = nullptr;
    if (sink)
        sink->OnClientDestroy();"""
    return guard + replace_once(code, detach, f"""    {{
        base::AutoLock links(viz::MiniBrowserSinkLinks());
        auto* sink = static_cast<viz::CompositorFrameSinkSupport*>({pointer});
        {pointer} = nullptr;
        if (sink)
            sink->OnClientDestroy();
    }}""")


def navigation(code):
    # One view per Android service. Publish only the current main document
    # request, and only after its own IO thread has attached the curl handle.
    # A late start, response or release from an older request cannot replace it.
    code = "#include <atomic>\n" + replace_once(code, "namespace mbnet {", """namespace mbnet {
static std::atomic<int> mmbDocument{0};
extern "C" int mmbPendingDocument()
{
    int request = mmbDocument.load();
    return request > 0 ? request : 0;
}

static void retireDocument(int request)
{
    int expected = mmbDocument.load();
    if (expected == request || expected == -request)
        mmbDocument.compare_exchange_strong(expected, 0);
}

extern "C" void mmbStopDocument(mbWebView id, int request, void (*stopped)(int))
{
    content::ThreadCall::callBlinkThreadAsyncWithValid(MB_FROM_HERE, id,
        [id, request, stopped](content::MbWebView*) {
            if (request <= 0 || mmbDocument.load() != request) return;
            auto* manager = WebURLLoaderManager::sharedInstance();
            AutoLockJob hold(manager, request);
            auto* job = hold.lock();
            if (!job || job->m_mbwebviewId != id || job->isCancelled() ||
                job->responseFired() || !job->client() || job->m_downloadName.get() ||
                job->m_cacheForDownloadOpt == WebURLLoaderInternal::kCacheForDownloadYes ||
                job->m_frameType != blink::mojom::RequestContextFrameType::kTopLevel) return;
            int expected = request;
            if (!mmbDocument.compare_exchange_strong(expected, 0)) return;
            // Cancel schedules removal on the owning curl thread. Finish the
            // provisional client on Blink, just like a failed navigation.
            manager->cancel(request);
            manager->handleDidFail(job, blink::WebURLError(net::ERR_ABORTED,
                blink::WebURL(blink::KURL(job->firstRequest()->url))));
            content::ThreadCall::callUiThreadAsync(MB_FROM_HERE, [stopped, request] { stopped(request); });
        });
}
""")
    start = "    jobId = initializeHandleOnMainThread(job);"
    code = replace_once(code, start, start + """
    if (jobId > 0 && job->m_frameType == blink::mojom::RequestContextFrameType::kTopLevel &&
        !job->m_downloadName.get() && job->firstRequest()->url.SchemeIsHTTPOrHTTPS())
        mmbDocument.store(-jobId);""")
    attach = "    CURLMcode ret = curl_multi_add_handle(getCurrentThreadCurlMultiHandle(), job->m_handle);"
    code = replace_once(code, attach, attach + """
    if (!ret || ret == CURLM_CALL_MULTI_PERFORM) {
        int pending = -jobId;
        mmbDocument.compare_exchange_strong(pending, jobId);
    }""")
    for signature, request in (
        ("handleDidReceiveResponse(WebURLLoaderInternal* job)", "job->m_id"),
        ("handleDidFail(WebURLLoaderInternal* job, const blink::WebURLError& error)", "job->m_id"),
        ("removeLiveJobs(int jobId)", "jobId"),
    ):
        anchor = "void WebURLLoaderManager::" + signature + "\n{"
        code = replace_once(code, anchor, anchor + "\n    retireDocument(" + request + ");")
    return code


def apply(patch):
    patch("mbnet/WebURLLoaderManager.cpp", navigation)
    patch("content/browser/MbWebview.cpp", view)
    patch("components/viz/service/frame_sinks/compositor_frame_sink_support.cc", server)
    patch("content/viz/VizClient.cpp", lambda s: client(s, "m_vizServer"))
    patch("cc/mojo_embedder/async_layer_tree_frame_sink.cc", lambda s: client(s, "viz_server_"))

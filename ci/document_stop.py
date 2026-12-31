"""Expose only the active top-level provisional request to the two GUI hosts."""


def replace_once(code, old, new):
    if code.count(old) != 1:
        raise RuntimeError("Review document cancellation at " + old.splitlines()[0])
    return code.replace(old, new)


def navigation(code):
    # One view per page process. Publish only the current main document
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

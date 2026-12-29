"""Apply the same least-privilege view defaults on every target."""


def restrict_defaults(root):
    path = root / "content/browser/MbWebview.cpp"
    data = path.read_bytes()
    for setting in (
        b"allow_universal_access_from_file_urls = true",
        b"allow_file_access_from_file_urls = true",
        b"SetAllowScriptsToCloseWindows(true)",
        b"SetJavaScriptCanAccessClipboard(true)",
        b"SetDOMPasteAllowed(true)",
    ):
        if data.count(setting) != 1:
            raise ValueError("Review upstream preference: " + setting.decode())
        data = data.replace(setting, setting.replace(b"true", b"false"))
    path.write_bytes(data)


def remove_debug_bridge(root):
    # This browser has no native query API. Leave the normal frame lifecycle
    # callbacks alone and let Blink supply the worker context and web APIs.
    files = ("content/common/BindJsQuery.cpp", "content/browser/MbWebview.cpp",
             "content/renderer/RendererBlinkPlatformImpl.cpp", "mbnet/WebURLLoaderManager.cpp",
             "mbnet/WebURLLoaderManagerUtil.cpp", "mbnet/websocket/SocketStreamHandleCurl.cpp")
    for name in files:
        path = root / name
        src = path.read_bytes().replace(b"\r\n", b"\n")
        if name == files[0]:
            src = src[:src.index(b"static void mbConsoleLog(")] + b"} // namespace content\n"
            src = src.replace(b'#include "content/resources/InjectScript.h"', b'')
        elif name == files[1]:
            start = src.index(b"    BindJsQuery::bindFun(")
            src = src[:start] + src[src.index(b"\n", start):]
        elif name == files[2]:
            start = src.index(b"    v8::HandleScope handleScope(worker->GetIsolate());")
            src = src[:start] + b"    blink::Platform::WorkerContextCreated(worker);" + src[src.index(b"\n}", start):]
        else:
            if name == files[3]:
                start = src.index(b"static void handleExternalProtocol(")
                src = src[:start] + src[src.index(b"void WebURLLoaderManager::handleDidFail(", start):]
                # A failed provisional navigation never commits a new frame,
                # so Blink's document-finished callback may never fire. Notify
                # the host on its UI thread without retaining the network job.
                src = b'#include "content/common/ThreadCall.h"\n' + src
                marker = b"    handleExternalProtocol(url);"
                if src.count(marker) != 1:
                    raise ValueError("Review the provisional navigation failure path")
                src = src.replace(marker, b"""    if (job->m_frameType == blink::mojom::RequestContextFrameType::kTopLevel) {
        const auto id = job->m_mbwebviewId;
        content::ThreadCall::callUiThreadAsync(MB_FROM_HERE, [id, address = url.spec()] {
            auto* ids = common::LiveIdDetect::getMbWebviewIds();
            auto* view = static_cast<content::MbWebView*>(ids->getPtrLocked(id));
            if (!view) return;
            auto callback = view->getClosure().m_LoadUrlFailCallback;
            auto* param = view->getClosure().m_LoadUrlFailParam;
            ids->unlock(id, view);
            if (callback) callback(id, param, address.c_str(), nullptr);
        });
    }""")
            src = src.replace(b"CURLOPT_PROTOCOLS, kAllowedProtocols",
                              b"CURLOPT_PROTOCOLS, (long)(CURLPROTO_HTTP | CURLPROTO_HTTPS)")
        path.write_bytes(src)
    return files

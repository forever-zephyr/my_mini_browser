"""Apply shared view and navigation changes to the pinned runner copy."""
from pathlib import Path


def prepare_browser_sources(root, *, gui=True):
    from blob_slices import prepare as prepare_blob_slices
    from form_upload import prepare as prepare_upload
    from websocket_transport import prepare
    from pipe_wait import prepare as prepare_pipe_wait
    from site_data import prepare as prepare_site_data
    from cookie_adapter import prepare as prepare_cookies
    files = remove_debug_bridge(root)
    prepare_upload(root)
    view = root / "content/browser/MbWebview.cpp"
    # The pinned fork uses the profile factor for both layout and visual
    # magnification. At 125% this displays 156.25%. Only layout zoom is
    # propagated on navigation. Leave visual scaling to the viewport.
    src = view.read_bytes()
    zoom = (b"    webWiew->SetInitialPageScaleOverride(factor);\n"
            b"    webWiew->SetZoomFactorForDeviceScaleFactor(factor);\n"
            b"    webWiew->SetPageScaleFactor(factor);")
    if src.count(zoom) != 1:
        raise ValueError("Review the upstream page zoom implementation")
    view.write_bytes(src.replace(zoom, b"    webWiew->SetZoomFactorForDeviceScaleFactor(factor);"))
    if gui:
        from document_stop import navigation
        manager = root / "mbnet/WebURLLoaderManager.cpp"
        manager.write_bytes(navigation(manager.read_bytes().decode("latin1")).encode("latin1"))
        bridge = Path(__file__).with_name("page-visibility.inc").read_bytes()
        with view.open("ab") as stream:
            stream.write(b"\n" + bridge)
    # Keep same-document history entirely in Blink. The fork starts a new
    # HTTP request and builds a response pipe before deciding which kind of
    # commit it needs, including for a fragment or history.pushState().
    name = "content/renderer/WebLocalFrameClientImpl.cpp"
    path = root / name
    src = path.read_bytes().replace(b"\r\n", b"\n")
    start = src.index(b"void WebLocalFrameClientImpl::loadHistoryItem(")
    end = src.index(b"\n}", start)
    body = src[start:end]
    marker = b"    blink::HistoryItem* historyItem = item;\n"
    split = b"    if (!isSameDocument) {\n"
    if body.count(marker) != 1 or body.count(split) != 1 or body.count(b"beginNavigation(") != 1:
        raise ValueError("Review the upstream history loader")
    setup, blocks = body.split(split)
    cross, same = blocks.split(b"    } else {\n")
    if (not cross.startswith(b"        impl->CommitNavigation(") or
            not same.startswith(b"        impl->CommitSameDocumentNavigation(") or
            not same.endswith(b"\n    }") or b"params->" in same):
        raise ValueError("Review the history commit arguments")
    early = b"    if (isSameDocument) {\n" + same.removesuffix(b"    }") + b"        return;\n    }\n"
    body = setup.replace(marker, marker + early) + cross.removeprefix(b"    ").rstrip()
    path.write_bytes(src[:start] + body + src[end:])
    return (*files, name, prepare_history_controller(root), prepare(root), *prepare_pipe_wait(root),
            prepare_site_data(root), prepare_cookies(root), prepare_blob_slices(root),
            prepare_initial_navigation(root))


def prepare_initial_navigation(root):
    """Let Blink assign the first network document and its WindowAgent together."""
    name = "third_party/blink/renderer/core/frame/web_local_frame_impl.cc"
    path = root / name
    src = path.read_bytes().replace(b"\r\n", b"\n")
    old = b"""    LocalDOMWindow* origin_window = GetFrame()->DomWindow();
    SecurityOrigin* orig = origin_window->GetMutableSecurityOrigin();
    if (orig->Protocol().empty()) {
        url::Origin url_origin = url::Origin::Create((GURL)(KURL)(request.Url()));
        scoped_refptr<SecurityOrigin> new_security_origin = SecurityOrigin::CreateFromUrlOrigin(url_origin);
""" + b"        \n" + b"""
        new_security_origin->GrantLoadLocalResources();
        origin_window->GetSecurityContext().SetSecurityOriginForTesting(nullptr);
        origin_window->GetSecurityContext().SetSecurityOrigin(new_security_origin);
    }
""" + b"    \n"
    if src.count(old) != 1:
        raise ValueError("Review the upstream initial navigation origin override")
    # Mutating the initial empty document makes DocumentLoader reuse its old
    # WindowAgent for an HTTP document. That agent is absent from the factory's
    # HTTP map, so a later same-origin frame commit receives a different cluster.
    path.write_bytes(src.replace(old, b""))
    return name


def prepare_history_controller(root):
    # Blink checks its own forward/back counts before letting a script ask the
    # host to travel. The fork only increased Blink's offset on new entries.
    name = "content/browser/PageNavController.cpp"
    path = root / name
    src = path.read_bytes().replace(b"\r\n", b"\n")
    header = b'#include "content/browser/PageNavController.h"'
    append = b"        m_frameHistoryStates.push_back(frameEntrys);"
    start = src.index(b"void PageNavController::insertOrReplaceEntry(")
    end = src.index(b"\n}", start)
    if src.count(header) != 1 or src.count(append) != 1 or src[start:end].count(b"m_currentOffset = entryIndex;") != 1:
        raise ValueError("Review session history controller")
    src = src[:end] + b"""
    if (m_currentOffset >= 0 && m_currentOffset < static_cast<int>(m_frameHistoryStates.size())) {
        if (auto* view = frame->View())
            view->SetHistoryListFromNavigation(m_currentOffset, static_cast<int>(m_frameHistoryStates.size()));
    }""" + src[end:]
    src = src.replace(header, header +
                      b'\n#include "third_party/blink/public/common/history/session_history_constants.h"'
                      b'\n#include "third_party/blink/public/web/web_view.h"')
    src = src.replace(append, append + b"""
        if (m_frameHistoryStates.size() > blink::kMaxSessionHistoryEntries) {
            m_frameHistoryStates.EraseAt(0);
            --m_currentOffset;
        }""")
    # These entries never leave the renderer. The fork's PageState encoder
    # crashes in mojom::Element::set_bytes on a POST. Build an independent
    # history item in memory, retaining the body and script state by reference.
    start = src.index(b"void PageNavController::FrameHistoryItem::copyHistoryItem(")
    end = src.index(b"\n}", start)
    body = src[start:end]
    if (body.count(b"otherItem->ToPageState()") != 1 or
            body.count(b"it->SetFormContentType(other->FormContentType());") != 1):
        raise ValueError("Review the upstream session history copy")
    fields = body[body.index(b"    it->SetNavigationApiKey("):]
    src = src[:src.index(b"\n{", start)] + b"""
{
    blink::HistoryItem* other = item;
    auto* it = blink::MakeGarbageCollected<blink::HistoryItem>();
    it->SetNavigationApiState(other->GetNavigationApiState());
    it->SetTarget(other->Target());
""" + fields.replace(b"    //it->SetTarget(other.target());\n", b"") + b"""
    this->historyItem = it;""" + src[end:]
    path.write_bytes(src)
    return name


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
    # This private header is compiled into WebURLLoaderManager.cpp below.
    # A subframe, redirect or error document must not offer an attachment.
    header = root / "mbnet/WebURLLoaderManagerMainTask.h"
    data = header.read_bytes()
    old = b"if (job->m_downloadName.get() || (isDownloadResponse(job, contentType, contentLength) && !isRedirect))"
    if data.count(old) != 1:
        raise ValueError("Review attachment response dispatch")
    header.write_bytes(data.replace(old, b"""if (!isRedirect && job->m_response.HttpStatusCode() == 200 &&
            job->m_frameType == blink::mojom::RequestContextFrameType::kTopLevel &&
            (job->m_downloadName.get() || isDownloadResponse(job, contentType, contentLength)))"""))
    # This browser has no native query API. Leave the normal frame lifecycle
    # callbacks alone and let Blink supply the worker context and web APIs.
    files = ("content/common/BindJsQuery.cpp", "content/browser/MbWebview.cpp",
             "content/renderer/RendererBlinkPlatformImpl.cpp", "mbnet/WebURLLoaderManager.cpp",
             "mbnet/WebURLLoaderManagerUtil.cpp", "mbnet/websocket/SocketStreamHandleCurl.cpp",
             "third_party/blink/renderer/bindings/core/v8/local_window_proxy.cc")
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
            # Blink asks for different messages before and after assigning
            # FileList. The fork's missing resource branch calls DebugBreak.
            labels = b"    case IDS_FORM_MULTIPLE_FILES_BUTTON_LABEL:"
            count = b"    case IDS_AX_MEDIA_CURRENT_TIME_DISPLAY:\n    case IDS_AX_MEDIA_TIME_REMAINING_DISPLAY:\n        return parameter;"
            if src.count(labels) != 1 or src.count(count) != 1:
                raise ValueError("Review the file input localization hooks")
            src = src.replace(labels, b"""    case IDS_FORM_VALIDATION_VALUE_MISSING_FILE:
        return blink::WebString::FromUTF8("Please choose a file.");
    case IDS_FORM_VALIDATION_VALUE_MISSING_MULTIPLE_FILE:
        return blink::WebString::FromUTF8("Please choose one or more files.");
""" + labels)
            src = src.replace(count, b"""    case IDS_FORM_FILE_MULTIPLE_UPLOAD:
        return blink::WebString::FromUTF8(parameter.Utf8() + " files selected");
""" + count)
        elif name == files[6]:
            # An embedded HTML start page can still be missing its agent
            # cluster when the first navigation initializes the V8 context.
            # Use V8's unique per-context token and Blink's full CanAccess()
            # check in that case. Never construct a shared token without an ID.
            fast = b"    if (origin && !use_default_security_token)"
            isolated = b"        String frame_security_token = frame_security_origin->ToTokenForFastCheck();"
            if src.count(fast) != 1 or src.count(isolated) != 1:
                raise ValueError("Review Blink agent cluster assignment")
            src = src.replace(fast, b"    if (origin && !origin->AgentClusterId().is_empty() && !use_default_security_token)")
            src = src.replace(isolated, b"""        if (!frame_security_origin || frame_security_origin->AgentClusterId().is_empty()) {
            context->UseDefaultSecurityToken();
            return;
        }
""" + isolated)
        else:
            if name == files[3]:
                start = src.index(b"static void handleExternalProtocol(")
                src = src[:start] + src[src.index(b"void WebURLLoaderManager::handleDidFail(", start):]
                # A failed provisional navigation never commits a new frame,
                # so Blink's document-finished callback may never fire. Notify
                # the host on its UI thread without retaining the network job.
                src = b'''#include "content/common/ThreadCall.h"
// Accessed only on the host UI thread, for the duration of the failure callback.
static int mmb_error_reason = 0;
extern "C" int mmbNavigationError() { return mmb_error_reason; }
''' + src
                reason = b"resourceError->reason = -3;"
                if src.count(reason) != 1:
                    raise ValueError("Review the native network error conversion")
                src = src.replace(reason, b"""switch (msg->data.result) {
                case CURLE_COULDNT_RESOLVE_HOST: resourceError->reason = net::ERR_NAME_NOT_RESOLVED; break;
                case CURLE_COULDNT_CONNECT: resourceError->reason = net::ERR_CONNECTION_FAILED; break;
                case CURLE_OPERATION_TIMEDOUT: resourceError->reason = net::ERR_TIMED_OUT; break;
                case CURLE_SSL_CACERT_BADFILE:
                case CURLE_PEER_FAILED_VERIFICATION: resourceError->reason = net::ERR_CERT_INVALID; break;
                case CURLE_SSL_CONNECT_ERROR: resourceError->reason = net::ERR_SSL_PROTOCOL_ERROR; break;
                case CURLE_TOO_MANY_REDIRECTS: resourceError->reason = net::ERR_TOO_MANY_REDIRECTS; break;
                case CURLE_BAD_CONTENT_ENCODING: resourceError->reason = net::ERR_CONTENT_DECODING_FAILED; break;
                case CURLE_RECV_ERROR: resourceError->reason = net::ERR_CONNECTION_RESET; break;
                case CURLE_ABORTED_BY_CALLBACK: resourceError->reason = net::ERR_ABORTED; break;
                default: resourceError->reason = net::ERR_FAILED; break;
                }""")
                marker = b"    handleExternalProtocol(url);"
                if src.count(marker) != 1:
                    raise ValueError("Review the provisional navigation failure path")
                src = src.replace(marker, b"""    if (job->m_frameType == blink::mojom::RequestContextFrameType::kTopLevel) {
        const auto id = job->m_mbwebviewId;
        content::ThreadCall::callUiThreadAsync(MB_FROM_HERE, [id, address = url.spec(), reason = error.reason()] {
            auto* ids = common::LiveIdDetect::getMbWebviewIds();
            auto* view = static_cast<content::MbWebView*>(ids->getPtrLocked(id));
            if (!view) return;
            auto callback = view->getClosure().m_LoadUrlFailCallback;
            auto* param = view->getClosure().m_LoadUrlFailParam;
            ids->unlock(id, view);
            if (callback) {
                int previous = mmb_error_reason;
                mmb_error_reason = reason;
                callback(id, param, address.c_str(), nullptr);
                mmb_error_reason = previous;
            }
        });
    }""")
            src = src.replace(b"CURLOPT_PROTOCOLS, kAllowedProtocols",
                              b"CURLOPT_PROTOCOLS, (long)(CURLPROTO_HTTP | CURLPROTO_HTTPS)")
        path.write_bytes(src)
    return files

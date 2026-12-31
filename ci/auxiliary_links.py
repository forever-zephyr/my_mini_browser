"""Open a trusted top-level link in a fresh GUI renderer, without a WindowProxy."""
from pathlib import Path


def prepare(root):
    def edit(name, pairs):
        path = root / name
        code = path.read_bytes().decode("latin1").replace("\r\n", "\n")
        for before, after in pairs:
            if code.count(before) != 1:
                raise ValueError("Review tab link dispatch in " + name + ": " + before[:55])
            code = code.replace(before, after)
        path.write_bytes(code.encode("latin1"))

    # The public mbCreateViewCallback has already lost the triggering event,
    # sandbox flags and request method. Decide before the embedder sees it.
    name = "third_party/blink/renderer/core/page/chrome_client_impl.cc"
    code = (root / name).read_bytes().decode("latin1").replace("\r\n", "\n")
    start = code.index("    if (!frame->GetPage()", code.index("Page* ChromeClientImpl::CreateWindowDelegate("))
    end = code.index("\n}", start)
    if code[start:end].count("->CreateNewWindow(") != 1:
        raise ValueError("Review Blink auxiliary window creation")
    bridge = Path(__file__).with_name("tab-link.inc").read_text(encoding="ascii")
    edit(name, [("namespace blink {", bridge + "\nnamespace blink {"),
                (code[start:end], """    if (!frame->GetPage() || frame->GetPage()->Paused() || !frame->IsOutermostMainFrame() ||
        !frame->GetDocument() || frame->GetDocument()->hidden() ||
        sandbox_flags != network::mojom::blink::WebSandboxFlags::kNone ||
        !EqualIgnoringASCIICase(name, "_blank") ||
        r.GetClientNavigationReason() != ClientNavigationReason::kAnchorClick ||
        r.GetTriggeringEventInfo() != mojom::blink::TriggeringEventInfo::kFromTrustedEvent)
        return nullptr;
    const auto& request = r.GetResourceRequest();
    const auto& url = request.Url();
    if (!request.HasUserGesture() || request.HttpMethod() != "GET" ||
        !url.IsValid() || !url.ProtocolIsInHTTPFamily() || !url.User().empty() || !url.Pass().empty() ||
        url.GetString().length() > 8192)
        return nullptr;
    std::string target = url.GetString().Utf8();
    if (target.empty() || target.size() > 8192 || !LocalFrame::ConsumeTransientUserActivation(frame))
        return nullptr;
    consumed_user_gesture = true;
    const bool same = frame->GetDocument()->SiteForCookies().IsFirstPartyWithSchemefulMode((GURL)url, true);
    offerTabLink(target, same);
    return nullptr;""")])

    # Preserve the original loadUrl symbol and class layout used by baseline
    # objects. Carry the site bit through startup retries and on the actual
    # request, never as a process-wide "next navigation" flag or HTTP header.
    decl = "    void loadUrl(const char* urlStr);"
    edit("content/browser/MbWebview.h", [(decl, decl + "\n    void loadNetworkUrl(const char* urlStr, bool crossSite);")])
    edit("content/browser/MbWebview.cpp", [
        ("void MbWebView::loadUrl(const char* urlStr)\n{", """void MbWebView::loadUrl(const char* urlStr)
{
    loadNetworkUrl(urlStr, false);
}

extern "C" void mmbLoadCrossSiteLink(mbWebView id, const char* url)
{
    ThreadCall::callBlinkThreadAsyncWithValid(MB_FROM_HERE, id,
        [text = std::string(url)](MbWebView* self) {
            self->loadNetworkUrl(text.c_str(), true);
        });
}

void MbWebView::loadNetworkUrl(const char* urlStr, bool crossSite)
{"""),
        ("[urlPtrTemp](MbWebView* self)", "[urlPtrTemp, crossSite](MbWebView* self)"),
        ("self->loadUrl(urlPtrTemp->c_str());", "self->loadNetworkUrl(urlPtrTemp->c_str(), crossSite);"),
        ("extern void markHostNavigation(blink::WebURLRequest&);",
         "extern void markHostNavigation(blink::WebURLRequest&, bool);"),
        ("markHostNavigation(urlRequest);", "markHostNavigation(urlRequest, crossSite);")])
    edit("content/renderer/WebLocalFrameClientImpl.cpp", [
        ("void markHostNavigation(blink::WebURLRequest& request)",
         "void markHostNavigation(blink::WebURLRequest& request, bool crossSite)"),
        ("data->set_transition_type(ui::PAGE_TRANSITION_TYPED);",
         "data->set_transition_type(crossSite ? ui::PAGE_TRANSITION_FROM_API : ui::PAGE_TRANSITION_TYPED);"),
        ("        else if ((data && static_cast<int>(data->transition_type())", """        else if (data && static_cast<int>(data->transition_type()) == static_cast<int>(ui::PAGE_TRANSITION_FROM_API))
            request->site_for_cookies = ::net::SiteForCookies();
        else if ((data && static_cast<int>(data->transition_type())""")])
    return name

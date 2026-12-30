"""Retain top-level POST history in Blink and defer resubmission until a native answer."""
from pathlib import Path


def prepare(root):
    frame = root / "content/renderer/WebLocalFrameClientImpl.cpp"
    loader = root / "mbnet/LoaderFactoryImpl.cpp"
    code = frame.read_bytes().decode("latin1").replace("\r\n", "\n")

    def replace(old, new):
        nonlocal code
        if code.count(old) != 1:
            raise ValueError("Review form navigation at " + old[:70])
        code = code.replace(old, new)

    replace("namespace content {", """#include <climits>
#include <cstring>
#include <deque>
#include <mutex>
#include "third_party/blink/public/common/history/session_history_constants.h"
#include "third_party/blink/renderer/core/loader/history_item.h"
#include "third_party/blink/renderer/platform/loader/fetch/resource_request.h"
#include "third_party/blink/public/mojom/fetch/fetch_api_request.mojom-shared.h"

namespace mbnet {
void rememberFormHistory(const blink::WebNavigationInfo*, const blink::WebHistoryItem&);
}
namespace content {""")
    replace("    std::unique_ptr<String> downloadName\n    )\n{\n    if (!decidePolicyForNavigation",
            """    std::unique_ptr<String> downloadName,
    const blink::WebHistoryItem& formHistory = {}
    )
{
    if (!decidePolicyForNavigation""")
    replace("    mbnet::BodyLoaderClient* client = new mbnet::BodyLoaderClient(",
            """    if (!formHistory.IsNull()) mbnet::rememberFormHistory(info.get(), formHistory);
    mbnet::BodyLoaderClient* client = new mbnet::BodyLoaderClient(""")
    # A cross-site POST returning via Back must not inherit the outgoing page's context.
    replace("        if (toolbar && current && current->GetExtraData())", """        if (!formHistory.IsNull())
            request->site_for_cookies = info->url_request.SiteForCookies();
        else if (toolbar && current && current->GetExtraData())""")
    gate = Path(__file__).with_name("form-navigation.inc").read_text(encoding="ascii")
    start = "void WebLocalFrameClientImpl::BeginNavigation(std::unique_ptr<blink::WebNavigationInfo> info)\n{"
    replace(start, gate + "\n" + start + """
    if (m_frame->IsOutermostMainFrame()) {
        invalidateForm();
        using Load = blink::WebFrameLoadType;
        if ((info->frame_load_type == Load::kReload || info->frame_load_type == Load::kReloadBypassingCache) &&
                info->url_request.HttpMethod().Utf8() == "POST") {
            deferForm(m_frame, std::move(info));
            return;
        }
    }""")
    replace("    m_frame->UpdateCurrentHistoryItem();", """    m_frame->UpdateCurrentHistoryItem();
    formCommitted(m_frame);""")
    replace("    m_frame->Close(blink::DetachReason::kFrameDeletion);",
            """    if (m_frame->IsOutermostMainFrame()) invalidateForm();
    m_frame->Close(blink::DetachReason::kFrameDeletion);""")
    # Same-document entries have already returned in view_defaults.py. For a
    # POST wait for a real response instead of precommitting a synthetic GET.
    anchor = "    blink::HistoryItem* historyItem = item;\n"
    replace(anchor, anchor + """    if (frame->IsOutermostMainFrame()) {
        invalidateForm();
        if (!isSameDocument && !item.HttpBody().IsNull()) {
            auto info = std::make_unique<blink::WebNavigationInfo>();
            info->frame_type = blink::mojom::RequestContextFrameType::kTopLevel;
            info->frame_load_type = blink::WebFrameLoadType::kBackForward;
            info->navigation_type = blink::kWebNavigationTypeFormResubmittedBackForward;
            auto& request = info->url_request;
            request.ToMutableResourceRequest() = historyItem->GenerateResourceRequest(blink::mojom::FetchCacheMode::kValidateCache);
            const auto& entries = firstPartyForms();
            if (std::find(entries.begin(), entries.end(), item.ItemSequenceNumber()) != entries.end())
                request.SetSiteForCookies(::net::SiteForCookies::FromUrl((GURL)historyItem->Url()));
            else
                request.SetSiteForCookies(::net::SiteForCookies());
            deferForm(frame, std::move(info), item);
            return;
        }
    }
""")
    frame.write_bytes(code.encode("latin1"))

    code = loader.read_bytes().decode("latin1").replace("\r\n", "\n")
    # The two patched translation units communicate by pending request identity.
    # Never extend the layout of the shared Blink or MiniBlink objects.
    replace("namespace mbnet {", """#include <map>
namespace mbnet {
static auto& formLoads()
{
    static auto* entries = new std::map<const blink::WebNavigationInfo*, blink::WebHistoryItem>;
    return *entries;
}

void rememberFormHistory(const blink::WebNavigationInfo* info, const blink::WebHistoryItem& item)
{
    formLoads().emplace(info, item);
}""")
    replace("BodyLoaderClient::~BodyLoaderClient()\n{", """BodyLoaderClient::~BodyLoaderClient()
{
    formLoads().erase(m_info.get());""")
    replace("    pending.SetUrl(newUrl);", """    pending.SetUrl(newUrl);
    // This fork supplies the old method in newMethod. Match curl's POST
    // rewrite on 301/302/303, leaving 307 and 308 bodies intact.
    const int status = passedRedirectResponse.HttpStatusCode();
    if ((status == 301 || status == 302 || status == 303) && pending.HttpMethod().Utf8() == "POST") {
        pending.SetHttpMethod(blink::WebString::FromASCII("GET"));
        pending.SetHttpBody(blink::WebHTTPBody());
    }""")
    replace("    if (m_info->frame_load_type == blink::WebFrameLoadType::kBackForward)\n        return;",
            """    auto form = formLoads().find(m_info.get());
    if (m_info->frame_load_type == blink::WebFrameLoadType::kBackForward && form == formLoads().end())
        return;""")
    replace("    navigationParams->url = url;", """    navigationParams->url = url;
    if (form != formLoads().end()) navigationParams->history_item = form->second;
    auto& submitted = m_info->url_request;
    if (frame->IsOutermostMainFrame() && submitted.HttpMethod().Utf8() == "POST") {
        navigationParams->http_method = submitted.HttpMethod();
        navigationParams->http_body = submitted.HttpBody();
        navigationParams->http_content_type = submitted.HttpHeaderField(blink::WebString::FromASCII("Content-Type"));
    }""")
    loader.write_bytes(code.encode("latin1"))

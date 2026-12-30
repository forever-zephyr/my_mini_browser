"""Use Chromium's cookie parser with the source-built curl on all three targets."""
from pathlib import Path


def prepare(root):
    name = "mbnet/cookies/WebCookieJarCurlImpl.cpp"
    path = root / name
    source = path.read_bytes().decode("latin1").replace("\r\n", "\n")

    def replace(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"Review the cookie adapter at {old[:60]}")
        source = source.replace(old, new)

    replace("namespace mbnet {", """#include <map>
#include "net/cookies/canonical_cookie.h"
#include "net/cookies/cookie_util.h"
#include "net/cookies/parsed_cookie.h"
#include "services/network/public/cpp/resource_request.h"
namespace mbnet {""")
    begin = source.index("static bool domainMatch(")
    end = source.index("void WebCookieJarImpl::setCookiesFromDOM(", begin)
    adapter = Path(__file__).with_name("cookie-adapter.inc").read_text(encoding="ascii")
    transfer = Path(__file__).with_name("cookie-transfer.inc").read_text(encoding="ascii")
    replace(source[begin:end], adapter + "\n" + transfer + "\n")
    begin = source.index("    std::string cookieJarFullPath", source.index("void WebCookieJarImpl::setCookiesFromDOM("))
    end = source.index("\n}", begin)
    replace(source[begin:end], """    const auto now = base::Time::Now();
    const ::net::ParsedCookie parsed(value);
    // The seven-column curl format cannot represent a partition key.
    if (!parsed.IsValid() || parsed.IsPartitioned() || parsed.IsHttpOnly())
        return;
    auto entry = ::net::CanonicalCookie::Create((GURL)url, value, now, std::nullopt,
        std::nullopt, ::net::CookieSourceType::kScript, nullptr);
    if (!entry || entry->Name().empty() || entry->Domain().empty() ||
        (entry->SecureAttribute() && !url.ProtocolIs("https")))
        return;
    const std::string line = formatForCurl(*entry, now);
    if (line.empty())
        return;
    CURL* handle = curl_easy_init();
    if (!handle)
        return;
    if (curl_easy_setopt(handle, CURLOPT_SHARE, m_curlShareHandle) == CURLE_OK) {
        WTF::Locker<WTF::RecursiveMutex> lock(*sharedResourceMutex(CURL_LOCK_DATA_COOKIE));
        syncProfile(handle);
        if (mayUpdateCookie(handle, *entry, url.ProtocolIs("https"), false))
            storeCookie(handle, line, *entry);
    }
    curl_easy_cleanup(handle);""")
    replace("if (domainMatch(domain, info->url.Host().Utf8()))",
            "if (::net::cookie_util::IsDomainMatch(domain, info->url.Host().Utf8()))")
    replace("addMatchingCurlCookie(cookieLine, domain, path, cookiesBuilder, true);",
            """cookiesBuilder.clear();
            addMatchingCurlCookie(cookieLine, domain, path, cookiesBuilder, false, url.ProtocolIs("https"));""")
    replace("addMatchingCurlCookie(cookie, domain, path, cookiesBuilder, httponly);",
            'addMatchingCurlCookie(cookie, domain, path, cookiesBuilder, httponly, url.ProtocolIs("https"));')
    begin = source.index("void WebCookieJarImpl::flushCurlCookie(CURL* curl)")
    end = source.index("\n}", begin)
    replace(source[begin:end], """void WebCookieJarImpl::flushCurlCookie(CURL* curl)
{
    if (curl && curl_easy_setopt(curl, CURLOPT_SHARE, m_curlShareHandle) == CURLE_OK)
        syncProfile(curl);""")
    begin = source.index("void setCookiePath(CURL* handle, std::string cookieJarPath)")
    end = source.index("\n}", begin)
    replace(source[begin:end], """void setCookiePath(CURL* handle, std::string)
{
    curl_easy_setopt(handle, CURLOPT_COOKIEFILE, "");
    syncProfile(handle);""")
    replace('    curl_easy_setopt(handle, CURLOPT_COOKIESESSION, 1);\n'
            '    curl_easy_setopt(handle, CURLOPT_COOKIELIST, "RELOAD");\n', "")
    if "CURLOPT_COOKIEJAR" in source:
        raise ValueError("Review unexpected file-backed cookie jar")
    path.write_bytes(source.encode("latin1"))

    # Already part of the shared network boundary in view_defaults.py.
    path = root / "mbnet/WebURLLoaderManager.cpp"
    source = path.read_bytes().decode("latin1").replace("\r\n", "\n")
    begin = source.index("static std::string getDefaultCookiesFullpath()")
    end = source.index("\n}", begin)
    replace(source[begin:end], """void attachCookieTransfer(CURL*, int, CURLSH*, const ::network::ResourceRequest&);
int cookieTransferJob(CURL*);
void receiveCookie(CURL*, const char*, size_t);
void closeCookieTransfer(CURL*);

static std::string getDefaultCookiesFullpath()
{
    return {};""")
    replace("    job->m_hasCallResponse = true;", """    if (totalSize >= 11 && curl_strnequal(ptr, "Set-Cookie:", 11))
        receiveCookie(job->m_handle, ptr + 11, totalSize - 11);
    job->m_hasCallResponse = true;""")
    replace("            std::string key = it.name();", """            std::string key = it.name();
            if (base::EqualsCaseInsensitiveASCII(key, "Cookie") || base::EqualsCaseInsensitiveASCII(key, "Cookie2"))
                continue;""")
    replace("    curl_easy_setopt(job->m_handle, CURLOPT_PRIVATE, jobId);\n", "")
    begin = source.index("    if (info->pageNetExtraData && info->pageNetExtraData->getCurlShareHandle()) {")
    end = source.index("    curl_easy_setopt(job->m_handle, CURLOPT_DNS_CACHE_TIMEOUT", begin)
    replace(source[begin:end], """    CURLSH* profile = m_shareCookieJar->getCurlShareHandle();
    if (info->pageNetExtraData && info->pageNetExtraData->getCurlShareHandle()) {
        profile = info->pageNetExtraData->getCurlShareHandle();
        job->m_pageNetExtraData = info->pageNetExtraData;
    }
    attachCookieTransfer(job->m_handle, jobId, profile, *job->firstRequest());
""")
    end = source.index('\n    if ("GET" == info->method)', source.index("setCookiePath(job->m_handle, cookieJarFullPath);"))
    begin = source.rindex("\n    {\n", 0, end)
    if source[begin:end].count("setCookiePath(") != 1:
        raise ValueError("Review cookie path initialization")
    replace(source[begin:end], "\n")
    begin = source.index("        char* info = NULL;\n        CURLcode err = curl_easy_getinfo(handle, CURLINFO_PRIVATE")
    end = source.index("        DCHECK(jobId > 0);", begin)
    replace(source[begin:end], "        int jobId = cookieTransferJob(handle);\n")
    replace("curl_easy_cleanup(job->m_handle);", "closeCookieTransfer(job->m_handle);")
    replace("    curl_easy_cleanup(handle);", "    closeCookieTransfer(handle);")
    begin = source.index("        curl_easy_setopt(job->m_handle, CURLOPT_PRIVATE, nullptr);")
    end = source.index("\n    }", begin)
    # removeFromCurlOnIoThread has already released the handle.
    replace(source[begin:end], "")
    path.write_bytes(source.encode("latin1"))

    # beginNavigation builds a fresh network request instead of using Blink's
    # subresource conversion. The parent document supplies the ancestor chain.
    path = root / "content/renderer/WebLocalFrameClientImpl.cpp"
    source = path.read_bytes().decode("latin1").replace("\r\n", "\n")
    replace('#include "content/renderer/WebLocalFrameClientImpl.h"',
            '#include "content/renderer/WebLocalFrameClientImpl.h"\n'
            '#include "third_party/blink/public/platform/web_security_origin.h"')
    # A native address entry otherwise inherits the old document's origin
    # from WebLocalFrameImpl::Load. Keep the marker out of the HTTP headers.
    replace("void setRequestHead(blink::WebLocalFrame* webFrame, blink::WebURLRequest& request)",
            """void markHostNavigation(blink::WebURLRequest& request)
{
    auto data = base::MakeRefCounted<mbnet::WebURLRequestExtraDataWrap>();
    data->set_transition_type(ui::PAGE_TRANSITION_TYPED);
    request.SetURLRequestExtraData(data);
}

void setRequestHead(blink::WebLocalFrame* webFrame, blink::WebURLRequest& request)""")
    replace("    req.SetURLRequestExtraData(extraData);", """    const auto& oldData = req.GetURLRequestExtraData();
    if (oldData) extraData->set_transition_type(oldData->transition_type());
    req.SetURLRequestExtraData(extraData);""")
    replace("    request->method = info->url_request.HttpMethod().Utf8();", """    request->method = info->url_request.HttpMethod().Utf8();
    request->is_outermost_main_frame = frame->IsOutermostMainFrame();
    if (request->is_outermost_main_frame) {
        const auto& data = info->url_request.GetURLRequestExtraData();
        const auto origin = info->url_request.RequestorOrigin();
        // The embedder attaches ExtraData only to committed cross-site
        // documents. A native reload retains their original classification.
        // Blink flags location.reload() as a client redirect instead.
        using Load = blink::WebFrameLoadType;
        auto* current = frame->GetDocumentLoader();
        const bool toolbar = !info->is_client_redirect &&
            (info->frame_load_type == Load::kReload || info->frame_load_type == Load::kReloadBypassingCache);
        if (toolbar && current && current->GetExtraData())
            request->site_for_cookies = ::net::SiteForCookies();
        else if ((data && static_cast<int>(data->transition_type()) == static_cast<int>(ui::PAGE_TRANSITION_TYPED)) ||
            (origin.IsNull() && info->frame_load_type == blink::WebFrameLoadType::kBackForward))
            request->site_for_cookies = ::net::SiteForCookies::FromUrl(request->url);
        else if (!origin.IsNull())
            request->site_for_cookies = ::net::SiteForCookies::FromOrigin(static_cast<::url::Origin>(origin));
        // BodyLoaderClient owns the WebNavigationInfo through redirects
        // until commit. It must use the same initial site as the transfer.
        info->url_request.SetSiteForCookies(request->site_for_cookies);
    } else if (auto* parent = frame->Parent(); parent && parent->IsWebLocalFrame()) {
        const auto document = parent->ToWebLocalFrame()->GetDocument();
        if (!document.IsNull()) request->site_for_cookies = document.SiteForCookies();
    }""")
    path.write_bytes(source.encode("latin1"))
    path = root / "content/browser/MbWebview.cpp"
    source = path.read_bytes().decode("latin1")
    replace("    setRequestHead((blink::WebLocalFrame*)navigationControl, urlRequest);",
            """    setRequestHead((blink::WebLocalFrame*)navigationControl, urlRequest);
    extern void markHostNavigation(blink::WebURLRequest&);
    markHostNavigation(urlRequest);""")
    path.write_bytes(source.encode("latin1"))
    return name


def prepare_navigation(root):
    # Keep the redirect state on the pending request, never on the view.
    # Failed requests, downloads and concurrent subframes cannot change the
    # active document's next reload. No changes to Blink object layouts.
    name = "mbnet/LoaderFactoryImpl.cpp"
    path = root / name
    code = path.read_bytes().decode("latin1").replace("\r\n", "\n")

    def replace(before, after):
        nonlocal code
        if code.count(before) != 1:
            raise ValueError("Review navigation commit at " + before[:65])
        code = code.replace(before, after)

    replace("namespace mbnet {", """#include "net/cookies/site_for_cookies.h"
#include "third_party/blink/public/web/web_document_loader.h"
namespace mbnet {

class CrossSiteDocument final : public blink::WebDocumentLoader::ExtraData {
public:
    std::unique_ptr<blink::WebDocumentLoader::ExtraData> Clone() override
    {
        return std::make_unique<CrossSiteDocument>();
    }
};""")
    replace("    m_info->url_request.SetUrl(newUrl);", """    // Include every URL, even a cross-site hop returning to its origin.
    auto& pending = m_info->url_request;
    if (!pending.SiteForCookies().IsFirstPartyWithSchemefulMode((GURL)(blink::KURL)pending.Url(), true))
        pending.SetSiteForCookies(::net::SiteForCookies());
    pending.SetUrl(newUrl);""")
    replace("""    if (navigationControl && !m_isDownload)
        navigationControl->CommitNavigation(std::move(navigationParams), nullptr);""",
            """    if (navigationControl && !m_isDownload) {
        std::unique_ptr<blink::WebDocumentLoader::ExtraData> marker;
        if (frame->IsOutermostMainFrame() &&
            !m_info->url_request.SiteForCookies().IsFirstPartyWithSchemefulMode((GURL)url, true))
            marker = std::make_unique<CrossSiteDocument>();
        navigationControl->CommitNavigation(std::move(navigationParams), std::move(marker));
    }""")
    path.write_bytes(code.encode("latin1"))
    from form_navigation import prepare as prepare_forms
    prepare_forms(root)
    return name


def prepare_context(root):
    manager = "content/browser/RestrictedCookieManagerImpl.cpp"
    handshake = "mbnet/websocket/WebSocketHandshake.cpp"
    path = root / manager
    code = path.read_bytes().decode("latin1").replace("\r\n", "\n")

    def guard(method, body):
        nonlocal code
        result, function = method.split()
        marker = f"{result} RestrictedCookieManagerImpl::{function}("
        if code.count(marker) != 1:
            raise ValueError("Review cookie method " + method)
        index = code.index(marker)
        index = code.index("\n{\n", index) + 3
        code = code[:index] + body + "\n" + code[index:]

    guard("bool GetCookiesString", """    if (!site_for_cookies.IsFirstPartyWithSchemefulMode((GURL)url, true)) {
        *out_cookies = WTF::String::FromUTF8("");
        *out_version = 0;
        return true;
    }""")
    guard("bool SetCookieFromString", """    if (!site_for_cookies.IsFirstPartyWithSchemefulMode((GURL)url, true))
        return true;""")
    guard("void GetAllForUrl", """    if (!siteForCookies.IsFirstPartyWithSchemefulMode((GURL)url, true)) {
        std::move(callback).Run(WTF::Vector<::network::mojom::blink::CookieWithAccessResultPtr>());
        return;
    }""")
    guard("void SetCanonicalCookie", """    if (!site_for_cookies.IsFirstPartyWithSchemefulMode((GURL)url, true) || cookie.IsPartitioned()) {
        std::move(callback).Run(false);
        return;
    }""")
    if code.count("*out_cookies_enabled = true;") != 1:
        raise ValueError("Review cookie access reporting")
    code = code.replace("*out_cookies_enabled = true;",
                        "*out_cookies_enabled = site_for_cookies.IsFirstPartyWithSchemefulMode((GURL)url, true);")
    path.write_bytes(code.encode("latin1"))
    path = root / handshake
    code = path.read_bytes().decode("latin1").replace("\r\n", "\n")
    before = "    WebCookieJarImpl* cookieJar = (WebCookieJarImpl*)toCookieJar(window);"
    if code.count(before) != 1 or code.count("namespace mbnet {") != 1:
        raise ValueError("Review WebSocket cookie lookup")
    code = code.replace("namespace mbnet {", """#include "third_party/blink/renderer/core/dom/document.h"
#include "net/cookies/site_for_cookies.h"
namespace mbnet {""")
    code = code.replace(before, """    auto* document = window.document();
    if (!document || !document->SiteForCookies().IsFirstPartyWithSchemefulMode((GURL)url, true))
        return {};
""" + before)
    # This string goes directly into an HTTP upgrade request. The DOM
    # and Cookie Store paths still exclude HttpOnly records.
    before = "return cookieJar->cookieRequestHeaderFieldValue(url, /*document.FirstPartyForCookies()*/ blink::WebURL());"
    if code.count(before) != 1:
        raise ValueError("Review WebSocket request header assembly")
    code = code.replace(before, "return cookieJar->getCookiesForSession(url, true);")
    path.write_bytes(code.encode("latin1"))
    return manager, handshake, prepare_navigation(root)

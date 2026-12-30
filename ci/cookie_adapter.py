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

    replace("namespace mbnet {", """#include "net/cookies/canonical_cookie.h"
#include "net/cookies/cookie_util.h"
#include "net/cookies/parsed_cookie.h"
namespace mbnet {""")
    begin = source.index("static bool domainMatch(")
    end = source.index("void WebCookieJarImpl::setCookiesFromDOM(", begin)
    adapter = Path(__file__).with_name("cookie-adapter.inc").read_text(encoding="ascii")
    replace(source[begin:end], adapter + "\n")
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
        if (mayUpdateFromScript(handle, *entry, url.ProtocolIs("https")) &&
            curl_easy_setopt(handle, CURLOPT_COOKIELIST, line.c_str()) == CURLE_OK)
            syncProfile(handle);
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
    replace(source[begin:end], """void syncResponseCookies(CURLSH* share);

static std::string getDefaultCookiesFullpath()
{
    return {};""")
    replace("    job->m_hasCallResponse = true;", """    if (totalSize >= 11 && curl_strnequal(ptr, "Set-Cookie:", 11)) {
        CURLSH* share = job->m_pageNetExtraData ? job->m_pageNetExtraData->getCurlShareHandle() : nullptr;
        if (!share) share = WebURLLoaderManager::sharedInstance()->getCurlShareHandle();
        syncResponseCookies(share);
    }
    job->m_hasCallResponse = true;""")
    path.write_bytes(source.encode("latin1"))
    return name

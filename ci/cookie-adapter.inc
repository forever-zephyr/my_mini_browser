// This fragment is inserted inside namespace mbnet. Both document.cookie and
// HTTP must use the same host-only flag, path and expiry in curl's shared jar.
static void (*profileSync)(void*) = nullptr;
extern "C" void mmbCookieProfile(void (*sync)(void*)) { profileSync = sync; }

static void syncProfile(CURL* handle)
{
    if (!profileSync) return;
    WTF::Locker<WTF::RecursiveMutex> lock(*sharedResourceMutex(CURL_LOCK_DATA_COOKIE));
    profileSync(handle);
}

// Response headers arrive while curl owns the network handle. Read the
// shared jar through a different, idle handle before notifying the page.
void syncResponseCookies(CURLSH* share)
{
    if (!profileSync || !share) return;
    CURL* reader = curl_easy_init();
    if (!reader) return;
    if (curl_easy_setopt(reader, CURLOPT_SHARE, share) == CURLE_OK)
        syncProfile(reader);
    curl_easy_cleanup(reader);
}

static std::string formatForCurl(const ::net::CanonicalCookie& entry, base::Time now)
{
    // Zero means "until the end of the session" in the Netscape format.
    // Use an unambiguously past, nonzero second for immediate deletion.
    int64_t expires = 0;
    if (entry.IsPersistent())
        expires = entry.ExpiryDate() <= now ? 1 : entry.ExpiryDate().ToTimeT();
    const std::string fields[] = {
        entry.Domain(), entry.IsDomainCookie() ? "TRUE" : "FALSE", entry.Path(),
        entry.SecureAttribute() ? "TRUE" : "FALSE", base::NumberToString(expires),
        entry.Name(), entry.Value()
    };
    std::string line;
    for (const auto& field : fields) {
        if (field.find_first_of("\t\r\n") != std::string::npos || field.find('\0') != std::string::npos)
            return {};
        if (!line.empty())
            line += '\t';
        line += field;
    }
    return line;
}

struct CurlCookieFields {
    std::string domain, path, name;
    bool httpOnly, secure;
    int64_t expires = 0;

    bool read(const char*& line)
    {
        if (!line)
            return false;
        std::string subdomains, flag, seconds;
        readCurlCookieToken(line, domain);
        httpOnly = base::StartsWith(domain, "#HttpOnly_");
        if (httpOnly)
            domain.erase(0, 10);
        readCurlCookieToken(line, subdomains);
        readCurlCookieToken(line, path);
        readCurlCookieToken(line, flag);
        secure = flag == "TRUE";
        readCurlCookieToken(line, seconds);
        readCurlCookieToken(line, name);
        return !domain.empty() && !path.empty() && base::StringToInt64(seconds, &expires);
    }
};

static bool mayUpdateFromScript(CURL* handle, const ::net::CanonicalCookie& entry, bool https)
{
    // CURLOPT_COOKIELIST imports records directly. Preserve existing HTTP-only
    // settings and settings that require HTTPS when updating via the DOM.
    curl_slist* list = nullptr;
    if (curl_easy_getinfo(handle, CURLINFO_COOKIELIST, &list) != CURLE_OK)
        return false;
    bool allowed = true;
    for (const curl_slist* item = list; item; item = item->next) {
        const char* line = item->data;
        CurlCookieFields existing;
        if (existing.read(line) && (existing.httpOnly || (existing.secure && !https)) &&
            existing.domain == entry.Domain() && existing.path == entry.Path() && existing.name == entry.Name()) {
            allowed = false;
            break;
        }
    }
    curl_slist_free_all(list);
    return allowed;
}

static void addMatchingCurlCookie(const char* line, const std::string& host,
    const std::string& path, std::string& result, bool includeHttpOnly, bool https)
{
    CurlCookieFields entry;
    if (!entry.read(line) || (entry.httpOnly && !includeHttpOnly) || (entry.secure && !https) ||
        (entry.expires && entry.expires <= time(nullptr)) ||
        !::net::cookie_util::IsDomainMatch(entry.domain, host) ||
        !::net::cookie_util::IsOnPath(entry.path, path))
        return;
    if (!result.empty())
        result += "; ";
    result += entry.name + "=" + line;
}

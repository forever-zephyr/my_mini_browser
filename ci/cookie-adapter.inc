// This fragment is inserted inside namespace mbnet. Both document.cookie and
// HTTP must use the same host-only flag, path and expiry in curl's shared jar.
// The profile jar never sends requests itself. curl has no SameSite column,
// so keep the policy alongside each complete serialized row, under the same
// recursive cookie lock. Unknown or legacy records are same-site only.
using CookiePolicy = char (*)(const char*, char);
using CookieSync = void (*)(void*, CookiePolicy);
static CookieSync profileSync = nullptr;
extern "C" void mmbCookieProfile(CookieSync sync) { profileSync = sync; }

static auto& cookiePolicies()
{
    static auto* records = new std::map<std::string, char>;
    return *records;
}

static char cookiePolicy(const char* line, char mode)
{
    auto& records = cookiePolicies();
    if (mode) {
        records[line] = mode;
        return mode;
    }
    auto found = records.find(line);
    return found == records.end() ? 'S' : found->second;
}

static void syncProfile(CURL* handle)
{
    WTF::Locker<WTF::RecursiveMutex> lock(*sharedResourceMutex(CURL_LOCK_DATA_COOKIE));
    if (profileSync) profileSync(handle, cookiePolicy);
    // Retire replaced values and expired session records even for a transient
    // jar. Amortize the extra enumeration over a batch of new records.
    static size_t nextSweep = 64;
    auto& records = cookiePolicies();
    if (records.size() < nextSweep) return;
    curl_slist* list = nullptr;
    if (curl_easy_getinfo(handle, CURLINFO_COOKIELIST, &list) != CURLE_OK) return;
    std::map<std::string, char> live;
    for (auto* item = list; item; item = item->next)
        live.emplace(item->data, cookiePolicy(item->data, 0));
    curl_slist_free_all(list);
    records.swap(live);
    nextSweep = records.size() + 64;
}

static void storeCookie(CURL* handle, const std::string& line, const ::net::CanonicalCookie& entry)
{
    using Mode = ::net::CookieSameSite;
    const char mode = entry.SameSite() == Mode::STRICT_MODE ? 'S' :
                      entry.SameSite() == Mode::NO_RESTRICTION ? 'N' : 'L';
    if (mode == 'N' && !entry.SecureAttribute()) return;
    if (curl_easy_setopt(handle, CURLOPT_COOKIELIST, line.c_str()) == CURLE_OK) {
        cookiePolicy(line.c_str(), mode);
        syncProfile(handle);
    }
}

static std::string formatForCurl(const ::net::CanonicalCookie& entry, base::Time now)
{
    // Zero means "until the end of the session" in the Netscape format.
    // Use an unambiguously past, nonzero second for immediate deletion.
    int64_t expires = 0;
    if (entry.IsPersistent())
        expires = entry.ExpiryDate() <= now ? 1 : entry.ExpiryDate().ToTimeT();
    const std::string fields[] = {
        (entry.IsHttpOnly() ? "#HttpOnly_" : "") + entry.Domain(),
        entry.IsDomainCookie() ? "TRUE" : "FALSE", entry.Path(),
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

static bool mayUpdateCookie(CURL* handle, const ::net::CanonicalCookie& entry, bool https, bool fromHTTP)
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
        if (existing.read(line) && ((existing.httpOnly && !fromHTTP) || (existing.secure && !https)) &&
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

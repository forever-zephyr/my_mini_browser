// One transfer owns an isolated curl cookie jar. Only the idle editor shares
// that jar with the active handle. Refill it just before each HTTP hop, never
// changing easy options on a handle while curl is performing the transfer.
struct CookieTransfer {
    int id;
    CURL* active;
    CURL* profile = curl_easy_init();
    CURL* editor = curl_easy_init();
    CURLSH* staging = curl_share_init();
    ::net::SiteForCookies site;
    std::optional<::url::Origin> initiator;
    ::network::mojom::CredentialsMode credentials;
    bool mainFrame;
    bool crossedSite = false;
    bool blocked = false;
    bool ready = false;
    GURL current;

    CookieTransfer(int job, CURL* handle, CURLSH* share, const ::network::ResourceRequest& request)
        : id(job), active(handle), site(request.site_for_cookies), initiator(request.request_initiator)
        , credentials(request.credentials_mode), mainFrame(request.is_outermost_main_frame)
    {
        ready = profile && editor && staging && share &&
            curl_easy_setopt(profile, CURLOPT_SHARE, share) == CURLE_OK &&
            curl_share_setopt(staging, CURLSHOPT_SHARE, CURL_LOCK_DATA_COOKIE) == CURLSHE_OK &&
            curl_easy_setopt(editor, CURLOPT_SHARE, staging) == CURLE_OK &&
            curl_easy_setopt(active, CURLOPT_SHARE, staging) == CURLE_OK &&
            curl_easy_setopt(active, CURLOPT_COOKIEFILE, "") == CURLE_OK;
    }
    ~CookieTransfer()
    {
        if (editor) curl_easy_cleanup(editor);
        if (profile) curl_easy_cleanup(profile);
        if (staging) curl_share_cleanup(staging);
    }

    bool allowed() const
    {
        using Mode = ::network::mojom::CredentialsMode;
        if (!current.is_valid() || !current.SchemeIsHTTPOrHTTPS()) return false;
        if (credentials != Mode::kInclude &&
            !(credentials == Mode::kSameOrigin && initiator && initiator->IsSameOriginWith(current)))
            return false;
        return mainFrame || site.IsFirstPartyWithSchemefulMode(current, true);
    }

    bool prepare()
    {
        char* url = nullptr;
        if (!ready || curl_easy_setopt(editor, CURLOPT_COOKIELIST, "ALL") != CURLE_OK ||
            curl_easy_getinfo(active, CURLINFO_EFFECTIVE_URL, &url) != CURLE_OK || !url)
            return false;
        current = GURL(url);
        // A cross-site redirect cannot restore credentials by bouncing back.
        blocked = blocked || !allowed();
        if (blocked) return true;
        // A redirect through an unrelated site remains cross-site when it
        // comes back. A 303 can change POST to GET, so ask curl on every hop.
        crossedSite = crossedSite || !site.IsFirstPartyWithSchemefulMode(current, true);
        bool safe = false;
        if (crossedSite) {
            char* method = nullptr;
            if (curl_easy_getinfo(active, CURLINFO_EFFECTIVE_METHOD, &method) != CURLE_OK || !method)
                return false;
            const std::string verb(method);
            safe = verb == "GET" || verb == "HEAD" || verb == "OPTIONS" || verb == "TRACE";
        }
        WTF::Locker<WTF::RecursiveMutex> lock(*sharedResourceMutex(CURL_LOCK_DATA_COOKIE));
        syncProfile(profile);
        curl_slist* list = nullptr;
        if (curl_easy_getinfo(profile, CURLINFO_COOKIELIST, &list) != CURLE_OK) return false;
        std::unique_ptr<curl_slist, decltype(&curl_slist_free_all)> release(list, curl_slist_free_all);
        for (auto* item = list; item; item = item->next) {
            const char* line = item->data;
            CurlCookieFields row;
            if (!row.read(line) || !::net::cookie_util::IsDomainMatch(row.domain, current.host()) ||
                !::net::cookie_util::IsOnPath(row.path, current.path()) ||
                (row.secure && !current.SchemeIs("https"))) continue;
            if (crossedSite) {
                const char mode = cookiePolicy(item->data, 0);
                if (!(mode == 'N' && row.secure) && !(mode == 'L' && mainFrame && safe)) continue;
            }
            if (curl_easy_setopt(editor, CURLOPT_COOKIELIST, item->data) != CURLE_OK) return false;
        }
        return true;
    }

    void receive(std::string value)
    {
        if (!ready || blocked || !current.is_valid()) return;
        base::TrimWhitespaceASCII(value, base::TRIM_ALL, &value);
        const ::net::ParsedCookie parsed(value);
        // Never promote a partitioned response to the unpartitioned profile.
        if (!parsed.IsValid() || parsed.IsPartitioned()) return;
        const auto now = base::Time::Now();
        auto entry = ::net::CanonicalCookie::Create(current, value, now, std::nullopt,
            std::nullopt, ::net::CookieSourceType::kHTTP, nullptr);
        if (!entry || entry->Name().empty() || entry->Domain().empty() ||
            (entry->SecureAttribute() && !current.SchemeIs("https"))) return;
        const std::string line = formatForCurl(*entry, now);
        if (line.empty()) return;
        WTF::Locker<WTF::RecursiveMutex> lock(*sharedResourceMutex(CURL_LOCK_DATA_COOKIE));
        syncProfile(profile);
        if (!current.SchemeIs("https") && !mayUpdateCookie(profile, *entry, false, true)) return;
        storeCookie(profile, line, *entry);
    }
};

static int prepareCookieHop(void* arg, char*, char*, int, int)
{
    return static_cast<CookieTransfer*>(arg)->prepare() ? CURL_PREREQFUNC_OK : CURL_PREREQFUNC_ABORT;
}

void attachCookieTransfer(CURL* handle, int id, CURLSH* share, const ::network::ResourceRequest& request)
{
    auto* state = new CookieTransfer(id, handle, share, request);
    CHECK(curl_easy_setopt(handle, CURLOPT_PRIVATE, state) == CURLE_OK);
    CHECK(curl_easy_setopt(handle, CURLOPT_PREREQDATA, state) == CURLE_OK);
    CHECK(curl_easy_setopt(handle, CURLOPT_PREREQFUNCTION, prepareCookieHop) == CURLE_OK);
}

static CookieTransfer* cookieTransfer(CURL* handle)
{
    char* info = nullptr;
    CHECK(curl_easy_getinfo(handle, CURLINFO_PRIVATE, &info) == CURLE_OK && info);
    return reinterpret_cast<CookieTransfer*>(info);
}

int cookieTransferJob(CURL* handle) { return cookieTransfer(handle)->id; }
void receiveCookie(CURL* handle, const char* data, size_t length)
{
    cookieTransfer(handle)->receive(std::string(data, length));
}
void closeCookieTransfer(CURL* handle)
{
    auto* state = cookieTransfer(handle);
    curl_easy_cleanup(handle);
    delete state;
}

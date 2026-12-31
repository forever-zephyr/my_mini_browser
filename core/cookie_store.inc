// Included in site_files.cpp. One page process owns one shared curl jar.
// The engine calls us under its recursive CURL_LOCK_DATA_COOKIE mutex.
#ifndef __ANDROID__
fs::path cookieDirectory;
#endif
struct CookieRow {
    std::string line;
    std::int64_t expires{};
    std::size_t expiryOffset{};
    char mode{};
    bool same(const CookieRow& other) const { return mode==other.mode && line==other.line; }
    void append(std::string& output,bool legacy=false) const {
        if (!legacy) output.append(1,mode).append("\t");
        output.append(line).append("\n");
    }
    std::string expired() const {
        return line.substr(0,expiryOffset)+"1"+line.substr(line.find('\t',expiryOffset));
    }
};
using CookieRows=std::map<std::string,CookieRow>;

// curl's seven fields include both the host-only flag and the exact path.
// HttpOnly and Secure are properties of a record, not part of its identity.
bool parseRow(std::string_view line,CookieRows& rows,std::int64_t now,bool disk,char mode) {
    if (line.empty() || line.size()>16384 || line.find_first_of("\r\n\0",0,3)!=line.npos) return false;
    std::string_view fields[7],rest=line;
    for (int i=0;i<6;++i) {
        auto end=rest.find('\t');
        if (end==rest.npos) return false;
        fields[i]=rest.substr(0,end);
        rest.remove_prefix(end+1);
    }
    fields[6]=rest;
    if (mode!='S' && mode!='L' && !(mode=='N' && fields[3]=="TRUE")) return false;
    auto host=fields[0];
    if (host.starts_with("#HttpOnly_")) host.remove_prefix(10);
    auto flag=[](auto s){return s=="TRUE" || s=="FALSE";};
    if (host.empty() || host.front()=='#' || host.find_first_of(" /\\")!=host.npos ||
            !flag(fields[1]) || !fields[2].starts_with('/') || !flag(fields[3]) ||
            fields[5].empty() || fields[6].find('\t')!=rest.npos) return false;
    std::int64_t expiry{};
    auto end=fields[4].data()+fields[4].size();
    auto parsed=std::from_chars(fields[4].data(),end,expiry);
    if (parsed.ec!=std::errc{} || parsed.ptr!=end || expiry<0 || (disk && !expiry)) return false;
    if (expiry && expiry<=now) return true;
    std::string key(host);
    for (auto i:{1,2,5}) key.append("\t").append(fields[i]);
    return rows.emplace(std::move(key),CookieRow{std::string(line),expiry,
                        std::size_t(fields[4].data()-line.data()),mode}).second;
}

bool snapshot(CURL* handle,CookieRows& rows,std::int64_t now,MmbCookiePolicy policy) {
    curl_slist* list=nullptr;
    if (curl_easy_getinfo(handle,CURLINFO_COOKIELIST,&list)!=CURLE_OK) return false;
    std::unique_ptr<curl_slist,decltype(&curl_slist_free_all)> owned(list,curl_slist_free_all);
    for (auto* item=list;item;item=item->next)
        if (!parseRow(item->data,rows,now,false,policy(item->data,0))) return false;
    return true;
}

bool parseCookieRows(std::string_view input,CookieRows& disk,std::int64_t now,bool legacy=false) {
    while (!input.empty()) {
        // Old records lost the SameSite attribute. Never infer permission
        // to send them on a cross-site navigation during migration.
        char mode='S';
        if (!legacy) {
            if (input.size()<2 || input[1]!='\t') return false;
            mode=input.front();
            input.remove_prefix(2);
        }
        auto end=input.find('\n');
        if (end==input.npos || !parseRow(input.substr(0,end),disk,now,true,mode)) return false;
        input.remove_prefix(end+1);
    }
    return true;
}

bool readCookieRows(Directory& dir,std::string& bytes,CookieRows& disk,std::int64_t now) {
    if (!dir.inspect(cookieName,false,&bytes)) return true;
    std::string_view input(bytes);
    const bool legacy=input.starts_with(oldCookieMagic);
    input.remove_prefix(legacy?oldCookieMagic.size():cookieMagic.size());
    return parseCookieRows(input,disk,now,legacy);
}

// Never interpret a scope as an origin or a suffix search. Host-only and
// domain records with the same host must be independently selectable.
std::string cookieScope(std::string_view key) {
    auto end=key.find('\t');
    auto host=key.substr(0,end);
    bool subdomains=key.substr(end+1).starts_with("TRUE\t");
    if (subdomains && host.starts_with('.')) host.remove_prefix(1);
    if (host.empty() || host.starts_with('.') || host.size()>255 ||
        host.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-._:[]")!=host.npos)
        throw std::runtime_error(busy);
    std::string result=subdomains?".":"";
    for (char c:host) result+=char(c>='A' && c<='Z'?c+('a'-'A'):c);
    return result;
}

Usage manageCookieScopes(const fs::path& directory,const std::string* remove) {
    Directory dir;
    std::string bytes;
    CookieRows disk;
    if (dir.open(directory,true,true) && !readCookieRows(dir,bytes,disk,std::time(nullptr)))
        throw std::runtime_error(busy);
    Usage counts;
    const bool legacy=bytes.starts_with(oldCookieMagic);
    std::string remaining(legacy?oldCookieMagic:cookieMagic);
    for (const auto& [key,row]:disk) {
        auto scope=cookieScope(key);
        ++counts[scope];
        if (remove && *remove!=scope) row.append(remaining,legacy);
    }
    if (!remove) return counts;
    if (!counts.contains(*remove))
        throw std::runtime_error("No matching persistent cookies. Choose a scope from the cookie list");
    if (counts.size()==1) {
        if (!dir.inspect(cookieName,true,&bytes)) throw std::runtime_error(failed);
    } else {
#ifdef _WIN32
        replace_page_file(directory/cookieName,remaining);
#else
        replace_file(directory/cookieName,remaining);
#endif
    }
    counts.erase(*remove);
    return counts;
}

bool mergeCookies(const fs::path& directory,const CookieRows& previous,const CookieRows& live,
                  std::int64_t now,CookieRows& disk,std::string& data) {
    Directory dir;
    if (!dir.open(directory,true,true)) return false;
    std::string bytes;
    if (!readCookieRows(dir,bytes,disk,now)) return false;
    // Only changes since this process last synchronized can affect disk.
    // A stale tab must not recreate a setting cleared in another process.
    for (const auto& [key,old]:previous) {
        if (old.expires && !live.contains(key)) {
            auto current=disk.find(key);
            if (current!=disk.end() && (old.expires>now || old.same(current->second)))
                disk.erase(current);
        }
    }
    for (const auto& [key,row]:live) {
        auto old=previous.find(key);
        if (old!=previous.end() && old->second.same(row)) continue;
        if (row.expires) disk[key]=row;
        else if (old!=previous.end() && old->second.expires) disk.erase(key);
    }
    data.assign(cookieMagic);
    for (const auto& [key,row]:disk) {
        if (data.size()+row.line.size()+3>max_profile_size) return false;
        row.append(data);
    }
    if (disk.empty()) {
        if (!bytes.empty()) dir.inspect(cookieName,true,&bytes);
    } else if (data!=bytes) replace_file(directory/cookieName,data);
    return true;
}

#ifdef __ANDROID__
#include "../android/cookie-channel.inc"
#endif

void syncCookies(void* handle,MmbCookiePolicy policy) noexcept try {
    static CookieRows previous;
    const auto now=std::time(nullptr);
    CookieRows live,disk;
    if (!snapshot(handle,live,now,policy)) return;
#ifdef __ANDROID__
    if (!exchangeCookies(previous,live,now,disk)) return;
#else
    std::string data;
    if (!mergeCookies(cookieDirectory,previous,live,now,disk,data)) return;
#endif

    // Apply external changes one key at a time. Clearing the entire curl jar
    // here would also discard this process's session-only settings.
    for (const auto& [key,row]:live)
        if (row.expires && !disk.contains(key))
            curl_easy_setopt(handle,CURLOPT_COOKIELIST,row.expired().c_str());
    for (const auto& [key,row]:disk) {
        auto current=live.find(key);
        if (current==live.end() || (current->second.expires && !current->second.same(row))) {
            if (curl_easy_setopt(handle,CURLOPT_COOKIELIST,row.line.c_str())==CURLE_OK)
                policy(row.line.c_str(),row.mode);
        }
    }
    CookieRows applied;
    if (snapshot(handle,applied,now,policy)) previous.swap(applied);
} catch (const std::exception&) {
    // A busy, inaccessible or unrecognized store leaves the in-memory jar
    // usable. No exception or cookie value may cross the engine boundary.
}

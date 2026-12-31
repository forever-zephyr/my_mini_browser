// Included by core/cookie_store.inc on Android only. One bidirectional stream
// per page. Both peers use the same APK, ABI and native byte order. Requests
// carry two length-prefixed sets of persistent rows (deletions, updates).
// No path, directory handle, session value or lock crosses the channel.
int cookieSocket=-1;
bool sendCookieBlock(int fd,std::string& data,ChannelDeadline deadline) {
    if (data.size()>max_profile_size) return false;
    auto size=static_cast<std::uint32_t>(data.size());
    return channelBytes(fd,&size,sizeof(size),true,deadline) &&
           channelBytes(fd,data.data(),size,true,deadline);
}

bool receiveCookieBlock(int fd,std::string& data,ChannelDeadline deadline) {
    std::uint32_t size;
    if (!channelBytes(fd,&size,sizeof(size),false,deadline) || size>max_profile_size) return false;
    data.resize(size);
    return channelBytes(fd,data.data(),size,false,deadline);
}

void serveCookieChannel(const fs::path& directory,int fd) noexcept try {
    for (;;) {
        // A perfectly healthy background page may be idle indefinitely.
        // Bound each active exchange, without holding the file lock over IPC.
        if (!channelReady(fd)) return;
        auto deadline=ChannelClock::now()+std::chrono::seconds(5);
        std::string removed,updated,result;
        if (!receiveCookieBlock(fd,removed,deadline) || !receiveCookieBlock(fd,updated,deadline)) return;
        CookieRows old,changes,disk;
        auto now=std::time(nullptr);
        // Retain old expiry times for the stale-deletion check. Session rows
        // are invalid even when the sender requests a deletion.
        if (!parseCookieRows(removed,old,0) || !parseCookieRows(updated,changes,now)) return;
        for (const auto& [key,row]:changes) if (old.contains(key)) return;
        try {
            if (!mergeCookies(directory,old,changes,now,disk,result)) result.clear();
        } catch (const std::exception&) { result.clear(); }
        // An empty reply means temporarily unavailable. Even an empty jar
        // has a format header on success. Later requests may retry a disk error.
        if (!sendCookieBlock(fd,result,deadline)) return;
    }
} catch (const std::exception&) {
    // The Java worker owns and closes this endpoint.
}

bool exchangeCookies(const CookieRows& previous,const CookieRows& live,std::int64_t now,CookieRows& disk) {
    // The engine holds its cookie mutex throughout this callback.
    if (cookieSocket<0) return false;
    std::string removed,updated,result;
    for (const auto& [key,row]:previous) {
        auto next=live.find(key);
        if (row.expires && (next==live.end() || !next->second.expires)) row.append(removed);
    }
    for (const auto& [key,row]:live) {
        auto old=previous.find(key);
        if (row.expires && (old==previous.end() || !row.same(old->second))) {
            if (updated.size()+row.line.size()+3>max_profile_size) return false;
            row.append(updated);
        }
    }
    if (removed.size()>max_profile_size) return false;
    auto deadline=ChannelClock::now()+std::chrono::seconds(5);
    if (sendCookieBlock(cookieSocket,removed,deadline) &&
        sendCookieBlock(cookieSocket,updated,deadline) &&
        receiveCookieBlock(cookieSocket,result,deadline)) {
        if (result.empty()) return false;
        if (result.starts_with(cookieMagic) &&
            parseCookieRows(std::string_view(result).substr(cookieMagic.size()),disk,now)) return true;
    }
    // Never reuse a stream with a partial frame, or fall back to file access.
    shutdown(cookieSocket,SHUT_RDWR);
    cookieSocket=-1;
    return false;
}

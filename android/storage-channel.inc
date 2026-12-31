// Included inside core/site_files.cpp. Each service has one Blink sequence
// and its own local stream. A request names a single existing-format record,
// never a directory. A reply of -1 leaves the page's pending edits intact.
using Storage=MmbStorageRecords;
int storageSocket=-1;
constexpr auto storageTimeout=std::chrono::seconds(15);
struct StorageRequest {
    std::uint32_t operation, nameSize, changeSize;
    bool valid() const {
        return operation>=Storage::readArea && operation<=Storage::clearArea &&
               nameSize && nameSize<=255 && changeSize<=Storage::maxDelta &&
               (operation>=Storage::mergeArea || !changeSize);
    }
};
struct StorageReply {
    std::int32_t state; // unavailable, absent or present
    std::uint32_t size;
};

// Legacy files predate the length-prefixed format. Convert only validated
// UTF-8 here. The current format stores the JS code units without conversion.
bool legacyText(std::string_view bytes,Storage::Text& out) {
    if (!valid_utf8(bytes)) return false;
    for (size_t offset=0;offset<bytes.size();) {
        std::uint32_t cp=static_cast<unsigned char>(bytes[offset++]);
        if (cp>=128) {
            unsigned count=cp<0xe0?1:cp<0xf0?2:3;
            cp&=0x3f>>count;
            while (count--) cp=(cp<<6)|(bytes[offset++]&63);
        }
        if (cp>=0x10000) {
            cp-=0x10000;
            out.push_back(char16_t(0xd800+(cp>>10)));
            cp=0xdc00+(cp&1023);
        }
        out.push_back(char16_t(cp));
        if (out.size()>Storage::quota/2) return false;
    }
    return true;
}

int readStorageFile(Directory& dir,const std::string& name,std::string* bytes) {
    File file{openat(dir.dir.fd,name.c_str(),O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_NONBLOCK)};
    if (file.fd<0) return errno==ENOENT?0:-1;
    struct stat info{};
    if (fstat(file.fd,&info) || !S_ISREG(info.st_mode) || info.st_nlink!=1 ||
        info.st_size<=0 || info.st_size>off_t(Storage::maxFile)) return -1;
    if (!bytes) return 1;
    bytes->resize(info.st_size);
    size_t offset=0;
    while (offset<bytes->size()) {
        auto n=read(file.fd,bytes->data()+offset,bytes->size()-offset);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return -1;
        offset+=n;
    }
    return bytes->starts_with(Storage::magic) || bytes->ends_with(legacy)?1:-1;
}

int handleStorage(const fs::path& directory,std::uint32_t operation,const std::string& name,
                  std::string_view changes,std::string& result) {
    if (file_origin(name).empty()) return -1;
    Directory dir;
    if (!dir.open(directory,operation>=Storage::mergeArea)) return -1;
    if (operation==Storage::existsArea) return readStorageFile(dir,name,nullptr);
    if (operation==Storage::readArea) return readStorageFile(dir,name,&result);
    Storage::Items items;
    std::string bytes;
    int state=readStorageFile(dir,name,&bytes);
    if (state<0 || (state && !Storage::parse(bytes,items,legacyText))) return -1;
    if (operation==Storage::clearArea) items.clear();
    if (!Storage::apply(changes,items)) return -1;
    if (items.empty()) {
        if (state && !dir.inspect(name,true)) return -1;
        return 0;
    }
    if (!Storage::pack(items,bytes)) return -1;
    replace_storage_file(directory/name,bytes);
    return 1;
}

void serveStorageChannel(const fs::path& directory,int fd) noexcept try {
    while (channelReady(fd)) {
        auto deadline=ChannelClock::now()+storageTimeout;
        StorageRequest request;
        if (!channelBytes(fd,&request,sizeof(request),false,deadline) || !request.valid()) return;
        std::string name(request.nameSize,'\0'),changes,result;
        if (!channelBytes(fd,name.data(),name.size(),false,deadline)) return;
        // Grow with received data instead of reserving the entire declared
        // length for a page that stops in the middle of the request.
        while (changes.size()<request.changeSize) {
            auto offset=changes.size();
            auto count=std::min<size_t>(65536,request.changeSize-offset);
            changes.resize(offset+count);
            if (!channelBytes(fd,changes.data()+offset,count,false,deadline)) return;
        }
        int state=-1;
        try { state=handleStorage(directory,request.operation,name,changes,result); }
        catch (const std::exception&) { state=-1; }
        if (state!=1) result.clear();
        // Directory and its locks have been released before sending a reply.
        StorageReply reply{state,static_cast<std::uint32_t>(result.size())};
        if (!sendBytes(fd,&reply,sizeof(reply),deadline) ||
            !sendBytes(fd,result.data(),result.size(),deadline)) return;
    }
} catch (const std::exception&) {
    // The Java worker closes its endpoint. No exception crosses JNI.
}

int exchangeStorage(std::uint32_t operation,const char* name,size_t nameSize,const char* changes,
                    size_t changeSize,void* context,Storage::Allocate allocate) noexcept {
    if (storageSocket<0 || nameSize>255 || changeSize>Storage::maxDelta) return -1;
    StorageRequest request{operation,static_cast<std::uint32_t>(nameSize),static_cast<std::uint32_t>(changeSize)};
    if (!request.valid()) return -1;
    auto deadline=ChannelClock::now()+storageTimeout;
    StorageReply reply;
    int fd=storageSocket;
    if (sendBytes(fd,&request,sizeof(request),deadline) && sendBytes(fd,name,nameSize,deadline) &&
        sendBytes(fd,changes,changeSize,deadline) && channelBytes(fd,&reply,sizeof(reply),false,deadline) &&
        reply.state>=-1 && reply.state<=1 && reply.size<=Storage::maxFile) {
        if (operation!=Storage::readArea || reply.state!=1) {
            if (!reply.size) return reply.state;
        } else if (reply.size && allocate) {
            try {
                char* bytes=allocate(context,reply.size);
                if (bytes && channelBytes(fd,bytes,reply.size,false,deadline)) return 1;
            } catch (const std::exception&) {}
        }
    }
    shutdown(fd,SHUT_RDWR);
    storageSocket=-1;
    return -1;
}

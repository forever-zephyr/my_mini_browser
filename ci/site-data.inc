// Compiled inside content/browser/DomStorageProviderImpl.cpp on the runner.
// A storage area belongs to one Blink sequence. Never retain the renderer's
// StorageAreaMap: clear() replaces it, and the owning frame can disappear.
using SiteObserver = ::blink::mojom::blink::StorageAreaObserver;
// A null source registers or releases an embedded partition. Other calls
// publish the writer URL only after committing the corresponding file.
using SiteSignal = void (*)(const char*, const char*, bool);
static SiteSignal siteSignal = nullptr;
extern "C" void mmbWatchStorage(SiteSignal fn) { siteSignal = fn; }

// Blink owns the areas. A page process can have more than one, so a
// successful write in another frame must not dismiss the pending warning.
static std::atomic<int> pendingStatus{0};
static std::atomic<bool> droppedEdits{false};
extern "C" int mmbStorageStatus() {
    if (int status = pendingStatus.load()) return status;
    return droppedEdits.load() ? 2 : 0;
}

class StorageAreaImpl {
    using Text = std::u16string;
    using Bytes = WTF::Vector<uint8_t>;
    using Items = std::map<Text, Text>;
    static constexpr size_t quota = ::blink::mojom::blink::StorageArea::kPerStorageAreaQuota;
    // All three targets are little endian. Keep JS UTF-16 code units verbatim.
    static constexpr std::string_view magic = "\xffMMBLS1\n";
    static constexpr size_t maxFile = 5 * quota + 32;
    bool local, persistent, partitioned;
    base::FilePath path;
    bool cleared = false;
    bool nonempty = false;
    bool beforeClear = false;
    std::map<Text, std::optional<Text>> pending;
    // Only GUI areas mirror values. The topic identifies both the frame
    // origin and its top-level site, without sending a path to the host.
    std::string origin, writer, topic;
    Items known;
    mojo::RemoteSet<SiteObserver>& observers;
    static auto& live() {
        static auto* areas = new std::set<StorageAreaImpl*>;
        return *areas;
    }
    // Only the Blink sequence touches these pointers. Hosts see a status code.
    static auto& failed() {
        static auto* areas = new std::set<StorageAreaImpl*>;
        return *areas;
    }
    void forgetFailure(bool dropped) {
        if (!failed().erase(this)) return;
        if (dropped) droppedEdits.store(true);
        if (failed().empty()) pendingStatus.store(0);
    }
    base::WeakPtrFactory<StorageAreaImpl> weak{this};

    static Text decode(const Bytes& bytes) {
        // Blink prefixes a local key/value with StorageFormat::UTF16 or Latin1.
        if (bytes.empty()) return {};
        if (bytes[0] == 1) return Text(bytes.data()+1, bytes.data()+bytes.size());
        Text result((bytes.size()-1)/2, u'\0');
        if (!result.empty()) memcpy(result.data(), bytes.data()+1, result.size()*2);
        return result;
    }
    static Bytes encode(const Text& text) {
        Bytes result;
        result.resize(1+text.size()*2);
        result[0] = 0;
        if (!text.empty()) memcpy(result.data()+1, text.data(), text.size()*2);
        return result;
    }
    static bool take(std::string_view& data, Text& text, bool legacy) {
        if (legacy) {
            constexpr std::string_view sep = "--mb-sep--\n";
            size_t n = data.find(sep);
            if (n == data.npos) return false;
            if (data.substr(0,n) != "--mb-ept--" &&
                !base::UTF8ToUTF16(data.data(), n, &text)) return false;
            data.remove_prefix(n+sep.size());
        } else {
            uint32_t size;
            if (data.size() < sizeof(size)) return false;
            memcpy(&size, data.data(), sizeof(size));
            data.remove_prefix(sizeof(size));
            if (size > data.size()/2 || size > quota/2) return false;
            text.resize(size);
            if (size) memcpy(text.data(), data.data(), size*2);
            data.remove_prefix(size*2);
        }
        return true;
    }
    static void append(std::string& data, const Text& text) {
        uint32_t size = static_cast<uint32_t>(text.size());
        data.append(reinterpret_cast<const char*>(&size), sizeof(size));
        data.append(reinterpret_cast<const char*>(text.data()), size*2);
    }
    bool read(Items& items) const {
        if (!base::PathExists(path)) return true;
        std::string bytes;
        if (!base::ReadFileToStringWithMaxSize(path, &bytes, maxFile)) return false;
        std::string_view data(bytes);
        bool legacy = !data.starts_with(magic);
        if (!legacy) data.remove_prefix(magic.size());
        size_t used = 0;
        while (!data.empty()) {
            Text key, value;
            if (!take(data, key, legacy) || !take(data, value, legacy)) return false;
            used += 2*(key.size()+value.size());
            if (used > quota || !items.emplace(std::move(key), std::move(value)).second) return false;
        }
        return true;
    }
    bool write(const Items& items) const {
        if (items.empty()) return base::DeleteFile(path);
        std::string bytes(magic);
        size_t used = 0;
        for (const auto& [key,value] : items) {
            used += 2*(key.size()+value.size());
            if (used > quota) return false;
            append(bytes, key);
            append(bytes, value);
        }
        base::FilePath temp;
        if (!base::CreateTemporaryFileInDir(path.DirName(), &temp)) return false;
        if (base::WriteFile(temp, std::string_view(bytes)) && base::ReplaceFile(temp, path, nullptr))
            return true;
        base::DeleteFile(temp);
        return false;
    }
    bool commit() {
        if (path.empty()) return false;
        auto dir = path.DirName();
        if (!base::DirectoryExists(dir) && !base::CreateDirectoryAndGetError(dir, nullptr)) return false;
        // Lock a stable sibling, not the file replaced by the next commit.
        // Merge only modified keys so an older tab cannot undo another tab's work.
        base::File guard(dir.AppendASCII(".mmb-data.lock"),
                         base::File::FLAG_OPEN_ALWAYS | base::File::FLAG_WRITE);
        if (!guard.IsValid()) return false;
        for (int i=0; guard.Lock(base::File::LockMode::kExclusive)!=base::File::FILE_OK; ++i) {
            if (i == 100) return false;
            base::PlatformThread::Sleep(base::Milliseconds(2));
        }
        Items items;
        if (!cleared && !read(items)) return false;
        for (const auto& [key,value] : pending) {
            if (value) items[key] = *value;
            else items.erase(key);
        }
        if (!write(items)) return false;
        nonempty = !items.empty();
        return true;
    }
public:
    StorageAreaImpl(bool isLocal, const ::blink::BlinkStorageKey& storageKey,
                    const base::FilePath& dir, mojo::RemoteSet<SiteObserver>& listeners)
        : local(isLocal),
          persistent(isLocal && !storageKey.GetNonce() && !storageKey.GetSecurityOrigin()->IsOpaque()
                     && !storageKey.GetTopLevelSite().IsOpaque()),
          partitioned(storageKey.IsThirdPartyContext()), observers(listeners) {
        if (persistent && dir.IsAbsolute()) {
            auto name = StorageAreaImplMgr::buildFileNameStringByStorageKey(true, storageKey);
            if (name.empty()) return;
            path = dir.Append(blink::StringToFilePath(name));
            if (siteSignal) {
                if (partitioned) {
                    auto id = storageDigest(name.Utf8());
                    if (id.empty()) return;
                    topic = "@" + id;
                }
                origin = storageKey.GetSecurityOrigin()->ToString().Utf8();
                origin += "/";
            }
        }
    }
    ~StorageAreaImpl() {
        flush();
        if (!origin.empty() && live().erase(this) && partitioned)
            siteSignal(topic.c_str(), nullptr, true);
        forgetFailure(true);
    }
    bool isLocal() const { return local; }
    bool wasNonempty() const { return beforeClear; }
    void load(WTF::Vector<::blink::mojom::blink::KeyValuePtr>* out) {
        if (path.empty()) return;
        Items items;
        if (!read(items)) {
            LOG(ERROR) << "Cannot read site data";
            return;
        }
        nonempty = !items.empty();
        for (const auto& [key,value] : items)
            out->push_back(::blink::mojom::blink::KeyValue::New(encode(key), encode(value)));
        if (!origin.empty()) {
            known = std::move(items);
            if (live().insert(this).second && partitioned)
                siteSignal(topic.c_str(), nullptr, false);
        }
    }
    void source(const WTF::String& packed) {
        if (origin.empty()) return;
        // CachedStorageArea::PackSource combines the URL and a local area id.
        std::string value = packed.Utf8();
        auto end = value.find('\n');
        if (end != value.npos && value.starts_with(origin)) writer = value.substr(0,end);
    }
    void put(const Bytes& key, const Bytes& value) {
        if (persistent) pending[decode(key)] = decode(value);
    }
    void remove(const Bytes& key) {
        if (persistent) pending[decode(key)] = std::nullopt;
    }
    void clear() {
        if (!persistent) return;
        beforeClear = nonempty || !pending.empty();
        nonempty = false;
        cleared = true;
        pending.clear();
    }
    void flush() {
        if (!cleared && pending.empty()) return;
        if (!commit()) {
            if (failed().insert(this).second && failed().size() == 1) pendingStatus.store(1);
            return;
        }
        forgetFailure(false);
        if (!origin.empty()) {
            if (cleared) known.clear();
            for (const auto& [key,value] : pending) {
                if (value) known[key] = *value;
                else known.erase(key);
            }
            if (!writer.empty()) siteSignal(topic.c_str(), writer.c_str(), cleared);
            writer.clear();
        }
        pending.clear();
        cleared = false;
    }
    void reconcile(const std::string& url, bool clearEvent) {
        // An explicit host deletion contains no other site's address. Only
        // invalidate a loaded area if its own file has actually disappeared.
        if (url.empty() && clearEvent) {
            if (!nonempty || cleared || !pending.empty() || base::PathExists(path)) return;
            nonempty = false;
            known.clear();
            auto from = WTF::String::FromUTF8((origin+"\nsite-manager").c_str());
            for (const auto& observer : observers)
                if (observer.TryGet()) observer->AllDeleted(true, from);
            return;
        }
        if (!url.starts_with(origin)) return;
        if (!pending.empty() || cleared) flush();
        if (!pending.empty() || cleared) return;
        Items current;
        if (!read(current) || known == current) return;
        auto old = std::move(known);
        known = std::move(current);
        nonempty = !known.empty();
        WTF::String from = WTF::String::FromUTF8((url+"\nother-page").c_str());
        for (const auto& observer : observers) {
            if (!observer.TryGet()) continue;
            if (clearEvent && !old.empty()) observer->AllDeleted(true, from);
            if (!clearEvent) {
                for (const auto& [key,value] : old)
                    if (!known.contains(key))
                        observer->KeyDeleted(encode(key), encode(value), from);
            }
            for (const auto& [key,value] : known) {
                auto it = clearEvent ? old.end() : old.find(key);
                if (it != old.end() && it->second == value) continue;
                std::optional<Bytes> previous;
                if (it != old.end()) previous = encode(it->second);
                observer->KeyChanged(encode(key), encode(value), previous, from);
            }
        }
    }
    static void retry() {
        std::vector<base::WeakPtr<StorageAreaImpl>> targets;
        for (auto* area : failed()) targets.push_back(area->weak.GetWeakPtr());
        for (auto& area : targets)
            if (area && failed().contains(area.get())) area->flush();
        if (!failed().empty()) pendingStatus.store(3);
    }
    static void refresh(const std::string& channel, const std::string& url, bool clearEvent) {
        // Bindings, their observers and all storage calls stay on Blink.
        std::vector<base::WeakPtr<StorageAreaImpl>> targets;
        for (auto* area : live())
            if ((channel.empty() && url.empty() && clearEvent) ||
                (channel == area->topic && url.starts_with(area->origin)))
                targets.push_back(area->weak.GetWeakPtr());
        for (auto& area : targets)
            if (area) area->reconcile(url, clearEvent);
    }
};

extern "C" void mmbRetryStorage() {
    ThreadCall::callBlinkThreadAsync(MB_FROM_HERE, [] { StorageAreaImpl::retry(); });
}

extern "C" void mmbRefreshStorage(const char* channel, const char* url, bool cleared) {
    ThreadCall::callBlinkThreadAsync(MB_FROM_HERE, [topic=std::string(channel), source=std::string(url), cleared] {
        StorageAreaImpl::refresh(topic, source, cleared);
    });
}

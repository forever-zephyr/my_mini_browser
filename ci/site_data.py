"""Attach the website data backend to the pinned runner copy."""
from pathlib import Path


def prepare_keys(root):
    """Select the Web Storage partition before Blink looks in either cache."""
    name = "third_party/blink/renderer/modules/storage/storage_namespace.cc"
    path = root / name
    code = path.read_bytes().decode("latin1").replace("\r\n", "\n")
    marker = "namespace blink {"
    access = "local_dom_window->GetStorageKey()"
    if code.count(marker) != 1 or code.count(access) != 2:
        raise ValueError("Review Web Storage area and prerender key selection")
    code = code.replace(access, "WebStorageKey(local_dom_window)")
    lookup = "    if (result)\n        return result;"
    if code.count(lookup) != 1:
        raise ValueError("Review cached area return before attaching window lifetime")
    code = code.replace(lookup, """    if (!IsSessionStorage() && storage_key.IsThirdPartyContext() &&
        !storage_key.GetNonce() && !storage_key.GetSecurityOrigin()->IsOpaque() &&
        !storage_key.GetTopLevelSite().IsOpaque() && !local_dom_window->IsContextDestroyed())
        EmbeddedStorageWatch::Attach(local_dom_window, storage_key, !!result);
""" + lookup)
    code = code.replace(marker, """#include "third_party/blink/renderer/core/execution_context/security_context.h"
#include "third_party/blink/renderer/core/execution_context/execution_context_lifecycle_observer.h"
#include "third_party/blink/renderer/core/frame/local_frame.h"
#include "third_party/blink/public/mojom/storage_key/ancestor_chain_bit.mojom-blink.h"

namespace content {
void observeStoragePartition(const blink::BlinkStorageKey&, bool release, bool cached);
}

namespace blink {

// CachedStorageArea may survive many navigations. Only a live document
// needs a host subscription. Each window contributes one reference, even
// when several frames share the same area or a cached area is reused.
class EmbeddedStorageWatch final : public GarbageCollected<EmbeddedStorageWatch>,
                                   public ExecutionContextLifecycleObserver,
                                   public Supplement<LocalDOMWindow> {
public:
    static const char kSupplementName[];
    EmbeddedStorageWatch(LocalDOMWindow* window, const BlinkStorageKey& key)
        : ExecutionContextLifecycleObserver(window), Supplement<LocalDOMWindow>(*window), key_(key) {}
    static void Attach(LocalDOMWindow* window, const BlinkStorageKey& key, bool cached)
    {
        if (Supplement<LocalDOMWindow>::From<EmbeddedStorageWatch>(window)) return;
        auto* watch = MakeGarbageCollected<EmbeddedStorageWatch>(window, key);
        Supplement<LocalDOMWindow>::ProvideTo(*window, watch);
        ::content::observeStoragePartition(key, false, cached);
    }
    void ContextDestroyed() override { ::content::observeStoragePartition(key_, true, false); }
    void Trace(Visitor* visitor) const override
    {
        ExecutionContextLifecycleObserver::Trace(visitor);
        Supplement<LocalDOMWindow>::Trace(visitor);
    }
private:
    BlinkStorageKey key_;
};
const char EmbeddedStorageWatch::kSupplementName[] = "MiniBrowserEmbeddedStorageWatch";

// The embedding fork supplies first-party navigation keys even for iframes.
// Preserve nonces, already partitioned keys and the explicit Storage Access
// API handling below. Do not change cookie, network or worker keys here.
static BlinkStorageKey WebStorageKey(LocalDOMWindow* window)
{
    const auto& key = window->GetStorageKey();
    auto* frame = window->GetFrame();
    if (!frame || !frame->Parent() || !key.IsFirstPartyContext())
        return key;
    const auto& origin = key.GetSecurityOrigin();
    const BlinkSchemefulSite own(origin);
    const BlinkSchemefulSite top(frame->Top()->GetSecurityContext()->GetSecurityOrigin());
    bool cross = top != own;
    // A -> B -> A also belongs to a separate partition.
    for (Frame* parent = frame->Parent(); !cross && parent; parent = parent->Parent())
        cross = BlinkSchemefulSite(parent->GetSecurityContext()->GetSecurityOrigin()) != own;
    if (!cross)
        return key;
    return BlinkStorageKey::Create(origin, top, mojom::blink::AncestorChainBit::kCrossSite)
        .CopyWithForceEnabledThirdPartyStoragePartitioning();
}
""")
    path.write_bytes(code.encode("latin1"))
    return name


def prepare(root):
    name = "content/browser/DomStorageProviderImpl.cpp"
    path = root / name
    code = path.read_bytes().decode("latin1").replace("\r\n", "\n")
    backend = Path(__file__).with_name("site-data.inc").read_text(encoding="ascii")
    records = (Path(__file__).resolve().parents[1] / "core/storage_records.hpp").read_text(encoding="ascii")

    def replace(old, new):
        nonlocal code
        if code.count(old) != 1:
            raise ValueError(f"Review storage provider at {old}")
        code = code.replace(old, new)

    def section(start, end, new):
        i = code.index(start)
        j = code.index(end, i)
        replace(code[i:j], new)

    replace("namespace content {", records.removeprefix("#pragma once\n") + """#include <atomic>
#include <map>
#include <optional>
#include <set>
#include <vector>
#include <openssl/sha.h>
#include "base/threading/platform_thread.h"
#include "base/time/time.h"
namespace content {""")
    # Preserve the previous first-party names, including legacy profiles.
    # Cross-site files use a disjoint tag and the complete site digest.
    replace("class StorageAreaImplMgr {", """static std::string storageDigest(std::string_view value)
{
    unsigned char digest[SHA256_DIGEST_LENGTH];
    if (!SHA256(reinterpret_cast<const unsigned char*>(value.data()), value.size(), digest))
        return {};
    constexpr char hex[] = "0123456789abcdef";
    std::string result;
    result.reserve(2 * sizeof(digest));
    for (unsigned char byte : digest) {
        result += hex[byte >> 4];
        result += hex[byte & 15];
    }
    return result;
}

class StorageAreaImplMgr {""")
    replace("        WTF::String key = storageKey.ToDebugString();", """        if (storageKey.IsThirdPartyContext()) {
            const auto tag = storageDigest(storageKey.GetTopLevelSite().Serialize().Utf8());
            if (tag.empty()) return {};
            return WTF::String::Format("local_%s_p%s.localsto", name.Utf8().c_str(), tag.c_str());
        }
        WTF::String key = storageKey.ToDebugString();""")
    section("class StorageAreaImpl;", "static std::string storageDigest(", "")
    section("    static StorageAreaImplMgr* get();", "private:", "")
    section("    WTF::HashMap<String, StorageAreaImpl*> m_areas;",
            "static base::FilePath getLocalStorageDirByLocalFrameToken", "};\n\n"+backend+"\n")
    section("        m_localStorageDir = getLocalStorageDirByLocalFrameToken", "    ~StorageAreaStub()",
            """        m_impl = std::make_unique<StorageAreaImpl>(
            isLocal, storageKey, getLocalStorageDirByLocalFrameToken(localFrameToken), m_observers);
    }

""")
    section("    void SetStorageAreaMap(void* areaMap)", "    enum DelayDispatchObserversType",
            "    void SetStorageAreaMap(void*) override {}\n\n")
    replace("bool wasNonempty = (m_impl->getLength() == 0);",
            "bool wasNonempty = m_impl->wasNonempty();")
    if code.count("m_impl->toSave();") != 3:
        raise ValueError("Review local storage mutations")
    for operation in ("put(key, value)", "remove(key)", "clear()"):
        code = code.replace("m_impl->toSave();", "m_impl->source(source);\n        m_impl->"+operation+";", 1)
    section("        //m_impl->loadFromFile(", "        return true;",
            "        m_impl->load(outData);\n")
    section("    void Checkpoint() override", "    mojo::RemoteSet<::blink::mojom::blink::StorageAreaObserver> m_observers;",
            """    void Checkpoint() override { m_impl->flush(); }

private:
    std::unique_ptr<StorageAreaImpl> m_impl;
""")
    path.write_bytes(code.encode("latin1"))
    return name

"""Attach the website data backend to the pinned runner copy."""
from pathlib import Path


def prepare(root):
    name = "content/browser/DomStorageProviderImpl.cpp"
    path = root / name
    code = path.read_bytes().decode("latin1").replace("\r\n", "\n")
    backend = Path(__file__).with_name("site-data.inc").read_text(encoding="ascii")

    def replace(old, new):
        nonlocal code
        if code.count(old) != 1:
            raise ValueError(f"Review storage provider at {old}")
        code = code.replace(old, new)

    def section(start, end, new):
        i = code.index(start)
        j = code.index(end, i)
        replace(code[i:j], new)

    replace("namespace content {", """#include <atomic>
#include <map>
#include <optional>
#include <set>
#include <vector>
#include "base/threading/platform_thread.h"
#include "base/time/time.h"
namespace content {""")
    # Retain the exact origin and partition naming of the embedded version.
    section("class StorageAreaImpl;", "class StorageAreaImplMgr {", "")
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

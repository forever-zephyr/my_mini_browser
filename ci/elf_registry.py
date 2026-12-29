"""Use native C++ locks in MiniBlink's view registry on both ELF platforms."""
from pathlib import Path

root = Path("upstream/content/common")
header = root / "LiveIdDetect.h"
source = root / "LiveIdDetect.cpp"
h = header.read_bytes().decode("latin1").replace("\r\n", "\n")
c = source.read_bytes().decode("latin1").replace("\r\n", "\n")
h = h.replace("#include <windows.h>", "#include <cstdint>\n#include <mutex>")
h = h.replace("CRITICAL_SECTION m_lock;", "std::recursive_mutex m_lock;")
h = h.replace("        ::DeleteCriticalSection(&m_lock);", "")
c = c.replace("    ::InitializeCriticalSection(&m_lock);", "")
c = c.replace("::EnterCriticalSection(&m_lock);", "m_lock.lock();")
c = c.replace("::LeaveCriticalSection(&m_lock);", "m_lock.unlock();")
c = c.replace("DebugBreak();", "std::abort();")
for name in ("m_inst", "m_mbwebviewIds"):
    h = h.replace(f"    static LiveIdDetect* {name};\n", "")
    c = c.replace(f"LiveIdDetect* LiveIdDetect::{name} = nullptr;\n", "")
    original = f"    if (!{name})\n        {name} = new LiveIdDetect();\n    return {name};"
    # Match the process lifetime of the original registries. Function-local
    # static initialization is synchronized even during concurrent startup.
    c = c.replace(original, "    static auto* const ids = new LiveIdDetect();\n    return ids;")
if "CriticalSection" in c + h or "CRITICAL_SECTION" in h or c.count("static auto* const ids") != 2:
    raise RuntimeError("Review MiniBlink registry synchronization")
header.write_bytes(h.encode("latin1"))
source.write_bytes(b"#include <cstdlib>\n" + c.encode("latin1"))

"""Keep the pinned Windows context menu's hidden owner in the background."""


def prepare_menu(root):
    host = "content/browser/LocalFrameHostImpl.cpp"
    header = root / "content/ui/ContextMeun.h"
    source = header.read_bytes().replace(b"\r\n", b"\n")
    # LocalFrameHostImpl constructs this hidden popup three seconds after
    # startup. Keep preloading and the explicit TrackPopupMenuEx path intact.
    activate = (b"        ::SetPropW(m_hWnd, kContextMenuClassName, (HANDLE)this);\n"
                b"        ::SetForegroundWindow(m_hWnd);\n")
    if ((root / host).read_bytes().count(b'#include "content/ui/ContextMeun.h"') != 1
            or source.count(activate) != 1 or source.count(b"::TrackPopupMenuEx(") != 1):
        raise ValueError("Review the Windows context menu owner and activation")
    header.write_bytes(source.replace(activate, activate.splitlines(keepends=True)[0]))
    return host

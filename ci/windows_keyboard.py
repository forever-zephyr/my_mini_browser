"""Carry the Win32 message queue's modifier state into Blink key events."""


def prepare_keyboard(root):
    view = root / "content/browser/MbWebview.cpp"
    src = view.read_bytes().replace(b"\r\n", b"\n")
    # mbFireKey*EventImpl posts the event to a different thread. Its
    # GetKeyState cannot describe the queue receiving this window message.
    # Preserve MB_REPEAT and MB_EXTENDED in the low word, and distinguish
    # an explicitly unmodified key from programmatic events without a snapshot.
    marker = b"const WCHAR* kClassWndName = mbu16(\"mbWebWindowClass\");"
    if src.count(marker) != 1:
        raise ValueError("Review the Win32 key handler namespace")
    src = src.replace(marker, b"""
static constexpr unsigned mmbKeySnapshot = 1u << 31;
static constexpr int mmbKeyMask = blink::WebInputEvent::kControlKey |
    blink::WebInputEvent::kShiftKey | blink::WebInputEvent::kAltKey;
static_assert(mmbKeyMask < 0x8000 && (MB_REPEAT | MB_EXTENDED) < 0x10000);

static unsigned mmbCaptureKeyState(unsigned flags)
{
    int state = 0;
    if (::GetKeyState(VK_CONTROL) & 0x8000) state |= blink::WebInputEvent::kControlKey;
    if (::GetKeyState(VK_SHIFT) & 0x8000) state |= blink::WebInputEvent::kShiftKey;
    if (::GetKeyState(VK_MENU) & 0x8000) state |= blink::WebInputEvent::kAltKey;
    return flags | mmbKeySnapshot | (static_cast<unsigned>(state) << 16);
}

static void mmbApplyKeyState(blink::WebKeyboardEvent& event, unsigned flags)
{
    if (flags & mmbKeySnapshot)
        event.SetModifiers((event.GetModifiers() & ~mmbKeyMask) | ((flags >> 16) & mmbKeyMask));
}

""" + marker)
    for name, code in ((b"Down", b"virtualKeyCode"), (b"Up", b"virtualKeyCode"), (b"Press", b"charCode")):
        send = b"mbFireKey"+name+b"EventImpl(getWebviewHandle(), "+code+b", flags,"
        if src.count(send) != 1:
            raise ValueError("Review Win32 key message dispatch")
        src = src.replace(send, send.replace(b", flags,", b", mmbCaptureKeyState(flags),"))
        start = src.index(b"bool MbWebView::onKey"+name+b"(")
        end = src.index(b"\n}", start)
        body = src[start:end]
        dispatch = b"    if (m_platformEventHandler.get())\n        m_platformEventHandler->fireInputEventToCompositingThread(keyEvent);"
        if body.count(dispatch) != 1 or body.count(b"buildKeyboardEvent(") != 1:
            raise ValueError("Review Blink key event construction")
        # Never reinterpret the private high word as native key data.
        body = body.replace(b"LPARAM lParam = flags;", b"LPARAM lParam = flags & 0xffffu;")
        body = body.replace(dispatch, b"    mmbApplyKeyState(keyEvent, flags);\n"+dispatch)
        src = src[:start]+body+src[end:]
    view.write_bytes(src)

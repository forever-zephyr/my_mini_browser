"""Carry the Win32 message queue's modifier state into Blink key events."""
from key_modifiers import apply_modifiers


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
static unsigned mmbCaptureKeyState(unsigned flags)
{
    int state = 0;
    if (::GetKeyState(VK_CONTROL) & 0x8000) state |= blink::WebInputEvent::kControlKey;
    if (::GetKeyState(VK_SHIFT) & 0x8000) state |= blink::WebInputEvent::kShiftKey;
    if (::GetKeyState(VK_MENU) & 0x8000) state |= blink::WebInputEvent::kAltKey;
    return flags | (1u << 31) | (static_cast<unsigned>(state) << 16);
}

""" + marker)
    for name, code in ((b"Down", b"virtualKeyCode"), (b"Up", b"virtualKeyCode"), (b"Press", b"charCode")):
        send = b"mbFireKey"+name+b"EventImpl(getWebviewHandle(), "+code+b", flags,"
        if src.count(send) != 1:
            raise ValueError("Review Win32 key message dispatch")
        src = src.replace(send, send.replace(b", flags,", b", mmbCaptureKeyState(flags),"))
    view.write_bytes(apply_modifiers(src))

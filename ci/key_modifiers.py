"""Apply a host's key-state snapshot after passing through the mb* queue."""


def apply_modifiers(src):
    # The host puts a presence bit and the Blink modifiers in the private
    # high word. Ordinary mb* callers without a snapshot are unchanged.
    marker = b"bool MbWebView::onKeyUp("
    if src.count(marker) != 1:
        raise ValueError("Review the Blink keyboard handler")
    src = src.replace(marker, b"""
static void mmbApplyKeyState(blink::WebKeyboardEvent& event, unsigned flags)
{
    using Input = blink::WebInputEvent;
    static_assert(Input::kShiftKey == 1 && Input::kControlKey == 2);
    static_assert((MB_REPEAT | MB_EXTENDED) < 0x10000);
    constexpr int mask = Input::kShiftKey | Input::kControlKey | Input::kAltKey;
    if (flags & (1u << 31))
        event.SetModifiers((event.GetModifiers() & ~mask) | ((flags >> 16) & mask));
}

""" + marker)
    for name in (b"Down", b"Up", b"Press"):
        start = src.index(b"bool MbWebView::onKey"+name+b"(")
        end = src.index(b"\n}", start)
        body = src[start:end]
        dispatch = b"    if (m_platformEventHandler.get())\n        m_platformEventHandler->fireInputEventToCompositingThread(keyEvent);"
        if body.count(dispatch) != 1 or body.count(b"buildKeyboardEvent(") != 1:
            raise ValueError("Review Blink key event construction")
        # Never reinterpret the private high word as native key data.
        param = b"LPARAM lParam = flags;"
        if body.count(param) != int(name != b"Up"):
            raise ValueError("Review the keyboard flag translation")
        body = body.replace(param, b"LPARAM lParam = flags & 0xffffu;")
        body = body.replace(dispatch, b"    mmbApplyKeyState(keyEvent, flags);\n"+dispatch)
        src = src[:start]+body+src[end:]
    return src

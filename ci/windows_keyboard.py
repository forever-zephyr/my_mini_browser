"""Carry Win32 physical keys, named keys and modifier state into Blink."""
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
    src = b'#include "ui/events/keycodes/dom/keycode_converter.h"\n' + src.replace(marker, b"""
static unsigned mmbCaptureKeyState(unsigned flags, LPARAM message, unsigned vk)
{
    int state = 0;
    if (::GetKeyState(VK_CONTROL) & 0x8000) state |= blink::WebInputEvent::kControlKey;
    if (::GetKeyState(VK_SHIFT) & 0x8000) state |= blink::WebInputEvent::kShiftKey;
    if (::GetKeyState(VK_MENU) & 0x8000) state |= blink::WebInputEvent::kAltKey;
    // SendInput with only a virtual key can leave the scan code zero.
    // Resolve it on the window thread using its current keyboard layout.
    // The message's extended bit distinguishes the two Enter keys.
    unsigned scan = HIWORD(message) & 0xffu;
    if (!scan && vk && vk != VK_PACKET && vk != VK_PROCESSKEY)
        scan = ::MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) & 0xffu;
    // The private high word carries modifiers (16..18), scan code
    // (20..27) and the snapshot marker. MB_EXTENDED stays in the low word.
    return flags | (1u << 31) | (static_cast<unsigned>(state) << 16)
        | (scan << 20);
}

""" + marker)
    for name, code in ((b"Down", b"virtualKeyCode"), (b"Up", b"virtualKeyCode"), (b"Press", b"charCode")):
        send = b"mbFireKey"+name+b"EventImpl(getWebviewHandle(), "+code+b", flags,"
        if src.count(send) != 1:
            raise ValueError("Review Win32 key message dispatch")
        vk = b"0" if name == b"Press" else code
        src = src.replace(send, send.replace(b", flags,", b", mmbCaptureKeyState(flags, lParam, " + vk + b"),"))
    src = apply_modifiers(src)
    marker = b"static void mmbApplyKeyState("
    call = b"    mmbApplyKeyState(keyEvent, flags);"
    if src.count(marker) != 1 or src.count(call) != 3:
        raise ValueError("Review Win32 key identity dispatch")
    src = src.replace(marker, b"""
static void mmbApplyWinKey(blink::WebKeyboardEvent& event, unsigned flags)
{
    // Preserve WM_CHAR / IME text and programmatic events. A virtual key
    // is not a Unicode scalar or USB usage. Keep the physical code separate
    // from the logical key (e.g. numeric keypad Enter versus main Enter).
    if (!(flags & (1u << 31)) || !event.windows_key_code) return;
    const int scan = (flags >> 20) & 0xff;
    if (scan) {
        const auto code = ::ui::KeycodeConverter::NativeKeycodeToDomCode(
            scan | ((flags & MB_EXTENDED) ? 0xe000 : 0));
        if (code != ::ui::DomCode::NONE) {
            event.dom_code = static_cast<int>(code);
            // mb* passes compact flags, not a native LPARAM. Blink's
            // original keypad check reads the extended bit from HIWORD.
            using Input = blink::WebInputEvent;
            using Location = ::ui::DomKeyLocation;
            int mods = event.GetModifiers() & ~(Input::kIsKeyPad | Input::kIsLeft | Input::kIsRight);
            switch (::ui::KeycodeConverter::DomCodeToLocation(code)) {
            case Location::LEFT: mods |= Input::kIsLeft; break;
            case Location::RIGHT: mods |= Input::kIsRight; break;
            case Location::NUMPAD: mods |= Input::kIsKeyPad; break;
            case Location::STANDARD: break;
            }
            event.SetModifiers(mods);
        }
    }
    using Key = ::ui::DomKey;
    const int vk = event.windows_key_code;
    if (vk >= VK_F1 && vk <= VK_F24) {
        static_assert(Key::F24 - Key::F1 == VK_F24 - VK_F1);
        event.dom_key = Key::F1 + (vk - VK_F1);
        return;
    }
    switch (vk) {
    case VK_BACK: event.dom_key = Key::BACKSPACE; break;
    case VK_TAB: event.dom_key = Key::TAB; break;
    case VK_RETURN: event.dom_key = Key::ENTER; break;
    case VK_ESCAPE: event.dom_key = Key::ESCAPE; break;
    case VK_INSERT: event.dom_key = Key::INSERT; break;
    case VK_DELETE: event.dom_key = Key::DEL; break;
    case VK_HOME: event.dom_key = Key::HOME; break;
    case VK_END: event.dom_key = Key::END; break;
    case VK_PRIOR: event.dom_key = Key::PAGE_UP; break;
    case VK_NEXT: event.dom_key = Key::PAGE_DOWN; break;
    case VK_LEFT: event.dom_key = Key::ARROW_LEFT; break;
    case VK_RIGHT: event.dom_key = Key::ARROW_RIGHT; break;
    case VK_UP: event.dom_key = Key::ARROW_UP; break;
    case VK_DOWN: event.dom_key = Key::ARROW_DOWN; break;
    case VK_SHIFT: event.dom_key = Key::SHIFT; break;
    case VK_CONTROL: event.dom_key = Key::CONTROL; break;
    case VK_MENU: event.dom_key = Key::ALT; break;
    case VK_CAPITAL: event.dom_key = Key::CAPS_LOCK; break;
    }
}

""" + marker)
    view.write_bytes(src.replace(call, call + b"\n    mmbApplyWinKey(keyEvent, flags);"))

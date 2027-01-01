"""Targeted implementation changes since 53d2b8a. No public headers or ABI changes."""
from pathlib import Path


def revise(root, target, units, *, android):
    changed = set()

    def patch(name, transform):
        path = root / name
        old = path.read_bytes().decode("latin1").replace("\r\n", "\n")
        new = transform(old)
        if old == new:
            raise RuntimeError(f"Review implementation patch for {name}")
        path.write_bytes(new.encode("latin1"))
        changed.add(name)

    patch("mbvip/core/mbapi.cpp", lambda code: code.replace("display::Screen* getScreenOrCreate();", ""))
    # Keep the real definitions in ui/color/color_provider_key.cc. The fork
    # also ships two deliberately crashing definitions in the caption reader.
    patch("ui/native_theme/caption_style.cc", lambda code:
          code[:code.index("ColorProviderKey::ColorProviderKey(void)")] +
          code[code.index("CaptionStyle::CaptionStyle()"):])
    # The embedding host installs a directory-backed SkFontMgr before Blink
    # starts. Let the same manager find glyphs for CSS fallback families.
    def skia(code):
        # The directory backend has no fontconfig aliases. Without Sans, an
        # ordinary paragraph or a pending @font-face can have no font at all.
        # Preserve failures for arbitrary family names and CSS local() probes.
        code = '#include <strings.h>\n' + code.replace(
            '"Arial", "Verdana", "Times New Roman", "Droid Sans", "DejaVu Serif", nullptr',
            '"Roboto", "Noto Sans", "DejaVu Sans", "Liberation Sans", "Arial", "Droid Sans", "DejaVu Serif"')
        first = code.index("{", code.index("SkFontMgr_Custom::onMatchFamily(const char"))
        last = code.index("\n}", first)
        code = code[:first] + """{
    if (!familyName || !*familyName) return fDefaultFamily;
    auto find = [this](const char* requested) -> sk_sp<SkFontStyleSet> {
        for (int i = 0; i < fFamilies.size(); ++i)
            if (!strcasecmp(fFamilies[i]->getFamilyName().c_str(), requested))
                return fFamilies[i];
        return nullptr;
    };
    if (auto exact = find(familyName)) return exact;
    if (!strcasecmp(familyName, "sans") || !strcasecmp(familyName, "sans-serif") ||
        !strcasecmp(familyName, "system-ui")) return fDefaultFamily;
    if (!strcasecmp(familyName, "serif") || !strcasecmp(familyName, "monospace")) {
        const bool mono = !strcasecmp(familyName, "monospace");
        for (const char* family : {mono ? "Roboto Mono" : "Noto Serif",
                                   mono ? "Droid Sans Mono" : "Droid Serif",
                                   mono ? "DejaVu Sans Mono" : "DejaVu Serif",
                                   mono ? "Liberation Mono" : "Liberation Serif"})
            if (auto face = find(family)) return face;
        return fDefaultFamily;
    }
    return nullptr;""" + code[last:]
        start = code.index("    const char familyName[]", code.index("SkFontMgr_Custom::onMatchFamilyStyleCharacter("))
        end = code.index("\n}", start)
        return code[:start] + """    const char familyName[], const SkFontStyle& style, const char*[], int, SkUnichar ch) const
{
    if (familyName && *familyName) {
        auto face = onMatchFamilyStyle(familyName, style);
        if (face && face->unicharToGlyph(ch)) return face;
    }
    for (int i = 0; i < fFamilies.size(); ++i) {
        auto face = fFamilies[i]->matchStyle(style);
        if (face && face->unicharToGlyph(ch)) return face;
    }
    return nullptr;""" + code[end:]
    patch("third_party/skia/src/ports/SkFontMgr_custom.cpp", skia)
    if target == "linux":
        def fonts(code):
            start = code.index("bool FontCache::GetFontForCharacter(")
            function = code.index("const SimpleFontData* FontCache::PlatformFallbackFontForCharacter(", start)
            fallback = code.index("    if (IsEmojiPresentationEmoji(fallback_priority))", function)
            end = code.index("\n}", fallback)
            return code[:start] + code[function:fallback] + "    return GetLastResortFallbackFont(font_description);" + code[end:]
        patch("third_party/blink/renderer/platform/fonts/linux/font_cache_linux.cc", fonts)
    from elf_system import services
    services(root, target, units, changed, patch, gui=android)
    if not android:
        import linux_page_ip
        linux_page_ip.apply(patch)
        # The Linux CLI sets TMPDIR to its page storage directory. Chromium
        # unlinks each sharing file immediately after opening both handles.
        patch("base/files/file_util_posix.cc", lambda s: s.replace(
            "bool GetShmemTempDir(bool executable, FilePath* path)\n{",
            "bool GetShmemTempDir(bool executable, FilePath* path)\n{\n"
            "    if (!executable && getenv(\"MMB_STORAGE_DIR\")) return GetTempDir(path);"))
    if android:
        from key_modifiers import apply_modifiers
        import android_page_trust
        android_page_trust.apply(patch)
        import android_shared_memory
        android_shared_memory.apply(patch)
        import android_teardown
        android_teardown.apply(patch)
        # The Android view can change size as the address keyboard opens
        # and closes. Blink updates the device scale from screen info, so
        # store the profile zoom in the separate browser layout multiplier.
        # Keep the original device factor at view creation.
        def layout_zoom(code):
            start = code.index("void MbWebView::setZoomFactor(float factor)")
            end = code.index("\n}", code.index("void MbWebView::propagatedZoomFactor()", start))
            body = code[start:end]
            device = "webWiew->SetZoomFactorForDeviceScaleFactor("
            if body.count(device) != 2:
                raise RuntimeError("Review Android layout zoom and navigation")
            return code[:start] + body.replace(device, "webWiew->SetZoomFactorOverride(") + code[end:]
        heap = Path(__file__).with_name("android-heap.inc").read_text(encoding="ascii")
        def android_view(code):
            code = apply_modifiers(layout_zoom(code).encode("latin1"), ordered_edits=True).decode("latin1")
            return code + "\n" + heap
        patch("content/browser/MbWebview.cpp", android_view)
        # The first inline script can read the previous document's pinch
        # scale until layout resolves the pending page scale constraints.
        # Follow Width()/Height() on a pending reset only. Do not force a
        # scale of one or clear history state for same-document navigation.
        def viewport_scale(code):
            marker = "double VisualViewport::ScaleForVisualViewport() const\n{\n    return Scale();"
            if code.count(marker) != 1:
                raise RuntimeError("Review visual viewport scale exposed to scripts")
            return code.replace(marker, """double VisualViewport::ScaleForVisualViewport() const
{
    if (IsActiveViewport() && GetPage().GetPageScaleConstraintsSet().NeedsReset()) {
        if (Document* document = LocalMainFrame().GetDocument())
            document->UpdateStyleAndLayout(DocumentUpdateReason::kJavaScript);
    }
    return Scale();""")
        patch("third_party/blink/renderer/core/frame/visual_viewport.cc", viewport_scale)
        editing = Path(__file__).with_name("android-editing.inc").read_text(encoding="ascii")
        # Route touch displacements through the existing per-view UI entry.
        # The high word of the 64-bit argument distinguishes this from a
        # desktop wheel packet, which has only 32 bits. No header/ABI changes.
        patch("mbvip/core/mb.cpp", lambda s: s + "\n" + editing + """
extern "C" void mmbScroll(mbWebView id, int x, int y, int deltas, bool first)
{
    static_assert(sizeof(WPARAM) == 8);
    auto* view = (content::MbWebView*)common::LiveIdDetect::getMbWebviewIds()->getPtr(id);
    if (!view) return;
    WPARAM packet = (WPARAM(first ? 1 : 2) << 32) | static_cast<uint32_t>(deltas);
    view->fireWheelEventOnUiThread(packet, MAKELPARAM(x, y));
}
extern "C" void mmbPinch(mbWebView id, int x, int y, int ratio, bool first)
{
    auto* view = (content::MbWebView*)common::LiveIdDetect::getMbWebviewIds()->getPtr(id);
    if (!view) return;
    WPARAM packet = (WPARAM(first ? 3 : 4) << 32) | static_cast<uint32_t>(ratio);
    view->fireWheelEventOnUiThread(packet, MAKELPARAM(x, y));
}
""")
        scroll = Path(__file__).with_name("android-scroll.inc").read_text(encoding="ascii")
        def gestures(code):
            anchor = "LRESULT PlatformEventHandler::fireWheelEvent(HWND hWnd, WPARAM wParam, LPARAM lParam)\n{\n"
            if code.count(anchor) != 1:
                raise RuntimeError("Review the Android gesture entry")
            # The Activity classifies completed taps using Android device
            # times. A second independent clock in the renderer can turn a
            # pair into two singles or combine queued, unrelated presses.
            timer = """        const static int64_t minInterval = GetDoubleClickTime() * 360;
        int64_t ticks = time.ToInternalValue() - m_lastTimeMouseDown;

        if (ticks < minInterval && isNearPos(m_lastPosMouseDown, pos))
            webMouseEvent.click_count = 2;"""
            if code.count(timer) != 1:
                raise RuntimeError("Review Android mouse click counting")
            code = code.replace(timer, "        webMouseEvent.click_count = message == WM_LBUTTONDBLCLK ? 2 : 1;")
            return code.replace(anchor, anchor + scroll + "\n")
        patch("content/renderer/PlatformEventHandler.cpp", gestures)
        # Blink combines adjacent scroll and pinch updates into a scroll
        # followed by a pinch. At scale 1 a pan towards the origin would
        # then be clamped before the pinch makes room for it. Preserve the
        # order of touch transforms. CanCoalesce still batches simple pans
        # and pinch updates with an unchanged anchor.
        def touch_order(code):
            marker = ("bool WebGestureEvent::IsCompatibleScrollorPinch(const WebGestureEvent& new_event, "
                      "const WebGestureEvent& event_in_queue)\n{\n")
            if code.count(marker) != 1:
                raise RuntimeError("Review touchscreen gesture coalescing")
            return code.replace(marker, marker +
                "    if (new_event.primary_pointer_type == WebPointerProperties::PointerType::kTouch) return false;\n")
        patch("third_party/blink/common/input/web_gesture_event.cc", touch_order)
        # Android apps have no /dev/shm. Keep Chromium's private, unlinked
        # files and read-only descriptor checks in the app's cache directory.
        patch("base/files/file_util_posix.cc", lambda s: s.replace(
            "bool GetShmemTempDir(bool executable, FilePath* path)\n{",
            "bool GetShmemTempDir(bool executable, FilePath* path)\n{\n"
            "#if defined(__BIONIC__)\n    return !executable && GetTempDir(path);\n#endif"))
        patch("base/process/set_process_title.cc", lambda s: s.replace(
            "        // This prevents program_invocation_short_name", "#if defined(__GLIBC__)\n        // This prevents program_invocation_short_name").replace(
            "program_invocation_short_name = &(*base_name_storage)[0];", "program_invocation_short_name = &(*base_name_storage)[0];\n#endif"))
        patch("third_party/skia/src/ports/SkDebug_stdio.cpp", lambda s: s.replace(
            "!defined(SK_BUILD_FOR_WIN) && !defined(SK_BUILD_FOR_ANDROID)", "!defined(SK_BUILD_FOR_WIN)"))
        patch("base/debug/stack_trace_posix.cc", lambda s: s.replace(
            "    StreamBacktraceOutputHandler handler(os);\n    ProcessBacktrace(addresses(), prefix_string, &handler);\n}\n#endif",
            r"""    StreamBacktraceOutputHandler handler(os);
    ProcessBacktrace(addresses(), prefix_string, &handler);
}
#else
void StackTrace::OutputToStreamWithPrefixImpl(std::ostream* os, cstring_view prefix_string) const
{
    for (const auto* address : addresses())
        *os << prefix_string.c_str() << address << '\n';
}
#endif"""))
        patch("base/synchronization/lock_impl_posix.cc", lambda s: s.replace(
            "#if BUILDFLAG(IS_NACL) || BUILDFLAG(IS_ANDROID) || BUILDFLAG(IS_FUCHSIA)",
            "#if defined(__BIONIC__) || BUILDFLAG(IS_NACL) || BUILDFLAG(IS_ANDROID) || BUILDFLAG(IS_FUCHSIA)"))
        patch("ipc_lite/ipc_message_utils.cc", lambda s: s.replace(
            "WriteParam(m, p[i]);", "WriteParam(m, static_cast<bool>(p[i]));").replace(
            "LogParam((p[i]), l);", "LogParam(static_cast<bool>(p[i]), l);"))
    # Always use the URL validator from url/mojom/url_gurl_mojom_traits.cc.
    # The duplicated implementation in the fork deliberately crashes.
    def mojo(s):
        start = s.index("base::StringPiece mojo::StructTraits<url::mojom::UrlDataView, GURL>::url(")
        s = s[:start] + s[s.index("\n}", start) + 2:]
        s = s[:s.index("bool viz::mojom::DisplayPrivate::DisableSwapUntilResize(")] + s[s.index("mojo::native::NativeStruct::~NativeStruct"):]
        return s
    patch("mojo/public/cpp/mojo_empty.cc", mojo)
    changed.add("../ci/elf-page.cpp")
    return changed

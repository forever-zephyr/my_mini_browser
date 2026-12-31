"""Select native POSIX services and a CPU-only offscreen window."""
import re
from view_defaults import prepare_browser_sources
from site_data import prepare_keys
from cookie_adapter import prepare_context


def cut(code, start, end, replacement=""):
    i = code.index(start)
    return code[:i] + replacement + code[code.index(end, i):]


def services(root, target, units, changed, patch, *, gui):
    # Android uses the Linux bitmap host inventory, but has a GUI lifecycle.
    changed.update(prepare_browser_sources(root, gui=gui))
    changed.add(prepare_keys(root))
    changed.update(prepare_context(root))
    if gui:
        from file_picker import prepare as prepare_picker
        changed.add(prepare_picker(root))
        from auxiliary_links import prepare as prepare_links
        changed.add(prepare_links(root))
    base = "base/allocator/partition_allocator/src/partition_alloc/partition_alloc_base/"
    for src in ("rand_util_posix.cc", "files/file_util_posix.cc", "posix/safe_strerror.cc", "log_message.cc",
                "logging.cc", "strings/cstring_builder.cc", "strings/safe_sprintf_allocator.cc",
                "strings/string_util_allocator.cc", "strings/stringprintf_allocator.cc"):
        units.setdefault(base + src, "platform")
    for src in ("base/time/time_now_posix.cc", "base/time/time_exploded_icu.cc", "base/posix/safe_strerror.cc",
                "base/debug/elf_reader.cc", "base/process/internal_linux.cc", "base/posix/can_lower_nice_to.cc",
                "base/files/scoped_file_" + target + ".cc"):
        units.setdefault(src, "platform")
    patch("base/process/internal_linux.cc", lambda s: s.replace(
        "GetProcStatsFieldAsOptionalInt64(proc_stats, field_num)",
        "GetProcStatsFieldAsOptionalInt64(base::span<const std::string>(proc_stats.data(), proc_stats.size()), field_num)"))
    if target == "linux":
        for src in ("base/nix/xdg_util.cc", "base/nix/mime_util_xdg.cc", "base/third_party/xdg_user_dirs/xdg_user_dir_lookup.cc"):
            units.setdefault(src, "platform")
    if target == "linux":
        # dlsym(RTLD_NEXT, "close") cannot resolve in a static executable.
        patch("base/files/scoped_file_linux.cc", lambda s: s[:s.index("#if !defined(COMPONENT_BUILD)\nusing LibcCloseFuncPtr")])
    def alloc(code):
        code = cut(code, "partition_alloc::internal::logging::SystemErrorCode ", "\n}")
        return cut(code.replace("\n}\n\n// partition_alloc::internal::base::ScopedClearLastError::ScopedClearLastError",
                                "\n// partition_alloc::internal::base::ScopedClearLastError::ScopedClearLastError", 1),
                   "void partition_alloc::internal::logging::RawLog(", "void allocator_shim::ConfigurePartitions")
    patch("base/allocator/partition_alloc_support.cc", alloc)
    patch("base/strings/utf_string_conversions.cc", lambda s: "#define WCHAR_T_IS_32_BIT 1\nstatic_assert(sizeof(wchar_t)==4);\n" + s)
    patch("base/strings/string_util.cc", lambda s: "#define WCHAR_T_IS_32_BIT 1\nstatic_assert(sizeof(wchar_t)==4);\n" + s)
    patch("base/time/time_exploded_icu.cc", lambda s: s.replace("#if BUILDFLAG(IS_FUCHSIA)", "#if BUILDFLAG(IS_POSIX)"))
    units[base + "debug/stack_trace_linux.cc"] = "platform"
    patch("mbvip/core/mb.cpp", lambda s: s.replace(
          "::PostMessageW(webview->getHostWnd(), WM_CLOSE, 0, 0);", "").replace(
          "::ClientToScreen(hWnd, &screenPoint);", "// Bitmap coordinates are already relative to the viewport."))
    patch("components/viz/host/renderer_settings_creation.cc", lambda s:
          cut(s, "#if BUILDFLAG(IS_OZONE)\n    if (command_line->HasSwitch(switches::kEnableHardwareOverlays))",
              "#endif", "#if BUILDFLAG(IS_OZONE)\n    renderer_settings.overlay_strategies.clear();\n"))
    if target == "linux":
        patch("third_party/blink/renderer/platform/fonts/skia/font_cache_skia.cc", lambda s:
              cut(s, "        if (Platform::Current()->GetSandboxSupport()) {",
                  "        return SkTypeface_Factory::FromFilenameAndTtcIndex("))
    patch("gin/v8_platform.cc", lambda s: re.sub(r"if \(!data\)\s+return nodePlatform\w+\(isolate\);", "CHECK(data);", s))
    from websocket_transport import posix_worker
    patch("mbnet/websocket/SocketStreamHandleCurl.cpp", lambda s: posix_worker(s).replace(
          "MB_InterlockedDecrement((long volatile*)(&m_readDataTaskCount))", "__atomic_sub_fetch(&m_readDataTaskCount, 1, __ATOMIC_SEQ_CST)").replace(
          "MB_InterlockedIncrement((long volatile*)(&m_readDataTaskCount))", "__atomic_add_fetch(&m_readDataTaskCount, 1, __ATOMIC_SEQ_CST)").replace(
          "MB_InterlockedExchange(reinterpret_cast<long volatile*>(&m_stopThread), 1)", "__atomic_store_n(&m_stopThread, 1, __ATOMIC_SEQ_CST)").replace(
          "0 == m_readDataTaskCount", "0 == __atomic_load_n(&m_readDataTaskCount, __ATOMIC_SEQ_CST)").replace(
          "0 != m_stopThread", "0 != __atomic_load_n(&m_stopThread, __ATOMIC_SEQ_CST)").replace(
          "0 == m_stopThread", "0 == __atomic_load_n(&m_stopThread, __ATOMIC_SEQ_CST)"))
    from openssl_compat import prepare_openssl
    prepare_openssl(root)
    changed.add("components/webcrypto/algorithms/rsa.cc")
    changed.update(src for src in units if src.endswith(("/algorithms/aes_cbc.cc", "/algorithms/aes_ctr.cc")))
    changed.update(src for src in units if src.endswith(("/crypto_digestor.cc", "/algorithms/ecdsa.cc",
        "/algorithms/rsa_sign.cc", "/algorithms/sha.cc", "/algorithms/ed25519.cc",
        "/v8_script_value_deserializer.cc", "/v8_script_value_serializer.cc", "/v8_initializer.cc",
        "/v8_script_value_deserializer_for_modules.cc", "/v8_script_value_serializer_for_modules.cc")))
    patch("components/viz/service/main/viz_compositor_thread_runner_impl.cc", lambda s:
          cut(s, "#if BUILDFLAG(IS_OZONE)\n    auto* platform", "    if (!thread)"))
    def font_manager(s):
        s = '#include "third_party/skia/include/ports/SkFontMgr_directory.h"\n#include <cstdlib>\n' + s
        i = s.index("#if BUILDFLAG(IS_ANDROID)", s.index("static sk_sp<SkFontMgr> fontmgr_factory()"))
        return s[:i] + """    const char* dir = std::getenv("MMB_FONT_DIR");
#if defined(__ANDROID__)
    if (!dir || !*dir) dir = "/system/fonts";
#else
    if (!dir || !*dir) dir = "/usr/share/fonts";
#endif
    return SkFontMgr_New_Custom_Directory(dir);
""" + s[s.index("\n}", i):]
    patch("skia/ext/font_utils.cc", font_manager)
    patch("content/renderer/RenderThreadImpl.cpp", lambda s: '#include "skia/ext/font_utils.h"\n' + cut(s,
          '#if BUILDFLAG(IS_ANDROID)\n    constexpr char directory[]', '    CHECK(fonts && fonts->countFamilies());',
          '    auto fonts = skia::DefaultFontMgr();\n'))
    patch("third_party/blink/renderer/platform/fonts/web_font_typeface_factory.cc", lambda s:
          cut(s, "    if (RuntimeEnabledFeatures::FontationsFontBackendEnabled())", "#endif"))
    if target == "linux":
        patch("third_party/blink/renderer/platform/fonts/linux/font_unique_name_lookup_linux.cc", lambda s:
              '#include "skia/ext/font_utils.h"\n#include "third_party/skia/include/core/SkFontMgr.h"\n' +
              cut(s, "    gfx::FallbackFontData uniquely_matched_font;", "\n}",
                  "    return skia::DefaultFontMgr()->matchFamilyStyle(font_unique_name.Utf8().c_str(), SkFontStyle());"))
    # Only include these two data types and their real constructors from the
    # generated widget file. The fork implements other remotes in-process.
    prefix = "gen-" + target + "/third_party/blink/public/mojom/"
    widget = prefix + "page/widget.mojom-blink.cc"
    units[widget] = "generated"
    def data_only(s):
        s = s[:s.index("const char FrameWidget::Name_")] + "} // namespace blink::mojom::blink\n"
        return re.sub(r"(void \w+::WriteIntoTrace\(\s*perfetto::TracedValue \w+\) const\s*\{).*?(\n\})",
                      r"\1\n#if BUILDFLAG(MOJO_TRACE_ENABLED)\n#error Tracing is disabled\n#endif\2", s, flags=re.S)
    patch(widget, data_only)
    if target == "linux":
        name = prefix + "memory_usage_monitor_linux.mojom-blink.cc"
        units[name] = "generated"
        def interface_name(s):
            symbol = re.search(r'const char MemoryUsageMonitorLinux::Name_\[\]\s*=\s*"[^"]+";', s)
            return ('#include "third_party/blink/public/mojom/memory_usage_monitor_linux.mojom-blink.h"\n'
                    'namespace blink::mojom::blink {\n' + symbol.group() + '\n}\n')
        patch(name, interface_name)
    patch("content/viz/OffscreenDisplayClient.cpp", lambda s:
          re.sub(r"m_isLayeredWnd = m_hwnd && \(WS_EX_LAYERED .*?;", "m_isLayeredWnd = false;", s))
    def view(s):
        # The Activity handles capture and window gestures. Keep Blink's
        # widget focus and mouse delivery, without any Win32 caption routing.
        s = cut(s, "bool MbWebView::doDraggableRegionNcHitTest(", "void MbWebView::onImeComposition(")
        s = cut(s, "        bool isNotInDraggableRegion =", "    //onCursorChange();", "    }\n\n")
        s = cut(s, "    clearUiHwnd(m_hWnd,", "    CHECK(ThreadCall::isBlinkThread());")
        s = cut(s, "    ::RevokeDragDrop(m_hWnd);", "    return true;")
        s = cut(s, "    if (!m_isTransparent)\n        m_isTransparent = !!", "    mbWebView webviewHandle")
        s = cut(s, "void MbWebView::createWebWindowImplInUiThread(", "blink::WebView* MbWebView::createWebWindowOrViewInBlinkThread(",
            """void MbWebView::createWebWindowImplInUiThread(HWND, DWORD, DWORD ex, int, int, int w, int h)
{
    m_isTransparent = (ex & WS_EX_LAYERED) != 0;
    onResize(w, h, false);
}

""")
        s = s.replace("    if (IsWindow(m_hWnd))\n        return;", "")
        s = cut(s, "LRESULT MbWebView::windowProcImpl(", "void MbWebView::setClientSizeLocked(")
        s = cut(s, "    if (m_isWebWindowMode && needSetHostWnd)", "\n}")
        s = cut(s, "bool MbWebView::setCursorInfoTypeByCache()", "void MbWebView::setCursor(", """
bool MbWebView::setCursorInfoTypeByCache() { return false; } // Caller owns the pointer.
""")
        s = cut(s, "    m_cursor = cursor;", "\n}", "    m_cursor = cursor;")
        s = cut(s, "void MbWebView::onPaint(HWND", "void MbWebView::setIsTransparent(")
        s = cut(s, "    ::ShowWindow(m_hWnd, nCmdShow);", "bool MbWebView::setWindowTitle(", "}\n\n")
        s = cut(s, "    m_windowTitle = title;", "\n}", "    m_windowTitle = title;\n    return true;")
        return s.replace("    if (webview)\n        callback(webviewHandle, param, es, mbVal->getId());",
                         "    if (!mbVal) return;\n    if (webview && callback)\n        callback(webviewHandle, param, es, mbVal->getId());")
    patch("content/browser/MbWebview.cpp", view)
    def widget(s):
        s = s.replace("::PostMessageW(webview->getHostWnd(), WM_CLOSE, 0, 0);", "").replace(
            "::ClientToScreen(parentWebview->getHostWnd(), &point);", "")
        # The desktop implementation walks the whole document to place a
        # WM_IME composition window, even for clicks in non-editable text.
        # The Android host needs only editor identity, type and UTF-16
        # ranges. Keep field contents in Blink. The CLI has no IME.
        start = s.index("void RenderWidgetHostImpl::TextInputStateChanged(")
        end = s.index("\n}", start)
        if "FirstRectForCharacterRange(0, state->selection.end(), rect)" not in s[start:end]:
            raise RuntimeError("Review upstream keyboard handling")
        return s[:start] + """#if defined(__BIONIC__)
extern "C" void mmbKeyboardMode(mbWebView,int,int,int,int,int,int) __attribute__((weak));
#endif
""" + s[start:s.index("{", start)] + """{
#if defined(__BIONIC__)
    if (!mmbKeyboardMode) return;
    int mode = 0;
    if (state && !state->always_hide_ime && state->mode != ui::TEXT_INPUT_MODE_NONE &&
        state->type != ui::TEXT_INPUT_TYPE_NONE &&
        state->vk_policy == ui::mojom::VirtualKeyboardPolicy::AUTO) {
        switch (state->type) {
        case ui::TEXT_INPUT_TYPE_PASSWORD: mode = 2; break;
        case ui::TEXT_INPUT_TYPE_EMAIL: mode = 3; break;
        case ui::TEXT_INPUT_TYPE_TELEPHONE: mode = 4; break;
        case ui::TEXT_INPUT_TYPE_NUMBER: mode = 5; break;
        case ui::TEXT_INPUT_TYPE_URL: mode = 6; break;
        default: mode = 1;
        }
    }
    int start=-1, end=-1, composingStart=-1, composingEnd=-1;
    if (mode && mode != 2 && state->selection.IsValid() && state->selection.GetMax() <= INT32_MAX) {
        start=state->selection.start();
        end=state->selection.end();
        if (state->composition && state->composition->IsValid() && state->composition->GetMax() <= INT32_MAX) {
            composingStart=state->composition->start();
            composingEnd=state->composition->end();
        }
    }
    if (m_mbWebView) mmbKeyboardMode(m_mbWebView->getWebviewHandle(),mode,
        mode ? state->node_id : 0,start,end,composingStart,composingEnd);
#endif""" + s[end:]
    patch("content/browser/RenderWidgetHostImpl.cpp", widget)
    def events(s):
        s = s.replace("::ScreenToClient(hWnd, &point);", "").replace("::IsWindow(hWnd) && !info.isWillDestroy", "!info.isWillDestroy")
        s = cut(s, "        POINT ptCursor;", "        if (ptCursor.x < 2)", "        POINT ptCursor{GET_X_LPARAM(lParam), GET_Y_LPARAM(lParam)};\n")
        s = cut(s, "    if (GetKeyState(VK_CONTROL)", "\n}")
        return s
    patch("content/renderer/PlatformEventHandler.cpp", events)

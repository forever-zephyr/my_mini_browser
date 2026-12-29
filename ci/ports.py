"""Inventory upstream port inputs without executing the legacy build scripts."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from elf_manifest import manifest, v8_defines
from view_defaults import restrict_defaults

root = Path("upstream")
report = {}
for name in ("blink", "chromium", "gen", "icu", "openssl", "skia", "util", "v8_108", "v8_108_gen"):
    path = root / "fastmake/buildcfg" / (name + "_build.js")
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    # Literal entries only. The scripts also contain conditionals and variable expansions.
    entries = sorted(set(re.findall(r'^\s*"\$\{srcPath\}/([^"$]+\.(?:cc|cpp|c|S))"', text, re.M)))
    missing = [p for p in entries if not (root / p).is_file()]
    report[name] = {"literal_entries": len(entries), "absent": missing}
    print(name, len(entries), "literal paths,", len(missing), "absent", missing[:3])
for path in ("gen/v8x64linux", "gen/v8arm64linux", "gen/v8arm64android", "gen/v8x64win",
             "content/resources/embedded_linux_x64.cc", "content/resources/V8108SnapshotBlobBinX64Linux.cpp"):
    report[path] = (root / path).exists()
    print(path, report[path])
Path("inventory.json").write_text(json.dumps(report, indent=2))

# The checked-in build flag and bindings are Windows-specific. Keep each
# regenerated target in its own include tree, ahead of the upstream headers.
generator = "mojo/public/tools/bindings/mojom_bindings_generator.py"
interface = "ui/gfx/mojom/native_handle_types"
(root / "templates").mkdir(exist_ok=True)
# The aggregate precompile task also imports legacy Java/Jinja filters.
sys.path.insert(0, str((root / generator).resolve().parent))
import mojom_bindings_generator as bindings
bindings.template_expander.PrecompileTemplates(bindings.LoadGenerators("c++"), str(root / "templates"))


def patch_host():
    pump = root / "base/message_loop/message_pump_epoll.cc"
    code = pump.read_text(encoding="utf-8-sig")
    # The fork omits the dynamic span range constructor. This view expires
    # before poll_events, which stays unchanged during both dispatch passes.
    pump.write_text(code.replace("span(poll_events).first(poll_events.size())",
                                 "span<epoll_event>(poll_events.data(), poll_events.size())"))
    # Leave the native RunLoop, navigation, view creation and rendering in place.
    # A headless view has no GTK handle or debug windows.
    source = root / "mbvip/core/mb.cpp"
    text = source.read_bytes().decode("latin1").replace("\r\n", "\n")
    replacements = [
        ('#include "ui/display/win/screen_win.h"', ""),
        ('#include <gtk/gtk.h>\n#include <gdk/gdkkeysyms-compat.h>',
         '#if defined(MINI_GTK_HOST)\n#include <gtk/gtk.h>\n#include <gdk/gdkkeysyms-compat.h>\n#endif'),
        ('#if !defined(WIN32)\n    checkThreadCallIsValid', '#if defined(MINI_GTK_HOST)\n    checkThreadCallIsValid'),
        ('#ifdef OS_LINUX\n    return HwndToGtkWindow(handle);\n#else\n    return handle;',
         '#ifdef MINI_GTK_HOST\n    return HwndToGtkWindow(handle);\n#else\n    return nullptr;'),
        ('#else\n    gtk_init(', '#elif defined(MINI_GTK_HOST)\n    gtk_init('),
        ('#if OS_LINUX\nstatic gboolean', '#if defined(MINI_GTK_HOST)\nstatic gboolean'),
        ('#if OS_LINUX\n        g_timeout_add', '#if defined(MINI_GTK_HOST)\n        g_timeout_add'),
        ('base::StringPiece(param)', 'std::string_view(param)'),
    ]
    for begin in ("    GtkDialogFlags", "static void onGtkActivate", "    GtkWidget* window;"):
        replacements.append(("#if !defined(OS_WIN)\n" + begin, "#if defined(MINI_GTK_HOST)\n" + begin))
    for before, after in replacements:
        if text.count(before) != 1:
            raise RuntimeError("Review host adaptation: " + before)
        text = text.replace(before, after)
    source.write_bytes(text.encode("latin1"))
    renderer = root / "content/renderer/RenderThreadImpl.cpp"
    data = renderer.read_bytes().decode("latin1").replace("\r\n", "\n")
    data = data.replace('//size_t font_cache_limit;', 'size_t font_cache_limit;')
    start = data.index("extern unsigned char icudtlData[")
    end = data.index("#if 1", start)
    data = data[:start] + '''extern "C" const unsigned char icudtlData[];
extern "C" const unsigned char MiniV8Snapshot[];
extern "C" const int MiniV8SnapshotSize;
''' + data[end:]
    start = data.index("    v8::StartupData snapshotBlob;")
    end = data.index("\n}\n\nvoid RenderThreadImpl::initializeWebKitOnThread", start)
    data = data[:start] + '''    CHECK_GT(MiniV8SnapshotSize, 0);
    v8::StartupData snapshotBlob{reinterpret_cast<const char*>(MiniV8Snapshot), MiniV8SnapshotSize};
    v8::V8::SetSnapshotDataBlob(&snapshotBlob);''' + data[end:]
    start = data.index("    initializeICUWithFileDescriptorInternal();")
    end = data.index("    initV8Data();", start)
    data = data[:start] + '''    CHECK(initializeICUWithFileDescriptorInternal());
#if BUILDFLAG(IS_ANDROID)
    constexpr char directory[] = "/system/fonts";
#else
    constexpr char directory[] = "/usr/share/fonts";
#endif
    auto fonts = SkFontMgr_New_Custom_Directory(directory);
    CHECK(fonts && fonts->countFamilies());
    blink::FontCache::SetFontManager(std::move(fonts));
''' + data[end:]
    start = data.index("#if defined(OS_WIN)", data.index("    blink::Initialize(blinkPlatformImpl"))
    end = data.index("#endif", start) + len("#endif")
    data = data[:start] + data[end:]
    data = data.replace('printf("initializeICUWithFileDescriptorInternal: %p\\n", icudtlData);',
                        'udata_setFileAccess(UDATA_ONLY_PACKAGES, &err);')
    renderer.write_bytes(b'#include "base/system/sys_info.h"\n' + data.encode("latin1"))
    # The compatibility header has START (0x010d) and COMPOSITION (0x010f)
    # but omits the corresponding end event.
    compat = root / "linux/windows.h"
    with compat.open("ab") as stream:
        stream.write(b"\n#ifndef WM_IME_ENDCOMPOSITION\n#define WM_IME_ENDCOMPOSITION 0x010e\n#endif\n")
    # Chromium's non-owning callback type checks require the full loop type.
    dispatcher = root / "content/common/ThreadCall.cpp"
    dispatcher.write_bytes(b'#include "third_party/libuv/include/uv.h"\n' + dispatcher.read_bytes())
    # The POSIX facade already provides LOWORD/HIWORD. Preserve signed
    # coordinates for pointer events outside the client rectangle.
    view = root / "content/browser/MbWebview.cpp"
    restrict_defaults(root)
    code = view.read_bytes().decode("latin1").replace("\r\n", "\n")
    code = '#include "third_party/icu/source/common/unicode/uloc.h"\n#include <cstdio>\n' + code
    code = code.replace("sprintf_s(", "std::snprintf(")
    start = code.index("    LANGID langId = GetUserDefaultUILanguage();")
    end = code.index("    blink::web_pref::WebPreferences", start)
    code = code[:start] + """    UErrorCode status = U_ZERO_ERROR;
    char language[ULOC_FULLNAME_CAPACITY]{};
    uloc_toLanguageTag(uloc_getDefault(), language, sizeof(language), false, &status);
    const char* preferred = (status == U_ZERO_ERROR && language[0]) ? language : "en";
""" + code[end:]
    code = code.replace('preferences.accept_languages = "cn-ZH,cn";', 'preferences.accept_languages = preferred;')
    coordinates = '''#define GET_X_LPARAM(lp) static_cast<int16_t>(LOWORD(lp))
#define GET_Y_LPARAM(lp) static_cast<int16_t>(HIWORD(lp))'''
    code = code.replace('#include <windowsx.h>', coordinates)
    events = root / "content/renderer/PlatformEventHandler.cpp"
    events.write_bytes(events.read_bytes().replace(b'#include <windowsx.h>', coordinates.encode()))
    platform = root / "content/renderer/RendererBlinkPlatformImpl.cpp"
    code_platform = platform.read_bytes().decode("latin1").replace("#include <combaseapi.h>", "")
    # MiniBlink's resource helper expects uncompressed CSS strings.
    styles = []
    for resource, relative in (
            ("THEME_CHROMIUM_LINUX", "html/resources/linux.css"),
            ("CUSTOMIZABLE_SELECT_LINUX", "html/resources/customizable_select_linux.css"),
            ("THEME_CHROMIUM_ANDROID", "html/resources/android.css"),
            ("FULLSCREEN_ANDROID", "css/fullscreenAndroid.css")):
        css = (root / "third_party/blink/renderer/core" / relative).read_text(encoding="utf-8-sig")
        styles.append(f"    case IDR_UASTYLE_{resource}_CSS: return {json.dumps(css)};\n")
    start = code_platform.index("    case IDR_UASTYLE_THEME_CHROMIUM_LINUX_CSS:")
    end = code_platform.index("    case IDR_UASTYLE_MATHML_CSS:", start)
    platform.write_bytes((code_platform[:start] + "".join(styles) + code_platform[end:]).encode("latin1"))
    code = code.replace("#if defined(USE_OZONE)\n#include <cairo.h>", "#if defined(MINI_GTK_HOST)\n#include <cairo.h>")
    code = code.replace("#else\n        if (IsLinuxOpenglDraw()", "#elif defined(MINI_GTK_HOST)\n        if (IsLinuxOpenglDraw()")
    view.write_bytes(code.encode("latin1"))
    # Keep the MiniBlink compatibility HWND distinct from an Ozone widget
    # or ANativeWindow. GTK alone needs an additional Cairo backing store.
    for ext in ("h", "cpp"):
        file = root / ("content/viz/OffscreenDisplayClient." + ext)
        code = file.read_text(encoding="utf-8-sig")
        code = code.replace("gfx::AcceleratedWidget m_hwnd", "HWND m_hwnd")
        if ext == "h":
            code = '#include <windows.h>\n' + code
        else:
            code = '#include "core/frame.hpp"\n' + code
            code = code.replace("    bool m_isPostDamageRect = false;",
                                "    std::shared_ptr<mini::Frames> m_frames = std::make_shared<mini::Frames>();\n"
                                "    bool m_isPostDamageRect = false;")
            code = code.replace("        m_isLayeredWnd = (WS_EX_LAYERED", "        m_isLayeredWnd = m_hwnd && (WS_EX_LAYERED")
            code = code.replace("    webview->onAllocatedBitmapMemory(pixelSize, surface, bitmap, lock);",
                                "#if defined(MINI_GTK_HOST)\n    webview->onAllocatedBitmapMemory(pixelSize, surface, bitmap, lock);\n#endif")
            start = code.index("    int64_t webviewId = m_mbwebviewId;", code.index("void OffscreenWindowUpdater::Draw("))
            end = code.index("    runDrawCallback(m_mbwebviewId,", start)
            code = (code[:start] + '#if !defined(MINI_GTK_HOST)\n#include "ci/offscreen_draw.inc"\n#else\n'
                    + code[start:end] + "#endif\n" + code[end:])
            code = code.replace('#include "skia/ext/skia_utils_win.h"', '#include "third_party/skia/include/core/SkCanvas.h"')
            code = code.replace("#if !BUILDFLAG(IS_WIN)\n#include <cairo.h>", "#if defined(MINI_GTK_HOST)\n#include <cairo.h>")
            code = code.replace("#if BUILDFLAG(IS_LINUX)\n    cairo_surface_t", "#if defined(MINI_GTK_HOST)\n    cairo_surface_t")
            code = code.replace("#if !defined(OS_WIN)\n    if (m_surface)", "#if defined(MINI_GTK_HOST)\n    if (m_surface)")
            code = code.replace("#else\n    surface = skia::GetNativeDrawingContext", "#elif defined(OS_WIN)\n    surface = skia::GetNativeDrawingContext")
            code = code.replace("#else\n    if (!m_isWebWindowMode)", "#elif defined(MINI_GTK_HOST)\n    if (!m_isWebWindowMode)")
        file.write_text(code)
    device = root / "components/viz/service/display_embedder/software_output_device_winlinux.cc"
    code = device.read_text(encoding="utf-8-sig").replace("#include <cairo.h>", "")
    # Every BeginPaintDelegated acquires canvas_lock_, including empty damage.
    code = code.replace("    if (intersected_damage_rect.IsEmpty())\n        return;\n", "")
    code = code.replace("    if (!canvas_) {\n        canvas_lock_.Release();",
                        "    if (!canvas_ || damage_rect.IsEmpty()) {\n        canvas_lock_.Release();")
    code = code.replace("bitmap_pixels = (uint8_t*)malloc(required_bytes);",
                        "bitmap_pixels = (uint8_t*)calloc(1, required_bytes);\n    CHECK(bitmap_pixels);")
    code = code.replace("    if (bitmap_pixels_)\n        free(bitmap_pixels_);\n#else",
                        "    canvas_.reset();\n    free(bitmap_pixels_);\n#else")
    code = code.replace("    if (has_transparent_background_canvas_) {\n        transparent_background_canvas_->clear",
                        "    if (transparent_background_canvas_) {\n        transparent_background_canvas_->clear")
    device.write_text(code)
    host = root / "content/viz/VizHost.cpp"
    host.write_bytes(host.read_bytes().replace(b'm_widget(/*widget*/ nullptr)', b'm_widget(gfx::kNullAcceleratedWidget)'))
    provider = device.with_name("output_surface_provider_impl.cc")
    code = provider.read_text(encoding="utf-8-sig")
    start = code.index("#if BUILDFLAG(IS_OZONE)")
    end = code.index("#endif", start) + len("#endif")
    provider.write_text((code[:start] + code[end:]).replace("CreateSoftwareOutputDeviceWinOrLinux(surface_handle,",
                                                            "CreateSoftwareOutputDeviceWinOrLinux(nullptr,"))


def platform_interfaces(out, target):
    viz = "services/viz/privileged/mojom/compositing/"
    blink = "third_party/blink/public/mojom/"
    modules = {viz + "display_private": viz + "compositing",
               "gpu/ipc/common/gpu_channel": "gpu/ipc/common/gpu_channel_mojom",
               blink + "page/widget": blink + "mojom_core"}
    features = ["is_posix"]
    if target == "android":
        features += ["is_android", "can_set_refresh_rate"]
        modules.update({viz + "frame_sink_manager": viz + "compositing",
                        blink + "loader/resource_load_info_notifier": blink + "mojom_platform"})
    else:
        features += ["is_linux", "is_linux_or_chromeos", "supports_native_pixmap"]
        modules[blink + "memory_usage_monitor_linux"] = blink + "mojom_core"
    pending = [name + ".mojom" for name in modules]
    inputs = set()
    while pending:
        name = pending.pop()
        if name in inputs:
            continue
        if not re.fullmatch(r"[\w/-]+\.mojom", name) or name.startswith("/"):
            raise ValueError(name)
        path = root / name
        if not path.exists():
            rev = "c252d6a429e2ccfd21d062e643983b145e8bf0a7"
            print("Supplementing IDL from Chromium", rev, name, flush=True)
            path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "30", "-o", str(path),
                            f"https://raw.githubusercontent.com/chromium/chromium/{rev}/{name}"], check=True)
        inputs.add(name)
        pending.extend(re.findall(r'^\s*(?:\[[^\]]+\]\s*)?import\s+"([^"]+)"', path.read_text(), re.M))
    subprocess.run([sys.executable, "mojo/public/tools/mojom/mojom_parser.py", "--input-root", ".",
                    "--output-root", out, *(v for flag in features for v in ("--enable-feature", flag)),
                    "--mojoms", *sorted(inputs)], check=True, cwd=root)
    for name, mapping in modules.items():
        variants = [["--generate_non_variant_code"], ["--generate_non_variant_code", "--generate_message_ids"], []]
        if name.startswith(blink):
            variants.append(["--variant", "blink", "--for_blink"])
        for options in variants:
            suffix = "_blink" if "--for_blink" in options else ""
            subprocess.run([sys.executable, generator, "-o", out, "generate", "-g", "c++",
                            "--bytecode_path", "templates", "--typemap", "gen/" + mapping + suffix + "__type_mappings",
                            *options, "./" + name + ".mojom"], cwd=root, check=True)
    print(target, "callback bindings regenerated from", len(inputs), "IDL sources", flush=True)


def prepare_target(target):
    out = "gen-" + target
    (root / out / "build").mkdir(parents=True, exist_ok=True)
    base = (root / "build/buildflag.h").read_text(encoding="utf-8-sig")
    marker = "#define BUILDFLAG_INTERNAL_IS_OZONE() 0"
    if base.count(marker) != 1:
        raise RuntimeError("Review upstream Ozone flags")
    if target == "linux":
        base = base.replace(marker, "#define BUILDFLAG_INTERNAL_IS_OZONE() 1")
    (root / out / "build/buildflag.h").write_text(base)
    features = ["is_linux_or_chromeos", "supports_native_pixmap"] if target == "linux" else ["is_android"]
    parse = [sys.executable, "mojo/public/tools/mojom/mojom_parser.py",
             "--input-root", ".", "--output-root", out]
    for feature in features:
        parse += ["--enable-feature", feature]
    subprocess.run([*parse, "--mojoms", interface + ".mojom", "mojo/public/mojom/base/shared_memory.mojom",
                    "mojo/public/mojom/base/unguessable_token.mojom"], cwd=root, check=True)
    for suffix, options in [("", ["--generate_non_variant_code"]), ("", ["--generate_non_variant_code", "--generate_message_ids"]), ("", []),
                            ("_blink", ["--variant", "blink", "--for_blink"])]:
        subprocess.run([sys.executable, generator, "-o", out, "generate", "-g", "c++",
                        "--bytecode_path", "templates", "--typemap", "gen/" + interface + suffix + "__type_mappings",
                        *options, "./" + interface + ".mojom"], cwd=root, check=True)
    header = (root / out / (interface + ".mojom-shared.h")).read_text()
    expected = "NativePixmapPlaneDataView" if target == "linux" else "AHardwareBufferHandleDataView"
    if expected not in header or "DXGIHandleDataView" in header:
        raise RuntimeError("Incorrect platform in " + out)
    # MiniBlink compiles out Perfetto and sets MOJO_TRACE_ENABLED to 0.
    # Respect that setting in the generated trace writers only. Keep the
    # actual Mojo constructors, validators and serializers unchanged.
    trace_flags = (root / "gen/mojo/public/cpp/bindings/mojo_buildflags.h").read_text()
    if "#define BUILDFLAG_INTERNAL_MOJO_TRACE_ENABLED() (0)" not in trace_flags:
        raise RuntimeError("Review Perfetto configuration")
    for suffix in (".mojom.cc", ".mojom-blink.cc"):
        file = root / out / (interface + suffix)
        code = file.read_text()
        code, count = re.subn(r"(void \w+::WriteIntoTrace\(\s*perfetto::TracedValue \w+\) const\s*\{)(.*?)(\n\})",
                              r"\1\n#if BUILDFLAG(MOJO_TRACE_ENABLED)\2\n#endif\3", code, flags=re.S)
        if "WriteIntoTracedValueWithFallback" in code and not count:
            raise RuntimeError("Review generated trace methods in " + str(file))
        file.write_text(code)
    print(target, "regenerated", expected, flush=True)
    return out


# Compile rather than just listing missing files. These diagnostics target the
# actual API entry and renderer and are distinct from the shared C++ self-test.
cfg = (root / "fastmake/buildcfg/blink_build.js").read_text(errors="replace")
flags = re.findall(r'^\s*"(-D[^"]+)"', cfg.split('"cmd":[')[-1], re.M)
paths = re.findall(r'^\s*"\$\{srcPath\}/([^"$]*)"', cfg.split("...constVal.includePaths,")[-1].split("],")[0], re.M)
includes = list(dict.fromkeys([".", "linux", "gen", "v8", "v8/include", "third_party/fp16/src/include",
                               "base/allocator/partition_allocator/src", "gen/base/allocator/partition_allocator/src",
                               "third_party/zlib", "third_party/boringssl/src/include", "third_party/libuv/include", *paths]))
ndk = Path(os.environ["ANDROID_NDK_HOME"]) / "toolchains/llvm/prebuilt/linux-x86_64/bin"
gtk = []
if os.environ.get("WITH_GTK") == "true":
    gtk = shlex.split(subprocess.check_output(["pkg-config", "--cflags", "gtk+-3.0"], text=True))
results = {}
patch_host()
from elf_adapt import adapt
adapt(root)
for target, compiler in [("linux", "clang++"), ("android", str(ndk / "aarch64-linux-android26-clang++"))]:
    full = os.environ.get("FULL_TARGET")
    if full and target != full:
        continue
    # The application owns the Android UI. Use the same offscreen Chromium
    # interfaces as the console host, without the Chrome Java app or its JNI
    # bindings. The NDK, Bionic, V8, Skia and runtime target stay Android.
    bitmap_android = full == "android"
    platform = "linux" if bitmap_android else target
    out = prepare_target(platform)
    if bitmap_android:
        config = (root / "build/build_config.h").read_text(encoding="utf-8-sig")
        config = config.replace("#elif defined(ANDROID)\n#define OS_ANDROID 1",
                                "#elif defined(ANDROID) && !defined(__BIONIC__)\n#define OS_ANDROID 1")
        # Bionic's feature defines come from its system headers.
        (root / out / "build/build_config.h").write_text("#include <sys/cdefs.h>\n" + config)
        yuv = root / "third_party/libyuv/source/row_neon64.cc"
        yuv.write_text(re.sub(r"\b(v\d+) \.8h", r"\1.8h", yuv.read_text(encoding="utf-8-sig")))
    opts = ["-std=c++20", "-fms-extensions", "-DNDEBUG", "-w", "-ferror-limit=20", "-I" + out,
            "-I../ft-" + target + "/include", "-I../freetype/include"]
    opts += ["-I" + item for item in includes] + ["-I.."]
    opts += [f for f in flags if not f.startswith(("-DV8_", "-DCPPGC_", "-DBUILDING_V8_SHARED", "-DOS_LINUX",
                                                  "-DUSE_GLIB", "-DUSE_AURA", "-DUSE_OZONE"))]
    opts += ["-D" + flag for flag in v8_defines(target)]
    if platform == "linux":
        opts += ["-DOS_LINUX_FOR_WIN", "-DUSE_AURA", "-DUSE_OZONE"]
        if gtk:
            opts += ["-DMINI_GTK_HOST", "-DUSE_GLIB", *gtk]
    if not os.environ.get("FULL_TARGET") or target == os.environ["FULL_TARGET"]:
        platform_interfaces(out, platform)
    try:
        manifest(platform)
        if bitmap_android:
            inventory = json.loads(Path("manifest-linux.json").read_text())
            inventory["target"] = "android"
            inventory["host"] = "linux"
            sources = inventory["sources"]
            for src in list(sources):
                if "x86" in Path(src).parts or Path(src).stem.lower().endswith(
                        ("_x86", "_sse2", "_ssse3", "_avx2", "_hsw", "_skx")):
                    inventory["excluded_or_replaced"][src] = "ARM64"
                    del sources[src]
            sources["skia/ext/convolver_neon.cc"] = "platform"
            uv = "third_party/libuv/src/unix/"
            sources[uv + "no-proctitle.c"] = sources.pop(uv + "proctitle.c")
            Path("manifest-android.json").write_text(json.dumps(inventory, sort_keys=True, indent=2))
    except (ValueError, FileNotFoundError) as ex:
        results[target + "-manifest"] = {"status": 1, "diagnostics": str(ex)}
        print(target, "manifest blocked", ex, flush=True)
    if os.environ.get("FULL_TARGET"):
        Path(f"compile-{target}.json").write_text(json.dumps(opts))
        continue
    units = ("v8/src/base/platform/platform-posix.cc", out + "/" + interface + ".mojom-shared.cc",
                 "mbvip/core/mb.cpp", "content/renderer/RenderThreadImpl.cpp",
                 "content/common/ThreadCall.cpp", "content/browser/MbWebview.cpp",
                 "content/viz/OffscreenDisplayClient.cpp",
                 "components/viz/service/display_embedder/software_output_device_winlinux.cc",
                 "content/viz/VizHost.cpp", "content/viz/VizClient.cpp", "content/viz/VizService.cpp",
                 "components/viz/service/display_embedder/output_surface_provider_impl.cc",
                 "content/renderer/PlatformEventHandler.cpp", "content/renderer/RendererBlinkPlatformImpl.cpp",
                 "third_party/blink/renderer/core/layout/layout_theme_" + target + ".cc",
                 "third_party/blink/renderer/core/html/parser/html_document_parser.cc",
                 out + "/" + interface + ".mojom.cc", out + "/" + interface + ".mojom-blink.cc",
                 "third_party/blink/renderer/core/html/parser/html_tokenizer.cc",
                 "third_party/blink/renderer/platform/fonts/font_cache.cc",
                 f"third_party/blink/renderer/platform/fonts/{target}/font_cache_{target}.cc",
                 "third_party/skia/src/ports/SkFontMgr_custom.cpp",
                 "third_party/skia/src/ports/SkFontMgr_custom_directory.cpp",
                 "third_party/skia/src/ports/SkFontHost_FreeType.cpp",
                 "third_party/skia/src/ports/SkFontHost_FreeType_common.cpp",
                 "base/message_loop/message_pump_epoll.cc")
    def compile_unit(unit):
        name = target + "-" + Path(unit).stem
        argv = [compiler, *opts, "-c", unit, "-o", "../" + name + ".o"]
        proc = subprocess.run(argv, cwd=root, capture_output=True, text=True, errors="replace")
        results[name] = {"status": proc.returncode, "command": argv, "diagnostics": proc.stderr}
        reason = next((s for s in proc.stderr.splitlines() if "error:" in s), "")
        print(name, "compiled" if proc.returncode == 0 else "blocked", reason, flush=True)
        if proc.returncode:
            print(proc.stderr[:3200], flush=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(compile_unit, units))
Path("port-builds.json").write_text(json.dumps(results, indent=2))
if any(entry["status"] for entry in results.values()):
    raise SystemExit("Port build incomplete. See port-builds.json for the exact commands and diagnostics.")

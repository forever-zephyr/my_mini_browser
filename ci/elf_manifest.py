"""Resolve current 132 inputs on the case-sensitive Actions filesystem."""
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

root = Path("upstream")
ns = "{http://schemas.microsoft.com/developer/msbuild/2003}"


def v8_defines(target):
    """Keep Blink and V8 on the same pointer, object layout and GC configuration."""
    xml = ET.parse(root / "build/v8/v8_1.vcxproj")
    opts = next(e.find(ns + "ClCompile") for e in xml.iter(ns + "ItemDefinitionGroup")
                if "Release|x64" in e.get("Condition", ""))
    defs = opts.findtext(ns + "PreprocessorDefinitions").split(";")
    omit = ("V8_TARGET_", "V8_HOST_", "V8_WIN", "V8_ENABLE_ETW", "V8_ENABLE_SYSTEM_INSTRUMENTATION")
    macros = [v for v in defs if v.startswith(("V8_", "CPPGC_")) and not v.startswith(omit)]
    if target == "android":
        macros = [v for v in macros if v not in ("V8_ENABLE_WASM_SIMD256_REVEC", "V8_ENABLE_BUILTIN_JUMP_TABLE_SWITCH")]
        macros += ["ANDROID", "V8_ANDROID_LOG_STDOUT"]
    arch = {"linux": "X64", "android": "ARM64"}[target]
    return macros + ["V8_TARGET_ARCH_" + arch, "V8_TARGET_OS_" + target.upper()]


def project(name):
    path = root / "build" / (name + ".vcxproj")
    xml = ET.parse(path)
    for item in xml.iter(ns + "ClCompile"):
        if "Include" not in item.attrib:
            continue
        if any((not e.get("Condition") or "Release|x64" in e.get("Condition"))
               and e.text.lower() == "true" for e in item.findall(ns + "ExcludedFromBuild")):
            continue
        src = item.get("Include").replace("\\", "/")
        if not src.startswith("../../") or ".." in Path(src[6:]).parts:
            raise ValueError(src)
        yield Path(src[6:])


def resolve(path):
    if (root / path).is_file():
        return path
    current = root
    for name in path.parts:
        matches = [p for p in current.iterdir() if p.name.casefold() == name.casefold()]
        if len(matches) != 1:
            raise FileNotFoundError(f"Missing or ambiguous path {path} under {current}")
        current = matches[0]
    return current.relative_to(root)


def manifest(target):
    assert target in ("linux", "android")
    other = "android" if target == "linux" else "linux"
    chosen, removed, renamed = {}, {}, {}
    def add(src, project_name):
        actual = resolve(src)
        if actual != src:
            renamed[str(src)] = str(actual)
        if actual.suffix not in {".cc", ".cpp", ".c", ".cxx", ".S"}:
            raise ValueError(str(actual))
        chosen.setdefault(str(actual), project_name)

    for group in ("miniblink108/mb_platform", "miniblink108/miniblink108", "chromium/chromium",
                  "miniblink108/gen_1", "harfbuzz/harfbuzz", "skia/skia", "util/util", "v8/v8_gin"):
        for src in project(group):
            path = str(src)
            if path.startswith("content/resources/"):
                removed[path] = "use freshly generated resources"
            elif path in {"ui/gfx/gdi_util.cc", "ui/gfx/icon_util.cc", "linux/linuxgdi.cpp", "linux/linuxgl.cpp",
                          "content/renderer/ClipboardHostImpl.cpp", "content/ui/ClipboardUtil.cpp",
                          "base/profiler/win32_stack_frame_unwinder.cc"} or "_win_partition." in path or "_win_allocator." in path or path in {
                              "content/browser/SharedTimerWin.cpp", "ui/gfx/font_util.cc", "ui/gfx/sys_color_change_listener.cc", "components/viz/host/layered_window_updater_impl.cc",
                              "components/viz/service/display/dc_layer_overlay.cc", "components/viz/common/display/use_layered_window.cc"}:
                removed[path] = "desktop platform only, offscreen view has no native clipboard"
            elif path.startswith("third_party/dav1d/") and ("x86" in src.parts or "_init_tmpl" in src.name):
                removed[path] = "no-assembly dav1d uses portable implementations"
            elif group != "miniblink108/miniblink108" and (set(src.parts) & {"crdtp", "abseil-cpp"} or
                    src.parent.name == "zlib" or src.name == "compression_utils_portable.cc"):
                removed[path] = "shared V8 archive"
            elif path.startswith("third_party/libcurl/"):
                removed[path] = "separate POSIX network build"
            elif set(src.parts) & {"win", "win32", "windows"} or re.search(r"(_win(32|64)?|_win_dw|_windows|_xp)$", src.stem.lower()):
                variants = []
                for os_name in ("posix", target):
                    sibling = src.with_name(re.sub(r"_win(?:32|64)?$", "_" + os_name, src.stem) + src.suffix)
                    if sibling != src and sibling.name not in {"font_fallback_linux.cc", "font_render_params_linux.cc"} and (root / sibling).is_file():
                        add(sibling, group)
                        variants.append(str(sibling))
                removed[path] = variants or "Windows-specific"
            elif src.stem.endswith("_" + other) or (target == "android" and
                    (src.stem.endswith(("_x86", "_sse2", "_ssse3", "_avx2", "_hsw", "_skx")) or "x86" in src.parts)):
                removed[path] = "other target"
            else:
                add(src, group)
    for src in ("base/message_loop/message_pump_epoll.cc", "base/threading/platform_thread_internal_posix.cc",
                "base/threading/platform_thread_linux_base.cc", "base/files/file_descriptor_watcher_posix.cc",
                "base/allocator/partition_allocator/src/partition_alloc/page_allocator_internals_posix.cc",
                "third_party/blink/renderer/core/layout/layout_theme_" + target + ".cc",
                "third_party/blink/renderer/platform/fonts/" + target + "/font_cache_" + target + ".cc",
                "third_party/blink/renderer/platform/fonts/" + target + "/font_unique_name_lookup_" + target + ".cc"):
        add(Path(src), "platform")
    for src in ("src/ports/SkDebug_stdio.cpp", "src/ports/SkFontHost_FreeType.cpp", "src/ports/SkFontHost_FreeType_common.cpp",
                "src/ports/SkFontMgr_custom.cpp", "src/ports/SkFontMgr_custom_directory.cpp", "src/ports/SkOSFile_posix.cpp",
                "src/utils/SkGetExecutablePath_linux.cpp", "modules/skottie/src/SlotManager.cpp",
                "modules/skresources/src/SkAnimCodecPlayer.cpp", "modules/skshaper/src/SkShaper.cpp",
                "modules/skshaper/src/SkShaper_factory.cpp", "modules/skshaper/src/SkShaper_primitive.cpp"):
        add(Path("third_party/skia") / src, "skia/skia")
    add(Path("ui/gfx/font_render_params_skia.cc"), "platform")
    add(Path("third_party/blink/renderer/controller/memory_usage_monitor_posix.cc"), "platform")
    allocator = Path("base/allocator/partition_allocator/src/partition_alloc/partition_alloc_base")
    for src in ("threading/platform_thread_posix.cc", "debug/stack_trace_posix.cc",
                "time/time_now_posix.cc", "time/time_conversion_posix.cc"):
        add(allocator / src, "platform")
    uv = Path("third_party/libuv/src")
    for src in sorted((root / uv).glob("*.c")):
        add(src.relative_to(root), "platform")
    unix = ("async core dl fs getaddrinfo getnameinfo linux loop loop-watcher pipe poll process procfs-exepath "
            "random-devurandom random-getrandom random-sysctl-linux signal stream tcp thread tty udp")
    for name in unix.split() + ["no-proctitle" if target == "android" else "proctitle"]:
        add(uv / "unix" / (name + ".c"), "platform")
    for module in ("web_memory", "v8_contexts"):
        for suffix in (".mojom-blink.cc", ".mojom-shared.cc"):
            add(Path("gen/components/performance_manager/public/mojom") / (module + suffix), "generated")
    for name in ("ui/gfx/mojom/native_handle_types", "services/viz/privileged/mojom/compositing/frame_sink_manager",
                 "services/viz/privileged/mojom/compositing/display_private", "gpu/ipc/common/gpu_channel",
                 "third_party/blink/public/mojom/page/widget", "third_party/blink/public/mojom/memory_usage_monitor_linux",
                 "third_party/blink/public/mojom/loader/resource_load_info_notifier"):
        for suffix in (".mojom.cc", ".mojom-shared.cc", ".mojom-blink.cc"):
            new = Path("gen-" + target) / (name + suffix)
            if (root / new).is_file():
                old = "gen/" + name + suffix
                # Only link IPC implementations used by this fork. MiniBlink
                # supplies its own in-process remotes for the other interfaces.
                if old not in chosen and name != "ui/gfx/mojom/native_handle_types":
                    continue
                chosen.pop(old, None)
                removed[old] = str(new)
                add(new, "generated")
    if len(chosen) < 6500 or "content/renderer/RenderThreadImpl.cpp" not in chosen:
        raise ValueError("Incomplete platform manifest")
    data = {"target": target, "sources": chosen, "excluded_or_replaced": removed, "case_fixes": renamed}
    Path("manifest-" + target + ".json").write_text(json.dumps(data, indent=2, sort_keys=True))
    print(target, len(chosen), "resolved source paths,", len(renamed), "case fixes,", len(removed), "platform decisions", flush=True)
    return chosen

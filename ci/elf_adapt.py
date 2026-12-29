"""Port the fork's platform branches in the disposable Actions source tree."""
from pathlib import Path
import re


def adapt(root):
    def get(name):
        return (root / name).read_bytes().removeprefix(b"\xef\xbb\xbf").decode("latin1").replace("\r\n", "\n")

    def put(name, data):
        (root / name).write_bytes(data.encode("latin1"))

    def change(name, before, after):
        data = get(name)
        if data.count(before) != 1:
            raise RuntimeError(f"Review {name}: {before}")
        put(name, data.replace(before, after))

    def cut(name, start, end, replacement=""):
        data = get(name)
        left = data.index(start)
        put(name, data[:left] + replacement + data[data.index(end, left):])

    # Construct aggregates explicitly. libstdc++ evaluates the default
    # constructibility trait before the enclosing class is complete.
    cut("third_party/blink/renderer/core/paint/paint_layer_scrollable_area.h",
        "        pending_view_state_.emplace();", "\n    }",
        "        pending_view_state_.emplace(PendingViewState{view_state, scroll_behavior});")
    change("components/viz/service/display/surface_aggregator.cc", "stats_.emplace();",
           "stats_.emplace(AggregateStatistics{});")
    change("base/files/file_util_posix.cc", "components_span(components);",
           "components_span(components.data(), components.size());")
    # The fork already calls syscall(__NR_getrandom) directly. Keep its
    # /dev/urandom fallback and avoid a competing TLS provider.
    change("base/rand_util_posix.cc", '#include "third_party/lss/linux_syscall_support.h"', "")
    cut("base/rand_util_posix.cc", "    // The BoringSSL experiment", "#endif")
    cut("base/allocator/partition_alloc_support.cc",
        "partition_alloc::internal::logging::Win32ErrorLogMessage::Win32ErrorLogMessage(",
        "void allocator_shim::ConfigurePartitions")
    cut("third_party/blink/renderer/core/timing/measure_memory/local_web_memory_measurer.cc",
        "performance_manager::mojom::blink::WebMemoryUsage::~", "namespace blink {")
    # The vendor configuration only selects Win32 assembly. Use the portable
    # decoder for both depths and leave SIMD dispatch disabled.
    put("third_party/dav1d/libdav1d/config_dav1d.h", '#include "../config/linux-noasm/generic/config.h"\n')
    for file, include in [
        ("components/viz/service/display_embedder/skia_output_surface_dependency.h", '"base/task/single_thread_task_runner.h"'),
        ("gpu/config/gpu_feature_info.h", "<stdint.h>"),
        ("mbnet/websocket/SocketStreamHandleClient.h", "<stddef.h>"),
        ("content/renderer/DataHostImpl.h", "<windows.h>"),
    ]:
        put(file, "#include " + include + "\n" + get(file))
    change("mbvip/core/mbapi.cpp", '#include "ui/display/win/screen_win.h"', "")
    cut("components/viz/service/display_embedder/skia_output_device.cc", '    TRACE_EVENT("viz,benchmark,graphics.pipeline"',
        "    auto release_fence")
    name = "components/viz/service/frame_sinks/compositor_frame_sink_impl.cc"
    put(name, re.sub(r'    char output\[100\] = \{ 0 \};\n    sprintf_s\(output, 99,[^\n]+\n    OutputDebugStringA\(output\);', "", get(name)))
    name = "content/common/common.cpp"
    put(name, re.sub(r'^#include "(base/win/.*|skia/ext/skia_utils_win.h)"$', "", get(name), flags=re.M))
    cut("content/browser/LocalFrameHostImpl.cpp", "    base::SequencedTaskRunner::GetCurrentDefault()->PostNonNestableDelayedTask(",
        "\n}")
    # Offscreen clients do not expose the system clipboard to web content.
    change("content/renderer/WebLocalFrameClientImpl.cpp",
           "createAndBindInterface<::blink::mojom::blink::ClipboardHost, ClipboardHostImpl>(receiver.PassPipe());",
           "return; // close the unbound receiver")
    name = "content/common/StringUtil.cpp"
    cut(name, "#if defined(OS_LINUX)\n#include <iconv.h>", '#include "base/strings/string_util.h"',
        '#include "third_party/icu/source/common/unicode/ucnv.h"\n#include <climits>\n')
    cut(name, "    cchWideChar *= sizeof(WCHAR);", "#else", """
    static_assert(sizeof(WCHAR) == 2);
    if (cchWideChar > INT_MAX / 4) return;
    out->resize(cchWideChar * 4);
    UErrorCode err = U_ZERO_ERROR;
    auto n = ucnv_convert(codePage == CP_UTF8 ? "UTF-8" : "GBK", "UTF-16LE", out->data(),
        out->size(), reinterpret_cast<const char*>(lpWideCharStr), cchWideChar * 2, &err);
    out->resize(U_SUCCESS(err) ? n : 0);
""")
    cut(name, "#if defined(OS_LINUX)\n    out->resize(cbMultiByte", "#else", """#if !defined(OS_WIN)
    if (cbMultiByte > INT_MAX / 2) return;
    out->resize(cbMultiByte);
    UErrorCode err = U_ZERO_ERROR;
    auto n = ucnv_convert("UTF-16LE", codePage == CP_UTF8 ? "UTF-8" : "GBK",
        reinterpret_cast<char*>(out->data()), out->size() * 2, lpcszStr, cbMultiByte, &err);
    out->resize(U_SUCCESS(err) ? n / 2 : 0);
""")
    name = "linux/linuxwindows.cpp"
    change(name, "#include <stat.h>", "#include <sys/stat.h>\n#include <fcntl.h>")
    cut(name, "#ifndef __x86_64__", "namespace base {")
    cut(name, 'extern "C" int __cdecl __cxa_atexit', 'extern "C" int _open(')
    cut(name, "// https://refspecs.", 'extern "C" int __cdecl _read(')
    cut(name, 'extern "C" int __cdecl lstat(', 'extern "C" void DebugBreak()')
    cut(name, "class WinLogThread", '#ifdef INSIDE_BLINK\nextern "C" VOID OutputDebugStringW',
        '''extern "C" VOID OutputDebugStringA(LPCSTR message)
{
    if (message && getenv("MMB_ENGINE_TRACE")) fputs(message, stderr);
}

''')
    cut(name, "static void handlePipe", "typedef unsigned int (*FN_StartAddress)", """static void disablePipeError()
{
    struct sigaction action{};
    action.sa_handler = SIG_IGN;
    sigemptyset(&action.sa_mask);
    sigaction(SIGPIPE, &action, nullptr);
}

""")
    name = "components/viz/common/shared_element_resource_id.h"
    put(name, "#include <stdint.h>\n" + get(name))
    change("third_party/blink/renderer/core/inspector/inspector_memory_agent.cc",
           "StackTrace(addresses_to_symbolize)",
           "StackTrace(base::span<const void* const>(addresses_to_symbolize.data(), addresses_to_symbolize.size()))")
    cut("mbnet/DefaultLocalStorageDir.cpp", "    std::vector<char> buf;", "#endif",
        """    const char* folder = std::getenv("MMB_STORAGE_DIR");
    kDefaultLocalStorageDir = new base::FilePath(folder && folder[0] == '/' ? folder : "");
""")
    name = "mbnet/DefaultLocalStorageDir.cpp"
    put(name, "#include <cstdlib>\n" + get(name))
    from tls_defaults import secure_sources
    secure_sources(root, windows=False)
    name = "base/process/process_metrics_linux.cc"
    put(name, get(name).replace("ParseTotalCPUTimeFromStats(proc_stats)",
        "ParseTotalCPUTimeFromStats(base::span<const std::string>(proc_stats.data(), proc_stats.size()))"))
    name = "ipc_lite/ipc_channel_posix.h"
    change(name, '#include "base/message_loop/message_pump_glib.h"', "")
    change(name, "base::MessagePumpGlib::FdWatcher", "base::MessagePumpForIO::FdWatcher")
    name = "gen/third_party/blink/renderer/bindings/modules/v8/v8_window_modules.cc"
    put(name, "#include <windows.h>\n" + get(name))
    name = "content/browser/RenderWidgetHostImpl.cpp"
    change(name, '#include "ui/display/screen_fake.h"', '#include "ui/display/display.h"')
    cut(name, "display::Screen* getScreenOrCreate()", "void RenderWidgetHostImpl::initVisualProperties()")
    cut(name, "    display::Screen* screen = getScreenOrCreate();", "    m_visualProperties.display_mode",
        """    const gfx::Rect viewportRect(0, 0, 960, 480);
    display::Display output(1, viewportRect);
    display::ScreenInfo info;
    display::DisplayUtil::DisplayToScreenInfo(&info, output);
    m_visualProperties.screen_infos.screen_infos.clear();
    m_visualProperties.screen_infos.screen_infos.push_back(info);
    m_visualProperties.screen_infos.current_display_id = output.id();
""")
    change("services/viz/privileged/mojom/compositing/display_private.mojom",
           "  [EnableIf=is_win]\n  CreateLayeredWindowUpdater(", "  CreateLayeredWindowUpdater(")
    name = "content/viz/OffscreenDisplayClient.h"
    change(name, "    void AddChildWindowToBrowser(::gpu::SurfaceHandle child_window) override;", """
#if BUILDFLAG(IS_ANDROID)
    // This is a CPU bitmap destination. Keep compositor feedback separate
    // from the display settings of the Android window that hosts the bitmap.
    void DidCompleteSwapWithSize(const gfx::Size& size) override { last_swap_ = size; }
    void OnContextCreationResult(gpu::ContextResult result) override { context_result_ = result; }
    void SetWideColorEnabled(bool value) override { wide_color_ = value; }
    void SetPreferredRefreshRate(float rate) override { preferred_hz_ = rate; }
    gfx::Size last_swap_;
    gpu::ContextResult context_result_{};
    bool wide_color_ = false;
    float preferred_hz_ = 0;
#endif""")
    cut("content/viz/OffscreenDisplayClient.cpp", "void OffscreenDisplayClient::AddChildWindowToBrowser(",
        "// TODO(crbug.com/1052397)")
    name = "base/files/file_util_posix.cc"
    put(name, get(name).replace("as_bytes(make_span(data))", "as_bytes(span<const char>(data.data(), data.size()))"))
    change("ipc_lite/ipc_channel_posix.cc", '#include "base/threading/thread_task_runner_handle.h"', "")
    change("third_party/dav1d/libdav1d/src/lib_dav1d.c",
           '#if defined(_WIN32)\n#include "config_dav1d.h"', '#if 1\n#include "config_dav1d.h"')
    for file in ("third_party/blink/renderer/core/html/media/html_media_element.cc",
                 "components/viz/host/host_frame_sink_manager.cc",
                 "gen/third_party/blink/renderer/bindings/modules/v8/v8_html_video_element_modules.cc"):
        put(file, "#include <windows.h>\n" + get(file))
    name = "ui/gfx/gpu_fence.cc"
    change(name, "#include <sync/sync.h>", '#include "ci/fence_wait.inc"')
    change(name, "sync_wait(", "wait_for_fence(")
    cut(name, "    auto info = std::unique_ptr<sync_fence_info_data", "    *time = base::TimeTicks()",
        '#include "ci/fence_status.inc"\n')
    name = "linux/linuxwindows.cpp"
    cut(name, "struct CriticalSectionImpl {", "BOOL AppendMenuW(", """
#include <mutex>
static std::recursive_mutex* native_lock(CRITICAL_SECTION* section) {
    return static_cast<std::recursive_mutex*>(section->DebugInfo);
}
void InitializeCriticalSection(CRITICAL_SECTION* section) { section->DebugInfo = new std::recursive_mutex; }
void EnterCriticalSection(CRITICAL_SECTION* section) { native_lock(section)->lock(); }
BOOL TryEnterCriticalSection(CRITICAL_SECTION* section) { return native_lock(section)->try_lock(); }
void LeaveCriticalSection(CRITICAL_SECTION* section) { native_lock(section)->unlock(); }
void DeleteCriticalSection(CRITICAL_SECTION* section) { delete native_lock(section); section->DebugInfo = nullptr; }

""")
    cut(name, "    pthread_t id = pthread_self();", "\n}", "    return static_cast<DWORD>(syscall(SYS_gettid));")
    put(name, "#include <sys/syscall.h>\n" + get(name))
    name = "mbnet/websocket/WebSocketChannelCurl.cpp"
    cut(name, "    DebugBreak();\n    //     if (common::LiveIdDetect", "\n}",
        "    return m_handle ? m_handle->bufferedAmount() : 0;")
    put(name, "#include <windows.h>\n" + get(name))
    # MiniBlink uses in-process Mojo remotes. Unlike Chromium, it omits
    # Perfetto, so skip just the tracing methods of data-only bindings.
    for module in ("web_memory", "v8_contexts"):
        prefix = "gen/components/performance_manager/public/mojom/" + module
        file = prefix + ".mojom-blink.cc"
        code = re.sub(r"(void \w+::WriteIntoTrace\(perfetto::TracedValue \w+\) const\s*\{).*?(\n\})",
                      r"\1\n#if BUILDFLAG(MOJO_TRACE_ENABLED)\n#error Review tracing configuration\n#endif\2", get(file), flags=re.S)
        put(file, code)
        file = prefix + ".mojom-shared.cc"
        put(file, re.sub(r"namespace perfetto \{.*?\} // namespace perfetto", "", get(file), flags=re.S))

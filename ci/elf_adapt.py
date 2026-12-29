"""Port the fork's platform branches in the disposable Actions source tree."""
from pathlib import Path
import re


def adapt(root):
    def get(name):
        return (root / name).read_bytes().decode("latin1").replace("\r\n", "\n")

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

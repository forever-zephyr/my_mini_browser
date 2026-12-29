# My Mini Browser

Windows x64 已从源码将 MiniBlink 132 直接链接进 Win32 浏览器原型。当前只供开发验证，请勿用于日常上网、登录或处理敏感信息。所有编译、链接和运行测试都在 [GitHub Actions](https://github.com/forever-zephyr/my_mini_browser/actions) 执行。本地的 `ref/` 保存上游参考树，不提交到本仓库。

## Windows 原型

`windows/main.cpp` 使用 Win32 控件和 MiniBlink 子窗口。标题显示版本，工具栏依次提供后退、前进、刷新、主页和前往。按 `Ctrl+L` 聚焦地址栏，输入完整 HTTP 或 HTTPS 网址并回车。省略协议时默认使用 HTTPS。`core/browser.hpp` 负责版本和输入处理。地址栏的协议限制仅对用户输入生效，不能替代网页隔离。

仅在 GitHub Actions 内使用 `MyMiniBrowser.exe --check` 进行窗口自检。自检不访问网络，检查原生子窗口、地址栏、JavaScript 和标题回调。正式发布前还需完成网络与证书回归、进程隔离评估、依赖更新和完整许可复核。配置同步和导入导出尚未实现。

## 上游版本

| 来源 | 固定提交 | 用途 |
| --- | --- | --- |
| [weolar/miniblink49](https://github.com/weolar/miniblink49/tree/60e9e0e3d2d2bec8e4625dd1252d9e5ec1125ad7) | `60e9e0e3` | 旧 Win32 工程的网络和媒体依赖验证 |
| [weolar/miniblink132](https://github.com/weolar/miniblink132/tree/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6) | `191f82c3` | 主要候选内核，先验证 Windows x64 |
| [unicode-org/icu](https://github.com/unicode-org/icu/tree/c205e7ee49a7086a28b9c275fcfdac9ca3dc815d) | `c205e7ee` | 补齐 132 缺少的 ICU 71.1 数据源 |
| [Chromium 132.0.6834.111](https://github.com/chromium/chromium/tree/c252d6a429e2ccfd21d062e643983b145e8bf0a7) | `c252d6a4` | 平台编译检查所需的 JNI Zero 头文件、Mojo 解析器、C++ 模板和缺失的接口定义 |

## 怎样核对源码构建

打开 Actions，选择下表中的工作流。手动执行时选择 `main` 分支。日志显示每一步的返回码。临时产物保留 2 到 7 天，仅用于开发验证，不能作为生产版依赖发布。

| 工作流 | 验证内容 | 核对重点 |
| --- | --- | --- |
| [Source dependencies](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/source.yml) | 49 的 curl、BoringSSL、zlib、MinGW FFmpeg，132 的 HarfBuzz、YY-Thunks 及工程清单 | 检查 `imports.txt`、`inputs.json` 和 Windows 运行结果 |
| [FFmpeg MSVC static](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/native-media.yml) | 49 的 Windows 原生静态媒体库和消费端补丁 | 检查 `mb49-static.diff`、目标文件指令及运行结果 |
| [MiniBlink 132 source probes](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/engine.yml) | 编译 Blink HTML 解析、文本、嵌入接口、渲染线程及 V8 工具的八个源文件 | 只验证编译，未链接浏览器 |
| [ICU source data](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/icu.yml) | 使用 Unicode 项目源码生成小端资源包 | 检查 `entries.txt`、`SHA256SUMS`，记录本次运行 ID |
| [V8 snapshot from MiniBlink 132](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/snapshot.yml) | 从 132 的 V8 源码编译 mksnapshot，生成快照和内嵌机器码 | 使用新资源独立执行 JavaScript 和中文数字格式化 |
| [MiniBlink 132 static kernel](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/kernel.yml) | 直接静态链接其余内核源码与离线页面验证程序 | 检查导入表、DOM 计算的页面标题及进程退出码 |
| [Linux and Android source inputs](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/ports.yml) | 在 Linux 静态链接并运行共享逻辑测试，使用 NDK 交叉链接 Android arm64，分别生成图形句柄绑定并编译内核入口 | `inventory.json` 记录旧清单字面路径，`port-builds.json` 记录各编译单元的完整命令、返回码和诊断 |

### 在 GitHub Actions 从头构建 Windows x64

1. 在 `main` 运行 `Source dependencies` 和 `ICU source data`，分别记下运行页面 URL 末尾的数字。前者提供从源码编译的 YY-Thunks，后者提供 ICU 数据。`full` 是默认完整配置。`compact` 保留英文、中文和香港繁体数字规则依赖的粤语，去掉音译和字符名称数据，其他语言可能回退到默认格式。
2. 运行 `V8 snapshot from MiniBlink 132`，填写 `icu_run`，留空 `parts_run`。12 组编译完成后，生成器构建 V8 启动数据。验证程序在独立目录运行，目录中没有外置的 ICU 文件和快照。
3. 运行 `MiniBlink 132 static kernel`，依次填写 `snapshot_run`、`icu_run`、`deps_run`，留空 `kernel_run`。V8 和内核必须使用同一份 ICU 数据。仅在排查链接问题时填写可选的分片运行 ID。运行产物到期后请重新构建。
4. 核对 `link` 日志。离线测试通过 `mbLoadHtmlWithBaseUrl` 载入 HTML，脚本读出 DOM 中的 7 并乘以 6。程序必须收到 `Blink-42` 标题并正常退出。此测试不访问外部网站，也不能说明线上浏览安全。
5. GUI 单独编译并自检。超过 20 MiB 时使用校验过 SHA-256 的 UPX 5.3.1 压缩，并在新目录中再次运行 GUI。UPX 只作为构建工具。只有两次运行和压缩完整性检查都通过时才上传短期构建产物。

如需单独修复某个内核分片，可用 `kernel_run` 指定原运行、`repair` 指定 0 到 19 之间的分片号。留空 `repaired_run` 重新编译该分片，填写该字段则从指定的内核工作流取已修复的分片。更改公共头文件、依赖版本或全局宏后应更新缓存版本，重新运行所有分片。当前视图实现在第 17 号分片，链接阶段会检查该分片是否含有收紧默认权限的修订标记。

### 已有验证记录

- [网络、字体、兼容层、MinGW 媒体库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52453481942)和 [MSVC 静态媒体库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52454738867)均通过各自的消费端测试。
- [ICU 71.1 数据](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52453481981)由源码生成。完整数据包为 30,418,768 字节。要缩减体积，应在数据构建阶段裁剪并重新测试所支持的语言。
- [V8 13.2.1010152](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52457254243/job/162277928990)已输出 `JavaScript and zh-CN Intl: OK`。本次验证程序直接导入的 DLL 为 KERNEL32、WINMM、ADVAPI32、dbghelp。生成器与运行时分别链接不同的初始化对象，验证程序只使用本次生成的资源。
- [渲染线程等八个编译单元](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52456820368)已通过，渲染线程使用新生成的快照长度。
- [完整内核离线检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52462361965/job/162294070687)使用完整 ICU，程序为 88,370,176 字节。改用 [精简数据](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52460453546)后资源降至 12,425,296 字节。[重新编译的 20 组内核源码和离线检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52463171756)通过，页面测试程序为 70,376,448 字节。
- [Win32 原型](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52465800194/job/162305386236)使用[带标志页检查的 V8 源码构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52465523458)。GUI 从 70,391,808 字节压至 27,947,520 字节。UPX 解压后的 V8 标志数据页带执行权限，`windows/v8-memory.cpp` 在启动前移除这些数据页的执行权限，启动后确认 V8 已将其冻结为只读。此检查只覆盖标志数据页。
- [更新后的 Windows 开发构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52471559990/job/162325080798)对应提交 `4481d5f`，以 `52463171756` 为基础重新编译第 17 号分片。通过 `ci/view_defaults.py` 关闭本地文件页面的宽松访问选项、脚本剪贴板访问、DOM 粘贴和脚本关闭窗口的默认许可。重新链接后离线测试通过，尚未单独验证权限行为。压缩后的程序为 27,948,032 字节。[开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52471559990/artifacts/18122654252)保留到北京时间 2027-01-05 15:21，ZIP 的 SHA-256 为 `78e7a078780f31c91d5fd6052ad94dcffe1e839d699842f86d19508801492549`。没有正式 Release。

### Linux 与 Android

[远程核对记录](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52464528915/job/162301196008)显示共享 C++ 测试在 Linux 静态运行通过，Android arm64 已交叉链接，尚未在设备运行。两个平台均未完成浏览器内核移植。

[首次编译入口](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52467402727)暴露了上游固定关闭 Ozone、Android 继承 Linux 参数和缺少 JNI Zero 头文件等问题。现在按目标分别设置平台宏，从 `ui/gfx/mojom/native_handle_types.mojom` 生成 Linux 原生像素缓冲区或 Android 硬件缓冲区绑定。生成工具为 Python 3.11、PLY、Jinja2 和 MarkupSafe，仅在 Actions 上运行，不链接进应用。生成目录独立，Windows 构建不受影响。

[平台入口检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52469975466/job/162319011077)已在两个目标上编译通过 V8 POSIX 平台文件、图形句柄共享绑定、`mb.cpp`、`RenderThreadImpl.cpp` 和 `ThreadCall.cpp`。Android 使用 223 个 IDL 源文件解析依赖并重新生成帧调度和资源加载回调。无界面模式保留原有 RunLoop，GTK 的初始化、调试窗口和定时器仅在显式选择 GTK 时编译。

[最新的双端编译结果](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52471548632/job/162324183569)在上面五项基础上加入 `MbWebview.cpp`、`OffscreenDisplayClient.cpp` 和 `software_output_device_winlinux.cc`，Linux x64 和 Android arm64 各八项通过。无窗口路径将 Skia 位图和裁剪后的更新区域交给 `mbOnPaintBitUpdated` 回调。回调返回后不能保留位图裸指针。此检查只执行各源文件的编译，未链接内核，也没有验证像素输出或 Android 设备运行。仓库中尚无可用的 Linux CLI 或 APK。

移植时需要保留 MiniBlink 的进程内绘制扩展。上游 [LayeredWindowUpdater 接口定义](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/services/viz/privileged/mojom/compositing/layered_window_updater.mojom) 只声明共享内存和不带区域的绘制方法。[修改后的 C++ 头文件](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/gen/services/viz/privileged/mojom/compositing/layered_window_updater.mojom.h) 还传递位图、锁、透明度和损坏区域。直接重新生成全部绑定会丢失这些扩展。当前保留可审阅的上游 C++ 实现，后续需要把本进程的位图回调与跨进程接口分开，验证画面、缩放、输入和缓冲区生命周期。

132 的 `fastmake/buildcfg` 指向早期 mb108 目录和 GTK 动态库。Blink 清单 3,713 条字面源路径中有 468 条不匹配，V8 生成清单 571 条中有 472 条不匹配。旧路径可能已改名或移动。需要重新建立目标源码清单，编译各自的 V8 生成工具，生成目标快照和嵌入代码，改掉渲染线程中固定的快照长度。Android 还需要独立的 NDK 平台适配层。不能将 Windows 内嵌代码用于其他 ABI，也不能把 Linux arm64 快照直接算作 Android 构建。

## 依赖取舍

- 49 的 `base/WindowsVersion.cpp` 在 32 位构建中硬编码了 `libcurl_a.lib`。网络测试使用 `build/libcurl`、`node/openssl` 和 `build/zlib` 的源码工程。名为 openssl 的工程实际报告 BoringSSL。旧版 curl 7.61.1、zlib 1.2.11 和 2016 年的 FFmpeg 只用于兼容性验证，未经更新和审查不能处理不受信任的网页。
- 49 的 `orig_chrome/content/OrigChromeMgr.cpp` 同时引用 FFmpeg 导入库和动态加载路径。静态方案需要移除这两处，并重新链接消费端。MinGW 与 MSVC 的产物分开验证，不交叉替换。上游 FFmpeg 使用 LGPL，静态分发前须准备许可、对应源码和可重新链接的对象。
- 49 的 `Debug|Win32` 显式引用 `InjectTool.lib`。参考树中只发现同名头文件和二进制，未找到实现。项目不使用该功能。CI 补丁移除该引用和 `/FORCE:UNRESOLVED`，不允许链接器忽略未解析符号。
- 132 的 `maindll` 将 16 个源码工程的输出和两个预编译 YY-Thunks 对象混合链接。兼容层任务固定 [YY-Thunks](https://github.com/Chuyu-Team/YY-Thunks/tree/6214e558dcbd9f21c78b51e45787d290701aa4b8)、[LibMaker](https://github.com/Chuyu-Team/LibMaker/tree/a5c5d1966c515c3b0b6bed7ec79b687e7adad26b) 和 [CppHelper](https://github.com/Chuyu-Team/CppHelper/tree/1c5b169b7ad7823e81481b208119014418817e8a) 的源码，按新版构建方式将弱符号合入同一对象。三者为 MIT 许可。该对象已用于内核静态链接。
- 132 的网络路径使用上游随附的 curl 8.5.0-DEV 和 OpenSSL 3.0.13+quic 源码。`ci/kernel.py` 在构建副本中恢复证书链与主机名检查、请求 Windows 根证书库，限制重定向协议。旧版依赖仍需更新。
- 132 的 V8 快照、嵌入机器码和 ICU 数据藏在 C++ 或汇编文件中。引擎验证排除这些文件。V8 构建仍使用仓库中可审阅的 Torque 生成 C++ 和头文件。ICU 采用标准 71.1 资源集，体积及内容与上游裁剪版有差异。
- 目标是从源码构建应用依赖。系统编译器、操作系统 SDK 和 Windows 系统 API 仍然需要。Windows GUI 和 Android 应用仍要调用对应平台的系统库。

后续能力和验收条件见 [features.md](features.md)。

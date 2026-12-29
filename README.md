# My Mini Browser

Windows x64 原生浏览器和 Linux x64 静态 CLI 已从源码链接 MiniBlink 132，支持脚本和 HTTP(S) 页面。Android arm64 已从源码生成开发 APK，NDK 静态程序通过 ARM64 运行器的页面和网络验证。当前只供开发验证，请勿用于日常上网、登录或处理敏感信息。所有编译、链接和运行测试都在 [GitHub Actions](https://github.com/forever-zephyr/my_mini_browser/actions) 执行。本地的 `ref/` 保存上游参考树，不提交到本仓库。

## 0.1.0-dev 开发包

下表是已通过公开网页回归的开发构建。登录 GitHub 后可下载，ZIP 校验值对应 Actions 提供的压缩包。链接预计在北京时间 2027-01-05 22:48 至 22:57 到期。开发包仍在同一进程中运行多个网页，尚未完成渲染进程隔离、依赖升级和许可复核。

| 平台与构建 | 获取及启动 | ZIP SHA-256 |
| --- | --- | --- |
| [Windows x64 · 4ffcd42](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52545927955) | [下载 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52545927955/artifacts/18154068432)，运行 `MyMiniBrowser.exe` | `7c9b5428a1195c210353be0aa4317c7b54e9a337c7dbef5b415d4b1ac1fadd9c` |
| [Linux x64 · 108d1d2](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52544199099) | [下载 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52544199099/artifacts/18154866543)，解压后执行 `chmod +x mmb` 和 `./mmb --version` | `f0af39f85d3693495ece164153806f19839e0afacde0d452afea5997d0a06946` |
| [Android arm64 · 108d1d2](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52544221093) | [下载 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52544221093/artifacts/18154936177)，解压得到 `MiniBrowser-dev.apk`，最低 Android 8.0 | `3c222d0ff294d475d0f37c929b45ddabc61f38ca525582bb95d179759a4ae5e6` |

Windows 使用已从源码生成的内核分片重链，UPX 后为 27,972,096 字节。Linux 和 Android 各完成 20 个分片的全量构建。Android 开发包按次签名，升级前请导出要保留的配置。上述 APK 的 SHA-256 为 `b4ebd51dd5ea86321fab2d40712dae2cde2e59c1955d643b73d27548391fafad`。

### 早期开发包，仅用于追溯

| 平台 | 获取及启动 | 已验证范围 |
| --- | --- | --- |
| Windows x64 | [开发 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52508253270/artifacts/18139805755)，解压运行 `MyMiniBrowser.exe` | Win32 窗口、脚本、HTTP(S)、证书拒绝、配置、WebDAV、UPX |
| Linux x64 | [开发 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52510738891/artifacts/18140059102)，解压后 `chmod +x mmb` 和 `./mmb --version` | 纯静态 ELF、脚本标题与正文、HTTP(S)、证书拒绝、配置、WebDAV、UPX |
| Android arm64 | [开发 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52512730515/artifacts/18141711487)，解压得到 `MiniBrowser-dev.apk`，最低 Android 8.0 | Java 与 JNI 构建、系统库依赖、APK 签名和对齐、独立 NDK 页面与网络测试 |

下载 Actions 产物需登录 GitHub，有效期为七天。开发签名每次构建都会变化，无法覆盖另一签名的开发包。需要保留设置时请先导出配置。macOS 暂留宿主目录。

## Windows 原型

`windows/main.cpp` 使用 Win32 控件和 MiniBlink 子窗口。标题显示版本，工具栏依次提供后退、前进、刷新、主页和前往。按 `Ctrl+L` 聚焦地址栏，输入完整 HTTP 或 HTTPS 网址并回车。省略协议时默认使用 HTTPS。`core/browser.hpp` 负责版本和输入处理。地址栏的协议限制仅对用户输入生效，不能替代网页隔离。

仅在 GitHub Actions 内使用 `MyMiniBrowser.exe --check` 进行窗口自检。自检不访问网络，检查原生子窗口、地址栏、JavaScript 和标题回调。正式发布前还需扩大网站兼容性测试、评估进程隔离、更新依赖和完成许可复核。点击地址栏右侧的更多菜单，可添加或清空书签、修改主页和缩放、导入导出配置及同步。配置位于 `%LOCALAPPDATA%\MyMiniBrowser\settings.mmb`。启动前通过环境变量 `MMB_DAV_URL` 设置 HTTPS 文件地址，可选 `MMB_DAV_USER` 和 `MMB_DAV_PASSWORD`。同步在后台执行，下载前会提示确认。

## 多标签和附件

Windows 的 `Ctrl+T` 新建标签，`Ctrl+Tab` 切换，`Ctrl+W` 关闭当前标签，最多打开 8 个。Android 点击底栏的标签数量可新建、选择或关闭标签，最多打开 4 个。两端都会保留最后一个标签。每个标签有独立的页面、脚本状态和导航记录，所有标签共用主页、书签、缩放和本次进程内的最近访问列表。关闭应用后不恢复标签。

`core/attachment.hpp` 接收浏览内核识别为附件的 HTTP(S) 主文档响应，只接受状态码 200。每次接收一个附件，最多在内存中收取 16 MiB 的文件数据。服务器未提供长度时，超过上限会丢弃数据，网络请求可能继续到响应结束。客户端忽略服务器给出的文件名，不自动打开文件。Windows 询问是否保存，Android 通过系统文件选择器指定位置，Linux 需要显式传入 `--download`。Windows 和 Linux 均不覆盖已存在的文件。

[Android 14 模拟器回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52545201740)通过系统选择器保存附件，逐字节验证了 131,072 字节。切回第一页后，点击计数从 49 继续到 50，关闭第一页后第二页的表单仍能获得焦点。Windows 在压缩前后检查双标签切换、关闭及保留页脚本。[Windows 界面回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52549128249)在临时配置目录启动压缩后的程序，从地址栏请求两次附件，第一次取消保存，第二次在原生窗口输入中文文件名，核对实际保存的 131,072 字节和正常退出。

## 上游版本

| 来源 | 固定提交 | 用途 |
| --- | --- | --- |
| [weolar/miniblink49](https://github.com/weolar/miniblink49/tree/60e9e0e3d2d2bec8e4625dd1252d9e5ec1125ad7) | `60e9e0e3` | 旧 Win32 工程的网络和媒体依赖验证 |
| [weolar/miniblink132](https://github.com/weolar/miniblink132/tree/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6) | `191f82c3` | 主要候选内核，先验证 Windows x64 |
| [unicode-org/icu](https://github.com/unicode-org/icu/tree/c205e7ee49a7086a28b9c275fcfdac9ca3dc815d) | `c205e7ee` | 补齐 ICU 71.1 数据源，ELF 平台使用同版本的标准互斥锁实现 |
| [FreeType 2.15.0](https://github.com/freetype/freetype/tree/37515cf56ba3349656049edbed89ffc6f6466f2d) | `37515cf5` | ELF 字体静态库，使用 [FreeType Project License](https://github.com/freetype/freetype/blob/37515cf56ba3349656049edbed89ffc6f6466f2d/docs/FTL.TXT) |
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
| [MiniBlink V8 for ELF](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/elf-v8.yml) | 分别编译 Linux 和 Android 的 V8，生成启动资源，合并为静态库并运行独立消费端 | `members.tsv` 对应源码和对象，`runtime.sha256` 校验库和清单，`SHA256SUMS` 校验生成资源 |
| [Linux and Android source inputs](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/ports.yml) | 编译平台入口、HTML 解析、软件绘制、字体和消息循环，静态链接独立检查程序 | `inventory.json` 记录旧路径，`manifest-*.json` 记录候选源码和平台替换，`port-builds.json` 记录各编译单元的命令、返回码和诊断 |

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

在 GitHub Actions 中从头构建时，先运行 **ICU source data**（选择 compact）和 **Static network from source**。将 ICU 运行号传给 **MiniBlink V8 for ELF** 的 `icu_run`，选择 `linux` 或 `android`，首次构建留空三个分片修复参数。随后运行 **Linux and Android source inputs**，`kernel` 选同一目标，`v8` 填该平台 V8 的运行号，`network` 填网络库运行号。所有中间静态库都来自本项目的 Actions 源码构建。构建缓存会比对编译器、参数、源文件和依赖头的摘要。


#### 从源码重建 V8

1. 在 `main` 执行 `ICU source data` 并记录运行 ID。本次使用[精简包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52460453546)。
2. 在 `MiniBlink V8 for ELF` 分别选择 `linux`、`android`，填写 `icu_run`，首次构建留空其余参数。每端分成 12 组。链接重试时可填 `parts_run` 复用本仓库同目标分片。单个分片失败时追加 `repair`，取值 0 到 11。再次链接可填 `repaired_run` 指定补建任务。公共头或全局编译配置更改后需更新缓存版本并重建全部分片。
3. GitHub x64 或 ARM64 运行器执行对应架构的 `mksnapshot`。Android 使用 NDK API 26 编译，生成器以 `--no-short-builtin-calls` 避免临时内置代码重映射后在退出时发生地址检查错误。静态库消费端使用 V8 默认设置。
4. `ci/elf_archive.py` 排除生成器的堆初始化、空快照和空机器码对象，加入目标反序列化实现、汇编、快照及 ICU。验证程序只链接该库和工具链运行库，检查 ELF 架构及动态依赖，在没有外部资源文件的目录运行脚本。Linux 额外静态链接工具链的 `libatomic`。宿主渲染线程通过 `MiniV8SnapshotSize` 取得快照实际长度。

| 目标及运行日志 | 临时开发包 | 库成员 | 解压后 `libminiv8.a` 的 SHA-256 |
| --- | --- | ---: | --- |
| [Linux x64](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52489036348/job/162382848136) | [下载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52489036348/artifacts/18131780230) | 1,977 | `9aeb84ec458507c30e7155920bf9c00984c51025e5d7867fbf3d1ed20eb5fff7` |
| [Android arm64](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52489050919/job/162383006518) | [下载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52489050919/artifacts/18131885070) | 1,981 | `4f380a5bae0ba809e621dc45cd167d035786a3edc0a96bbca79adc20304344cb` |

两端均输出 `V8 13.2.1010152 - JavaScript and zh-CN Intl: OK`。开发包约于北京时间 2027-01-01 17:15 到期。Linux 的[编译分片](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52486274410)在首次链接时缺原子运行库。Android 的[初始分片](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52486288815)遭遇下载超时，已[补建第 1 号分片](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52488132430)。最终链接和运行记录见表格。Android 静态 ELF 在 GitHub ARM64 Linux 主机执行，未验证系统框架、APK 或 Android 设备。

#### 宿主与页面渲染

[首次编译入口](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52467402727)暴露了上游固定关闭 Ozone、Android 继承 Linux 参数和缺少 JNI Zero 头文件等问题。现在按目标分别设置平台宏，从 `ui/gfx/mojom/native_handle_types.mojom` 生成 Linux 原生像素缓冲区或 Android 硬件缓冲区绑定。生成工具为 Python 3.11、PLY、Jinja2 和 MarkupSafe，仅在 Actions 上运行，不链接进应用。生成目录独立，Windows 构建不受影响。

[平台入口检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52469975466/job/162319011077)已在两个目标上编译通过 V8 POSIX 平台文件、图形句柄共享绑定、`mb.cpp`、`RenderThreadImpl.cpp` 和 `ThreadCall.cpp`。Android 使用 223 个 IDL 源文件解析依赖并重新生成帧调度和资源加载回调。无界面模式保留原有 RunLoop，GTK 的初始化、调试窗口和定时器仅在显式选择 GTK 时编译。

[早期双端检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52471548632/job/162324183569)曾各编译八个文件。[扩展检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52489700205/job/162384461633)各编译 26 个文件，加入 HTML 分词与解析、目标布局主题、Viz 合成、平台事件、Mojo 绑定、字体缓存、Skia FreeType 后端及 epoll。该次 Linux 字形渲染通过，后续 ARM 作业发现静态程序的线程局部存储对齐不足。

`core/frame.hpp` 在画布锁内复制 32 位像素，最多保留一个待发送帧，单帧上限 64 MiB。后续更新合并裁剪区域，尺寸变化时替换整帧。`ci/offscreen_draw.inc` 将视图编号和拥有像素的对象交给 UI 线程，解除注册表锁后调用 `mbOnPaintBitUpdated`。回调返回后不能继续持有像素指针。此处的组件测试不能证明整个浏览器已经正确输出页面。

[双端组件检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52490729522)已通过。Android 的独立静态测试程序将线程局部存储按 64 字节对齐，`readelf` 显示 TLS 对齐为 `0x40`。两个目标均在各自架构上验证了地址处理、位图复制、裁剪、更新合并和尺寸变化。FreeType 读取运行器上的 DejaVu Sans 并将字母 A 渲染为 22 × 23 像素，两个目标的灰度值之和均为 41,755。该结果覆盖这一份字体和字形。

[视图生命周期回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52491106819)在提交 `71c348c` 上通过。`ci/elf_registry.py` 把上游 `LiveIdDetect.cpp` 对 Win32 临界区的依赖替换为 C++ 可递归互斥锁。测试程序静态链接这份实现，检验跨线程注销视图、同地址重新注册和拒绝旧编号。该次运行还提供[双端 FreeType 库及检查程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52491106819/artifacts/18131668582)和[编译清单与诊断](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52491106819/artifacts/18131778733)。

移植时需要保留 MiniBlink 的进程内绘制扩展。上游 [LayeredWindowUpdater 接口定义](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/services/viz/privileged/mojom/compositing/layered_window_updater.mojom) 只声明共享内存和不带区域的绘制方法。[修改后的 C++ 头文件](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/gen/services/viz/privileged/mojom/compositing/layered_window_updater.mojom.h) 还传递位图、锁、透明度和损坏区域。直接重新生成全部绑定会丢失这些扩展。当前保留可审阅的上游 C++ 实现，后续需要把本进程的位图回调与跨进程接口分开，验证画面、缩放、输入和缓冲区生命周期。

132 的 `fastmake/buildcfg` 指向早期 mb108 目录和 GTK 动态库。Blink 清单 3,713 条字面路径中有 468 条不匹配，V8 生成清单 571 条中有 472 条不匹配。`ci/elf_manifest.py` 改从 132 工程提取候选路径，按目标替换部分实现。Linux 解析到 7,461 个文件，Android 解析到 7,445 个文件。这些数字只统计路径。完整编译改用离屏绘制、POSIX 事件与输入实现，独立构建网络和加密库。

## 依赖取舍
主要组件的许可证依据、构建输入清单和分发前检查见 [DEPENDENCIES.md](DEPENDENCIES.md)。

- ELF 构建从 FreeType 源码生成静态库，禁用外部压缩和整形依赖。测试以运行器中的 DejaVu Sans 为输入，字体文件不打包。字体产物附带 `FTL.TXT`。Portions of this software are copyright © 2026 The FreeType Project (www.freetype.org). All rights reserved.

- 49 的 `base/WindowsVersion.cpp` 在 32 位构建中硬编码了 `libcurl_a.lib`。网络测试使用 `build/libcurl`、`node/openssl` 和 `build/zlib` 的源码工程。名为 openssl 的工程实际报告 BoringSSL。旧版 curl 7.61.1、zlib 1.2.11 和 2016 年的 FFmpeg 只用于兼容性验证，未经更新和审查不能处理不受信任的网页。
- 49 的 `orig_chrome/content/OrigChromeMgr.cpp` 同时引用 FFmpeg 导入库和动态加载路径。静态方案需要移除这两处，并重新链接消费端。MinGW 与 MSVC 的产物分开验证，不交叉替换。上游 FFmpeg 使用 LGPL，静态分发前须准备许可、对应源码和可重新链接的对象。
- 49 的 `Debug|Win32` 显式引用 `InjectTool.lib`。参考树中只发现同名头文件和二进制，未找到实现。项目不使用该功能。CI 补丁移除该引用和 `/FORCE:UNRESOLVED`，不允许链接器忽略未解析符号。
- 132 的 `maindll` 将 16 个源码工程的输出和两个预编译 YY-Thunks 对象混合链接。兼容层任务固定 [YY-Thunks](https://github.com/Chuyu-Team/YY-Thunks/tree/6214e558dcbd9f21c78b51e45787d290701aa4b8)、[LibMaker](https://github.com/Chuyu-Team/LibMaker/tree/a5c5d1966c515c3b0b6bed7ec79b687e7adad26b) 和 [CppHelper](https://github.com/Chuyu-Team/CppHelper/tree/1c5b169b7ad7823e81481b208119014418817e8a) 的源码，按新版构建方式将弱符号合入同一对象。三者为 MIT 许可。该对象已用于内核静态链接。
- 132 的网络路径使用上游随附的 curl 8.5.0-DEV 和 OpenSSL 3.0.13+quic 源码。`ci/kernel.py` 在构建副本中恢复证书链与主机名检查、请求 Windows 根证书库，限制重定向协议。旧版依赖仍需更新。
- 132 的 V8 快照、嵌入机器码和 ICU 数据藏在 C++ 或汇编文件中。引擎验证排除这些文件。V8 构建仍使用仓库中可审阅的 Torque 生成 C++ 和头文件。ICU 采用标准 71.1 资源集，体积及内容与上游裁剪版有差异。
- 目标是从源码构建应用依赖。系统编译器、操作系统 SDK 和 Windows 系统 API 仍然需要。Windows GUI 和 Android 应用仍要调用对应平台的系统库。

后续能力和验收条件见 [features.md](features.md)。

## 配置与同步

`core/profile.cpp` 读写 UTF-8 文本，示例如下。

```text
MMB/1
home=https://example.org/
zoom=100
bookmark=https://example.org/docs
```

主页留空表示内置页，缩放为 50 到 300 的整数百分比，最多 256 个去重书签。导入先完整解析，再将同目录临时文件原子替换到目标路径。上限为 256 KiB。导出文件只含上面这些设置。网址可能含个人信息，分享前请检查。

`core/webdav.cpp` 使用 HTTPS 文件 URL 和可选的 Basic 认证，不跟随重定向。下载会替换本地配置，建议先导出。上传首次只允许创建，此后使用上次同步的强 ETag 比较版本。冲突时保留本地文件，须先备份本地修改并下载远端版本。服务器若不提供强 ETag，已有文件只可下载。旁边的 `.dav` 文件记录 URL 和版本标记，凭据由调用方运行时传入。

在 Actions 运行 **Static network from source**，再将成功的运行号传给 **Static settings and HTTPS WebDAV** 的 `network_run`。网络构建固定 [OpenSSL 3.5.10](https://github.com/openssl/openssl/tree/938b2b47eb2a7c2d12fd0f23aa14b560249883ca)（Apache 2.0）和 [curl 8.24.0](https://github.com/curl/curl/tree/e84766b621302deca6061aa5687a24e73bfaabbe)（curl 许可），产物附带许可。测试服务仅在运行器回环地址监听，用临时证书、文件和两份客户端配置验证读写、版本冲突和拒绝错误响应。[源码构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52497622980)和[两端静态验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52499446539)均已通过，尚未验证具体第三方 WebDAV 服务。

[加入设置的 Windows 开发构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52501289325)使用提交 `56b72c7`。共享配置和 HTTPS 测试通过，窗口检查包括保存、重新载入缩放和离线 DOM 标题。GUI 从 70,450,176 字节压至 27,972,096 字节。[临时 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52501289325/artifacts/18136891322) 保留到北京时间 2027-01-05 18:32，SHA-256 为 `786b3c447124d5a78cd743b708c7d6b4f9ea61db54869b4f0709aabf10d9a488`。尚未验证公网导航。

### 同步兼容性

两个独立的 Linux 配置目录已在 [Apache mod_dav_fs 验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52533841947)中通过 HTTPS 和 Basic 认证完成创建、拉取、更新、拒绝过期写入和重新拉取。Apache 在文件刚修改时可能暂时返回弱 ETag。客户端等待 1.1 秒后只重读一次，只有文件内容完全相同且取得强 ETag 时才保存可用于覆盖的版本。持续返回弱 ETag 时无法安全覆盖。自建 HTTPS 测试还覆盖了证书拒绝和读取期间内容变化。

## Linux CLI 开发入口

`linux/command.cpp` 解析参数，读取本地配置并执行同步。默认路径是 `$XDG_CONFIG_HOME/my-mini-browser/settings.mmb`，未定义时使用 `$HOME/.config/my-mini-browser/settings.mmb`。`linux/main.cpp` 用离屏 MiniBlink 获取主文档的正文或标题，页面输出到 stdout，带时间戳的日志输出到 stderr。解压开发包后先执行 `chmod +x mmb`。正文模式优先读取 innerText，布局尚未就绪时遍历可见文本节点。

```sh
mmb --version
mmb --verison
mmb -h
mmb example.org
mmb --timeout 20 --wait-ms 1500 --title example.org
mmb --timeout 60 --download ./report.bin "$ATTACHMENT_URL"
mmb --home example.org --zoom 115 --bookmark example.org/docs --export settings.mmb
mmb -d -color --title --timeout 45 --open-home
mmb --import settings.mmb --list
mmb --push
mmb --pull
```

下载示例中的 `ATTACHMENT_URL` 需指向实际返回附件的 HTTP(S) 地址。如果响应为普通网页或目标文件已存在，命令会报错退出。[Linux 下载回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52547444520)逐字节核对了正好 16 MiB 的文件。已知或未知总长度时超出上限、响应提前结束、HTTP 503 四种情况均会报错，未留下目标文件或临时文件。

WebDAV 环境变量与 Windows 相同。证书路径可用 `MMB_CA_FILE` 指定。详细日志开关 `-d`、`-debug`、`--debug`、`-v` 互为别名。只有指定 `-color` 且标准错误连接到支持颜色的终端时才启用颜色。`NO_COLOR` 可禁止着色。

动态页面可以用 `--wait-ms` 在主文档就绪后等待脚本更新。默认 0 毫秒，最多 60000 毫秒，且必须小于 `--timeout` 的总时限。发生新导航时丢弃旧文档的提取结果。固定等待不保证所有后台请求都已结束。[页面回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52533247426)使用回环服务器验证 302 跳转、外部 CSS、PNG 解码、延迟脚本和中文输出，压缩后重复执行。

### ELF 增量验证

`ports.yml` 的完整编译接收 `kernel`、`v8` 和 `network`，生成 20 个静态分片和源码清单。`relink.yml` 分别固定 Linux `53d2b8a` 和 Android `d7e1fd5` 对应的运行号，适合短期修复单个实现文件。它按归档目录删除受影响的旧对象，重新编译失败或修改的文件，保留原始诊断。修改公共头、ABI、工具链或依赖后必须重新全量编译。旧产物到期后需更新基准。Linux 在页面检查通过后验证命令行及回环 HTTP，超过 20 MiB 时压缩后重测。

### 真实导航验证

[Windows 构建 52503116664](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52503116664) 已在压缩前后通过本机 HTTP 服务加载页面，执行网页脚本并从标题确认结果。该历史构建仍含上游调试接口，请勿用于外部网页。后续源码移除了网页和 Worker 的 `mbConsoleLog` 调试入口，导航测试会在发现该入口时失败。Linux 参数与配置验证已通过 [52503101307](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52503101307)，完整页面验证见下文。

Android 的独立应用不提供 Chrome 的 Java 服务。首轮完整编译 [52502659391](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52502659391) 有 59 个文件未通过。后续完整构建使用与 Linux 一致的 Chromium 离屏接口和 epoll，NDK 仍面向 Android API 26、ARM64、Bionic 及 Android V8。测试运行器可用 `MMB_FONT_DIR` 指定字体，设备默认读取 `/system/fonts`。独立平台探针继续检查上游的 Android 专用接口。

### 网页兼容性验证

三端用 `tests/navigation.py` 验证可信 HTTPS 下的 gzip、deflate 和 Brotli 响应以及不受信任证书的拒绝行为。Linux 与 Android 的 curl 分别从源码静态链接 zlib 和 Brotli，独立前缀避免与内核其他版本混用。网络库来源见 [DEPENDENCIES.md](DEPENDENCIES.md)。诊断开关 `-d` 会额外输出网络错误码。

在 [compatibility.yml](.github/workflows/compatibility.yml) 中选择平台，将对应构建的成功运行号填入 `build`。Linux 构建需提供 `linux-x64-development` 和 `cli-symbols`，Windows 构建需提供 `windows-x64-development`。Android 使用 [android-ui.yml](.github/workflows/android-ui.yml)，填写 APK 的构建号并勾选 `public_sites`。默认的浏览和配置恢复回归分别运行在两台全新的模拟器上，使用运行器上的临时服务器。

[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52545339198) 已在新的配置目录下验证 example.org 和 IANA 示例域名说明页的标题与正文，另一个作业验证 Apache WebDAV。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52546698825) 核对主文档地址、窗口可见性、版本和标题。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52545957761) 通过地址栏访问相同站点，核对显示地址和标题。

[首次解码复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52533841947)在 IANA 页面加载远程字体时发现缺少本地替代字体。目录字体管理器现在把通用字体族映射到平台已安装的字体。Linux 与 Android 离屏检查会测量文字的布局宽高，Linux 还会模拟外部字体下载失败。[公网复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52536895435)在 Linux 上分别验证了 example.org 和 IANA 示例域名说明页的标题及正文。这两个网页只覆盖公开文档浏览，不代表登录、媒体播放或复杂应用可用。

### 桌面和移动端的访问状态

`core/navigation.hpp` 区分已打开的页面和正在访问的地址。手动输入网址后，等待主文档提交期间隐藏前一页面。网络失败时可以重新访问，或按后退回到原页面。重试仍执行证书校验。菜单中的“最近访问”按时间倒序显示本次进程内最多 32 个不同的 HTTP(S) 地址，退出后不保留，不写入导出文件或 WebDAV。清空列表不改变页面的前进和后退记录。

[Windows 52537497675](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52537497675) 在 UPX 处理前后均已验证标题、HTTP(S)、三种压缩响应、证书拒绝、旧页面隐藏及重试地址，压缩后为 27,967,488 字节。该运行复用了源码编译分片，重新编译应用和内核接口后链接。

### Android ARM64 开发端

早期的 `ffa6575` 开发包点击普通网页文字可能退出。离屏视图现已取消桌面输入法专用的光标矩形计算，并使用系统中可用的默认字体。点击可编辑输入框时按 Blink 报告的字段类型请求键盘。Java 通过 JNI 传递 UTF-8 字符串，Blink 线程处理组词、提交和删除。密码框使用密码输入类型。

[Android 62506c8 开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52537677850)通过七个 JNI 入口核验及独立 ARM64 表单测试，网页依次收到拼音组词、中文替换、提交、删除和最终文本“测试42”。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52538081010)验证启动、点击、书签重启、滚动、键入和退格，服务端实际收到 `/submit?q=mmb42`。随后验证前进后退，访问尚未接通的端口，接通后按“重新访问”成功加载，再查看并清空最近访问。模拟器通过 ADB 键盘事件输入英文，中文输入法和系统文件选择器仍需在真机验证。

`android/Browser.java` 使用系统控件和位图视图。地址栏访问 HTTP(S)，底栏支持前进、后退、主页、刷新和菜单。长按网页输入位置可调出键盘。菜单可管理书签、主页和缩放，通过系统文件选择器导入导出，或使用 HTTPS WebDAV 文件地址同步。同步只替换配置，不传输网站数据和密码。应用只使用 AndroidCAStore 的系统信任根，启动时在私有目录原子更新证书文件。系统证书不可用时会停止启动。

`android/host.cpp` 在独立线程运行 MiniBlink。每个标签拥有一个视图和位图缓冲，界面只复制活动标签的最新画面。关闭时先移除视图注册，再销毁内核视图，迟到的回调会被丢弃。Activity 重建不保留旧的 Java 界面引用。浏览器和 C++ 依赖静态链接进 `libmmb.so`，Android 平台通过 JNI 加载它。仅允许 libc、libm、libdl、liblog、libandroid、libjnigraphics 系统库。APK 和 JNI 动态库不使用 UPX。开发包使用隔离包名 `org.minibrowser.mmb.dev` 和单次 CI 临时签名，不可用作正式升级包。

[配置恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52548430869/job/162584112105)使用 Android 系统文件选择器导出 `profile.mmb`，对比文件中的书签和 125% 缩放。只在新建的 Actions 模拟器上清除临时应用数据，确认缩放回到 100% 后，选择同一文件导入。重启进程后缩放仍为 125%，点击恢复的书签可以重新加载测试页。此测试未连接真机或远端 WebDAV 账户。

[Android 宿主检查](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/android-host.yml) 编译 Java、DEX、清单、JNI 和共享配置代码。完整链接另由内核工作流完成，检查依赖、16 KiB 对齐和签名。源码检查、内核运行、APK 安装和真机操作是不同的验证步骤。当前尚无真机验收结果。

网页 HTTPS 检查使用临时生成的回环证书。传入 `MMB_CA_FILE` 时必须读取页面并验证脚本结果，移除该信任文件后必须收到 TLS 证书告警且服务端不能收到 HTTP 请求。Win32 的自动检查超时后以失败码退出。网页和 Worker 不需要嵌入程序私有的查询、调试或模拟 Web API 脚本，构建时取消这些注入，并限制 curl 页面请求与重定向为 HTTP(S)。

[Windows 52508253270](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52508253270)（`89d1e65`）通过真实 HTTP、可信 HTTPS、未知 CA 拒绝、页面原生接口隔离及配置回归。压缩前 70,265,856 字节，压缩后 27,951,616 字节，已在两种状态重复导航。[开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52508253270/artifacts/18139805755) 的 ZIP SHA-256 为 `3564844ae6c04888a918ef2206b9823bc091f68f8d43c2e257dcc81aea313586`，保留至北京时间 2027-01-05 19:16。旧包仅用于追溯。Linux 的[静态离屏页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52507037938/job/162446595115)已通过真实脚本和绿色像素检查，同轮 CLI 正文未通过。

[Linux 52509212342](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52509212342)（`23168f9`）的静态 CLI 通过脚本标题、绿色像素、正文、版本、帮助、终端颜色、配置、回环 HTTP 和 HTTPS 及拒绝未知 CA 的检查。UPX 压缩后重测通过，程序为 43,349,360 字节。[开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52509212342/artifacts/18139831477) ZIP 的 SHA-256 为 `400feb7b952c1c712c55751e5943d815289ca62c19e2d32f5267ee650bd1ab13`，保留至北京时间 2027-01-05 19:20。

[Linux 全量 52510738891](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52510738891)（`9897c3a`）通过全部 24 项作业。移除无需分发的符号后为 90,218,824 字节，UPX 后为 34,061,552 字节。链接产物无 ELF 解释器或 NEEDED 项，压缩前后两轮功能回归通过。ZIP SHA-256 为 `6b7b523bbb3399c56002cb400c2ab157a00575d85ed47368e995d950af34da4a`。

[Android 重链 52512668767](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52512668767)（`3a11be1`）链接了 `libmmb.so`，检查了六个 JNI 入口、系统库依赖、加载段地址与文件偏移、APK 对齐、签名及包名。APK SHA-256 为 `3b5d1216f2062ef1956eafe7b85d3a243d550b6ee04a25d08b9452f7446b7acb`，ZIP SHA-256 为 `9becd1ca35dd24577f1a5721a8856c8cfdb5093d9e785a18e12f204aea611038`。静态 NDK 程序在 ARM64 Linux 运行器通过离线标题与像素、HTTP、可信 HTTPS 及未知 CA 拒绝测试。独立的 `android-ui.yml` 使用临时 Android 模拟器，输入 `build` 为已通过的 APK 工作流运行号。此流程只操作 Actions 模拟器。

[Android 全量 52512730515](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52512730515)（`3a11be1`）全部 24 项作业通过，含 20 个源码分片和 ARM64 静态页面验证。表格中的 APK SHA-256 为 `9398fd4e1de8307adcf58eb26791e813839b2319bedf4f17ebef1c46e00ca9e3`，ZIP SHA-256 为 `a25bf5b713511ba89a5aeb6fcf2156dab8388915961a90f2a41e523472b6148c`。

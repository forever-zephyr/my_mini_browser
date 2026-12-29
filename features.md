# Features

## 目的
从固定的 MiniBlink 132 源码构建内核，让 Windows 原生浏览器、Linux 静态 CLI 和 Android 应用共用配置与网络行为。MiniBlink 49 用于旧工程依赖对照。当前重点是验证实际浏览、文件和同步操作，并明确日常使用前的限制。

## 状态规则
implemented 表示该项的指定验证已通过。in progress 表示尚缺验证或实现。planned 表示未开始。deferred 表示暂缓。

## 最近的兼容性验证

- **动态文档 · implemented**　Linux CLI 的 `--wait-ms` 在总时限内等待页面脚本，主文档变化时忽略旧回调。回环 HTTP 已通过跳转、外部脚本、样式、图像和 UTF-8 内容验证。
- **HTTPS 和 WebDAV · implemented**　Linux CLI 的两个配置目录已与真实 Apache mod_dav_fs 完成条件读写和冲突恢复。短时弱 ETag 只在重读取得相同内容和强 ETag 后才能用于后续更新。
- **公网兼容性 · in progress**　三端已验证 gzip、deflate 和 Brotli，并能访问 example.org 及 IANA 示例域名说明页。Linux 核对标题与正文，Win32 和 Android 模拟器核对地址与显示标题。复杂应用、登录流程和媒体播放尚未验收。
- **Android 网页输入 · implemented**　ARM64 独立程序已验证中文组词、替换和删除。Android 14 模拟器已验证点击、滚动、英文编辑、退格及向实际服务器提交表单。真实设备输入法待测。
- **访问状态与最近访问 · implemented**　桌面和移动端共用 `core/navigation.hpp`。仅在内存保留 32 个不同的已提交地址。Windows 已验证证书错误提示和重试地址。Android 模拟器已验证失败重试、前进后退和列表清空。

## 当前能力
- **配置 · in progress**　共享 C++ 实现 UTF-8 主页、缩放、书签及原子更新。HTTPS WebDAV 支持条件创建和强 ETag 更新。Windows、Linux 与 Android NDK 程序已通过 TLS 文件读写与冲突验证，移动端同步界面仍需独立验收。
- **附件 · implemented**　`core/attachment.hpp` 每次接收一个最多 16 MiB 的主文档附件。Windows 验证了取消和中文路径保存，Android 模拟器通过系统选择器保存，两端各核对 131,072 字节。Linux 验证完整上限、拒绝覆盖、超限和传输中断时不留残缺文件。
- **多标签 · implemented**　Windows 最多 8 个，Android 最多 4 个。每个视图保留各自的脚本和导航状态。两端通过切换和关闭后的交互测试，仍共用应用进程，标签之间没有进程隔离。
- **依赖源码构建 · implemented**　`ci/` 和 `tests/` 在 GitHub Actions 从源码构建网络、字体、兼容层和 MinGW 媒体静态库，运行小型链接测试。旧版本仅用于可行性验证，发布前需升级和复查许可。
- **49 MSVC 媒体库 · implemented**　`ci/native-media.sh` 和 `ci/prepare49.py` 在 x86 和 x64 上构建、链接及运行 FFmpeg 静态验证程序。未测试整个 49 内核。
- **132 V8 与 ICU · implemented**　`ci/snapshot.py`、`ci/generate.py` 和 `ci/embed132.py` 从源码生成资源并验证 JavaScript 运算及中文数字格式。完整和精简数据集均通过，精简数据包为 12,425,296 字节。
- **132 Windows x64 内核 · implemented**　`ci/kernel.py` 分组编译其余内核源码，`ci/link132.py` 直接链接，`ci/page-check.cpp` 已验证离线 DOM、标题回调和退出。应用不需要随附内核 DLL，仍依赖 Windows 系统 API。
- **Win32 原型 · in progress**　`windows/main.cpp` 提供版本标题、地址栏和基本导航，已接入配置与后台同步，设置读写及 HTTPS 回归通过。当前开发包 UPX 压缩至 27,951,616 字节，压缩前后的离线窗口检查均通过。真实 HTTP 导航和移除调试函数后的回归检查已通过。下一步验证失败提示、权限和证书错误处理，复查上游依赖及隔离措施。
- **Linux 与 Android 的 V8 静态库 · implemented**　`ci/elf_v8.py`、`ci/elf-link.sh` 和 `ci/elf_archive.py` 为两个目标分别生成快照与内置代码，合并成 `libminiv8.a`。独立静态消费端已在 x64 和 ARM64 运行器通过 JavaScript 和中文格式化验证。Android 使用 NDK 静态 ELF，尚未在设备运行。
- **FreeType 和位图传递 · implemented**　`ci/elf-fonts.sh` 从源码构建 FreeType 2.15.0。两端通过真实字形渲染测试。`core/frame.hpp` 复制、裁剪和合并 32 位像素更新，单帧上限 64 MiB。组件测试静态链接 MiniBlink 视图注册表，覆盖跨线程注销、旧编号、像素传递和缩放，两个平台已验证页面脚本及绘制像素。
- **Linux 与 Android 页面内核 · implemented**　`ci/elf_manifest.py` 分别解析 7,461 和 7,445 个候选路径。`ci/ports.py` 复用 V8 编译宏，每端已编译 26 个关键文件，覆盖 Mojo、渲染、HTML 解析、软件合成、输入、Skia 字体和 epoll。Linux 已通过完整静态链接、页面与网络验证。Android NDK 静态程序通过 ARM64 页面和网络检查，APK 已生成。

- **Linux CLI · implemented**　支持正文、标题、配置、同步、`--wait-ms`、`--download`、`--version`、`--verison`、`-h`、`-d` 和 `-color`。已全量构建，UPX 后重测通过。
- **Android 界面 · in progress**　原生 Activity、JNI、导航、键盘、文件导入导出和同步已接入。开发 APK 已签名，待系统界面和设备验收。

## 计划功能
- **浏览体验 · in progress**　待验证 Android 真机输入与系统文档操作，并测量多标签的内存占用和持续运行表现。
- **发布准备 · planned**　复核依赖版本和再分发许可，验证渲染进程隔离、真机稳定性、内存及安装体积。完成前仅供开发验证。
- **分发 · in progress**　Linux 提供纯静态可执行文件，检查动态依赖。可由 UPX 处理的可执行文件超过 20 MiB 时压缩并再次测试。单独核对 Windows 系统 DLL 和 Android 平台依赖。
- **macOS · deferred**　保留平台接口，暂缓界面和产物。

## 技术原则
本地仅编辑与审阅。GitHub Actions 完成全部编译和测试。固定上游提交并审查依赖许可。预生成机器码、静态实现库、导入库和系统 API 分别核对。

## 交付顺序
先验证内核依赖及启动，再开发多端最小可用浏览器，随后接入同步、打包和发布测试。

## 变更记录
- 2026-12-29　Windows 52549128249 通过原生保存窗口和公网测试，Linux 52547444520 通过附件上限及异常响应回归。Android 52548430869 的 profile 作业通过系统文件选择器导出、清除临时应用数据、导入、重启和书签复访。
- 2026-12-29　Windows 52545927955、Linux 52544199099、Android 52544221093 开发构建通过。Windows 压缩后为 27,972,096 字节。Android 14 模拟器 52545201740 通过附件保存、双标签和表单回归。三端的 HTTPS 公开文档检查分别通过 52546698825、52545339198 和 52545957761。
- 2026-12-29　Linux 公网和 Apache 52536895435 通过。Windows 52537497675 压缩前后均验证证书失败界面。Android 全量内核 52535990054、后续重链 52537677850 和模拟器 52538081010 均通过各自的回归。
- 2026-12-29　Windows 52533270041、Linux 52533247426 通过压缩响应和 TLS 回归。Android 52533197225 的导航已通过，中文输入尚未通过。公网及 Apache 结果分别记录在 52533841947 的两个作业中。
- 2026-12-29　建立依赖验证工作流，核查两个上游源码树，记录多端交付条件。
- 2026-12-29　完成两种工具链的媒体静态验证和 V8 源码快照运行验证，加入 132 静态内核工作流。
- 2026-12-29　完成 Windows x64 静态内核和 Win32 原型的离线验证，修正主题选择与压缩后的 V8 数据保护，开始核对 Linux 和 Android 移植条件。
- 2026-12-29　完成双端各八个内核文件的源码编译检查。按目标生成图形接口，补充 Android 回调，拆分 GTK 窗口和位图回调。收紧视图默认权限，重新构建并验证 Win32 原型。
- 2026-12-29　完成双端 V8 独立静态库及 FreeType 字形验证，修正 ARM64 快照生成和 Bionic 线程局部存储对齐，扩展至各 26 个宿主文件并验证位图数据传递。
- 2026-12-29　新增共享配置、条件同步和 HTTPS 文件服务回归，启动 Linux 全量编译及双端网络源码构建。
- 2026-12-29　两端网络源码构建及配置回归通过。按 Linux 全量编译诊断修正平台绑定、POSIX 兼容、图像解码和 XML 路径，正在复验。
- 2026-12-29　Win32 增加书签与设置菜单、文件选择和后台 WebDAV，同一内核网络库用于 Windows 配置回归。
- 2026-12-29　Win32 设置及 HTTPS 条件读写回归通过，压缩后 27,972,096 字节。继续修复离屏绘制接口、Skia 字体选择、POSIX 互斥锁及图形同步。
- 2026-12-29　新增 Linux CLI 的主文档、配置及日志入口，新增终端与回环 HTTP 测试。预留 macOS 宿主目录。
- 2026-12-29　Linux 全量编译从首轮 897 个失败文件降到 1 个，剩余 Windows 屏幕声明已修改，准备增量重链。Android 全量编译进行中。
- 2026-12-29　Windows 远程运行 52503116664 已通过压缩前后的 HTTP 导航。加强回归要求，检查网页不能访问上游本机调试函数。Linux 和 Android 增加 POSIX 源文件、离屏输入、字体和 OpenSSL 公共接口适配。
- 2026-12-29　Android 初次全量构建 59 个文件失败，包含 Chrome Java 绑定、ARM 汇编和平台接口问题。改用统一的离屏 POSIX 宿主，保留 Android NDK、Bionic、ARM64 和原生应用界面边界。
- 2026-12-29　Windows 52506414367 已通过新导航测试。新增 Android 原生 Activity、触控和键盘转发、配置菜单、系统文件选择、HTTPS 根证书与 ARM64 开发包构建，等待 Actions 检查。
- 2026-12-29　进一步停用页面与 Worker 注入脚本，移除本机消息桥和失败后启动外部程序的逻辑，加入可信与不可信证书的网页导航检查。
- 2026-12-29　Linux 52507037938 的完整静态链接、脚本标题及绿色像素验证均通过。HTTP 正文第一次返回空值，调整为加载回调后异步提取并区分初始空文档。Android 宿主源码 52507659468 编译通过。
- 2026-12-29　Windows 52508253270 确认压缩前后受信任 HTTPS 可用且未知 CA 被拒绝。Linux 继续核对正文与标题。ARM64 静态检查程序加入 TLS 对齐约束，不改变 APK 共享库。
- 2026-12-29　Linux 52509212342 通过 HTTP(S) 标题、正文、拒绝未知 CA 和压缩后回归。Android 增加 Bionic 进程名、Skia 标准错误输出与堆栈地址输出适配。全量和增量工作流共享应用验证。
- 2026-12-29　Linux 全量运行 52510738891 通过，压缩至 34,061,552 字节。Android 52512668767 生成开发 APK，NDK 页面及 TLS 双向用例通过，补充模拟器验证。

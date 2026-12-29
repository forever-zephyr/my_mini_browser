# My Mini Browser

当前工作集中在从源码构建 MiniBlink 依赖。仓库尚未发布可供日常浏览的应用。所有编译、链接和运行测试都在 [GitHub Actions](https://github.com/forever-zephyr/my_mini_browser/actions) 执行。本地的 `ref/` 保存上游参考树，不提交到本仓库。

## 上游版本

| 来源 | 固定提交 | 用途 |
| --- | --- | --- |
| [weolar/miniblink49](https://github.com/weolar/miniblink49/tree/60e9e0e3d2d2bec8e4625dd1252d9e5ec1125ad7) | `60e9e0e3` | 旧 Win32 工程的网络和媒体依赖验证 |
| [weolar/miniblink132](https://github.com/weolar/miniblink132/tree/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6) | `191f82c3` | 主要候选内核，先验证 Windows x64 |
| [unicode-org/icu](https://github.com/unicode-org/icu/tree/c205e7ee49a7086a28b9c275fcfdac9ca3dc815d) | `c205e7ee` | 补齐 132 缺少的 ICU 71.1 数据源 |

## 怎样核对源码构建

打开 Actions，选择下表中的工作流。手动执行时选择 `main` 分支。日志显示每一步的返回码。临时产物保留 2 到 5 天，仅用于诊断，不能作为生产版依赖发布。

| 工作流 | 验证内容 | 核对重点 |
| --- | --- | --- |
| [Source dependencies](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/source.yml) | 49 的 curl、BoringSSL、zlib、MinGW FFmpeg，132 的 HarfBuzz、YY-Thunks 及工程清单 | 检查 `imports.txt`、`inputs.json` 和 Windows 运行结果 |
| [FFmpeg MSVC static](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/native-media.yml) | 49 的 Windows 原生静态媒体库和消费端补丁 | 检查 `mb49-static.diff`、目标文件指令及运行结果 |
| [MiniBlink 132 source probes](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/engine.yml) | 编译 Blink HTML 解析、文本、嵌入接口、渲染线程及 V8 工具的八个源文件 | 只验证编译，未链接浏览器 |
| [ICU source data](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/icu.yml) | 使用 Unicode 项目源码生成小端资源包 | 检查 `entries.txt`、`SHA256SUMS`，记录本次运行 ID |
| [V8 snapshot from MiniBlink 132](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/snapshot.yml) | 用 132 的 V8 源码构建并运行 mksnapshot | 手动输入同仓库成功的 ICU 运行 ID。最后一步生成快照并编译嵌入汇编 |

## 依赖取舍

- 49 的 `base/WindowsVersion.cpp` 在 32 位构建中硬编码了 `libcurl_a.lib`。网络测试使用 `build/libcurl`、`node/openssl` 和 `build/zlib` 的源码工程。名为 openssl 的工程实际报告 BoringSSL。旧版 curl 7.61.1、zlib 1.2.11 和 2016 年的 FFmpeg 只用于兼容性验证，未经更新和审查不能处理不受信任的网页。
- 49 的 `orig_chrome/content/OrigChromeMgr.cpp` 同时引用 FFmpeg 导入库和动态加载路径。静态方案需要移除这两处，并重新链接消费端。MinGW 与 MSVC 的产物分开验证，不交叉替换。上游 FFmpeg 使用 LGPL，静态分发前须准备许可、对应源码和可重新链接的对象。
- 49 的 `Debug|Win32` 显式引用 `InjectTool.lib`。参考树中只发现同名头文件和二进制，未找到实现。项目不使用该功能。CI 补丁移除该引用和 `/FORCE:UNRESOLVED`，不允许链接器忽略未解析符号。
- 132 的 `maindll` 将 16 个源码工程的输出和两个预编译 YY-Thunks 对象混合链接。兼容层任务固定 [YY-Thunks](https://github.com/Chuyu-Team/YY-Thunks/tree/6214e558dcbd9f21c78b51e45787d290701aa4b8)、[LibMaker](https://github.com/Chuyu-Team/LibMaker/tree/a5c5d1966c515c3b0b6bed7ec79b687e7adad26b) 和 [CppHelper](https://github.com/Chuyu-Team/CppHelper/tree/1c5b169b7ad7823e81481b208119014418817e8a) 的源码，按新版构建方式将弱符号合入同一对象。三者为 MIT 许可。该对象仍需通过内核整体链接验证。
- 132 的 V8 快照、嵌入机器码和 ICU 数据藏在 C++ 或汇编文件中。引擎验证排除这些文件。V8 构建仍使用仓库中可审阅的 Torque 生成 C++ 和头文件。ICU 采用标准 71.1 资源集，体积及内容与上游裁剪版有差异。
- 目标是从源码构建应用依赖。系统编译器、操作系统 SDK 和 Windows 系统 API 仍然需要。Windows GUI 和 Android 应用仍要调用对应平台的系统库。

后续能力和验收条件见 [features.md](features.md)。

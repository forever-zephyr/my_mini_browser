# Features

## 目的
先验证内核源码和依赖来源，再实现共享 C++ 层及各端界面。

## 状态规则
implemented 表示该项的指定验证已通过。in progress 表示尚缺验证或实现。planned 表示未开始。deferred 表示暂缓。

## 当前能力
- **依赖源码构建 · implemented**　`ci/` 和 `tests/` 在 GitHub Actions 从源码构建网络、字体、兼容层和 MinGW 媒体静态库，运行小型链接测试。旧版本仅用于可行性验证，发布前需升级和复查许可。
- **49 MSVC 媒体库 · implemented**　`ci/native-media.sh` 和 `ci/prepare49.py` 在 x86 和 x64 上构建、链接及运行 FFmpeg 静态验证程序。未测试整个 49 内核。
- **132 V8 与 ICU · implemented**　`ci/snapshot.py`、`ci/generate.py` 和 `ci/embed132.py` 从源码生成资源并验证 JavaScript 运算及中文数字格式。完整和精简数据集均通过，精简数据包为 12,425,296 字节。
- **132 Windows x64 内核 · implemented**　`ci/kernel.py` 分组编译其余内核源码，`ci/link132.py` 直接链接，`ci/page-check.cpp` 已验证离线 DOM、标题回调和退出。应用不需要随附内核 DLL，仍依赖 Windows 系统 API。
- **Win32 原型 · in progress**　`windows/main.cpp` 提供版本标题、地址栏和基本导航。收紧视图默认权限后 UPX 压缩至 27,948,032 字节，压缩前后的离线窗口检查均通过。下一步验证网络导航、失败提示、权限和证书错误处理，复查上游依赖及隔离措施。
- **Linux 与 Android · in progress**　共享 C++ 地址处理已通过 Linux 静态运行测试及 Android arm64 交叉链接。`ci/ports.py` 从源码生成目标平台的 Mojo 接口，两端各编译通过八个内核文件，覆盖入口、渲染线程、视图和软件绘制。仍需重建完整源码清单、生成各自的 V8 快照和嵌入机器码、完成宿主适配及链接，验证实际页面和位图回调。

## 计划功能
- **Android 界面与 Linux CLI · planned**　共用 C++ 导航与配置，界面标题显示版本，CLI 支持 `--version`、`--verison`、`-h`、`-d` 和独立的 `-color`。验收真实页面加载、前进、后退和错误提示。
- **配置 · planned**　跨端导入导出、HTTPS WebDAV 同步。凭据与导出内容分离，验证导入失败回滚及远端冲突。
- **分发 · planned**　Linux 提供纯静态可执行文件，检查动态依赖。可由 UPX 处理的可执行文件超过 20 MiB 时压缩并再次测试。单独核对 Windows 系统 DLL 和 Android 平台依赖。
- **macOS · deferred**　保留平台接口，暂缓界面和产物。

## 技术原则
本地仅编辑与审阅。GitHub Actions 完成全部编译和测试。固定上游提交并审查依赖许可。预生成机器码、静态实现库、导入库和系统 API 分别核对。

## 交付顺序
先验证内核依赖及启动，再开发多端最小可用浏览器，随后接入同步、打包和发布测试。

## 变更记录
- 2026-12-29　建立依赖验证工作流，核查两个上游源码树，记录多端交付条件。
- 2026-12-29　完成两种工具链的媒体静态验证和 V8 源码快照运行验证，加入 132 静态内核工作流。
- 2026-12-29　完成 Windows x64 静态内核和 Win32 原型的离线验证，修正主题选择与压缩后的 V8 数据保护，开始核对 Linux 和 Android 移植条件。
- 2026-12-29　完成双端各八个内核文件的源码编译检查。按目标生成图形接口，补充 Android 回调，拆分 GTK 窗口和位图回调。收紧视图默认权限，重新构建并验证 Win32 原型。

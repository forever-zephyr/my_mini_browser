# Features

## 目的
先验证内核源码和依赖来源，再实现共享 C++ 层及各端界面。

## 状态规则
implemented 表示该项的指定验证已通过。in progress 表示尚缺验证或实现。planned 表示未开始。deferred 表示暂缓。

## 当前能力
- **依赖源码构建 · implemented**　`ci/` 和 `tests/` 在 GitHub Actions 从源码构建网络、字体、兼容层和 MinGW 媒体静态库，运行小型链接测试。旧版本仅用于可行性验证，发布前需升级和复查许可。
- **49 MSVC 媒体库 · implemented**　`ci/native-media.sh` 和 `ci/prepare49.py` 在 x86 和 x64 上构建、链接及运行 FFmpeg 静态验证程序。未测试整个 49 内核。
- **132 V8 与 ICU · implemented**　`ci/snapshot.py`、`ci/generate.py` 和 `ci/embed132.py` 从源码生成资源，静态链接独立程序并验证 JavaScript 运算及中文数字格式。完整 ICU 数据超过 30 MB，需评估裁剪。
- **132 Windows x64 · in progress**　`ci/kernel.py` 分组编译其余内核源码，`ci/link132.py` 直接链接，`ci/page-check.cpp` 验证离线 DOM、标题回调和退出。尚待完整内核运行通过。

## 计划功能
- **浏览器 · planned**　共享 C++ 导航与配置，Win32 原生界面、Android 原生界面和 Linux CLI。界面标题显示版本，CLI 支持 `--version`、`--verison`、`-h`、`-d` 和独立的 `-color`。验收真实页面加载、前进、后退和错误提示。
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

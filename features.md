# Features

## 目的
先验证内核源码和依赖来源，再实现共享 C++ 层及各端界面。

## 状态规则
implemented 表示该项的指定验证已通过。in progress 表示尚缺验证或实现。planned 表示未开始。deferred 表示暂缓。

## 当前能力
- **依赖源码构建 · implemented**　`ci/` 和 `tests/` 在 GitHub Actions 从源码构建网络、字体、兼容层和 MinGW 媒体静态库，运行小型链接测试。旧版本仅用于可行性验证，发布前需升级和复查许可。
- **132 Windows x64 · in progress**　`ci/engine.py` 验证八个编译单元，`ci/inventory.py` 检查 Release 清单。下一步使用重新生成的 ICU 数据、V8 快照和兼容对象进行完整链接、页面启动与退出测试。单文件编译通过不代表内核可运行。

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

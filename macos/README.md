# macOS 平台预留

后续宿主使用共享的 `core/browser.hpp`、`core/profile.hpp`、`core/webdav.hpp` 和 `core/frame.hpp`。UI 负责主线程绘制、输入和凭据提供。需为 macOS 单独生成 V8 快照及内核静态库。当前无构建目标。

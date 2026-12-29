# 构建输入与许可复核

本项目的开发验证使用 [MiniBlink 132 固定提交](https://github.com/weolar/miniblink132/tree/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6)。根目录 LICENSE 为 Apache-2.0。内含 Chromium、Blink 和其他第三方组件，各自保留原许可。此清单记录已核对的主要来源和仍需检查的内容，不能当作完整的再分发许可包。

## 运行时来源

| 组件 | 实现及用途 | 许可依据或后续复核 |
| --- | --- | --- |
| MiniBlink、Chromium、Blink | 视图、DOM、页面加载、合成和输入 | 上游 `LICENSE`、源文件声明、`third_party/blink/LICENSE_FOR_ABOUT_CREDITS`。Blink 含 LGPL 内容，需要保留相应许可和允许重新链接的材料 |
| V8 | 132 内含 V8 源码。每个平台用本次构建的生成器产生启动快照和内置代码 | 源文件 BSD 声明，发布前补齐对应修订的 V8 及嵌套依赖声明 |
| ICU | 132 的 ICU 源文件和 Unicode ICU 71.1 数据源码，提交 `c205e7ee49a7086a28b9c275fcfdac9ca3dc815d` | `third_party/icu/LICENSE` 和数据构建的 `LICENSE.icu`。精简数据优先保留英文、中文和粤语 |
| Skia、HarfBuzz、FreeType | 软件绘制、文字整形和字体渲染。ELF 平台单独构建 FreeType `37515cf56ba3349656049edbed89ffc6f6466f2d` | `third_party/skia/LICENSE`、`third_party/harfbuzz-ng/src/COPYING`、`fonts/FTL.TXT`。系统字体不随包分发 |
| [curl 8.24.0](https://github.com/curl/curl/tree/e84766b621302deca6061aa5687a24e73bfaabbe)、[OpenSSL 3.5.10](https://github.com/openssl/openssl/tree/938b2b47eb2a7c2d12fd0f23aa14b560249883ca) | 三端的网页和 WebDAV 客户端静态链接同版本网络库。Windows 从 `ci/elf-network.sh` 读取固定修订，使用 `ci/windows_network.py` 构建。Blink 沿用适配后的 C++ 头文件，摘要和加解密上下文由 OpenSSL 分配与释放 | curl 许可和 Apache-2.0。产物的 `licenses/` 目录收录许可，`sources.txt` 记录四个上游完整提交 |
| [zlib 1.4](https://github.com/madler/zlib/tree/99623ef7097352da7993ba614161fd6a311e046e)、[Brotli 1.2.1](https://github.com/google/brotli/tree/db24a98aed38a16de78cc05ca15cdd8dc2a0d92d) | 三端的 curl 使用独立构建的 gzip、deflate 和 Brotli 解码器，网络归档内的符号使用 `mmb_net_` 前缀，与内核内置修订分开 | zlib 许可和 MIT 许可。网络产物提供 `licenses/zlib.txt`、`licenses/brotli.txt`，以及 ELF 的 `codec-symbols.txt` 或 Windows 的 `codec-symbols.h` |
| libuv、libxml2、libxslt | 事件与文档处理 | `third_party/libuv/include/uv/version.h`、`third_party/libxml/src/Copyright`、`third_party/libxslt/linux/COPYING`，均有 MIT 类许可声明 |
| libpng、libjpeg-turbo、libwebp、libavif、dav1d、zlib | 图像、解码和压缩 | 上游同名组件的 LICENSE 或 LICENSE.md。嵌套组件、不同格式插件及实际进入最终链接的代码仍需按平台核对 |
| YY-Thunks | Windows 兼容层，按固定修订从源码编译。构建辅助工具为 LibMaker 和 CppHelper | MIT，三个固定提交见 `.github/workflows/source.yml` |

Portions of this software are copyright © 2026 The FreeType Project (www.freetype.org). All rights reserved.

## 如何核查

- 参考目录 `ref/` 不进入 Actions。构建在运行器重新获取固定修订，移除上游对象文件、实现库和二进制启动资源。保留可读的生成 C++、头文件和 IDL。49 的媒体验证和 InjectTool 不进入 132 浏览器。
- [curl 发布标签](https://github.com/curl/curl/releases/tag/curl-8_24_0)对应的 [curlver.h](https://github.com/curl/curl/blob/e84766b621302deca6061aa5687a24e73bfaabbe/include/curl/curlver.h) 保留了 `8.24.0-DEV` 字符串，版本号为 `0x081800`。三端直接构建该 Git 修订。`tests/network.c` 检查实际链接版本、解码器和协议列表，预期仅有 HTTP、HTTPS、WS、WSS。网页 WebSocket 交互由 `tests/realtime.py` 独立验证。
- Windows 每个静态库有对应的源码列表。链接前检查 20 个分片的网络输入摘要并排除 132 内含的 curl 与 OpenSSL 实现。`ci/link132.py` 用链接映射核对 curl、TLS、加密和两个解码器的符号来源，另检查直接导入的系统 DLL。[Windows 构建 52582792201](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52582792201) 的页面检查程序和 GUI 均通过。系统 IP Helper 库 `iphlpapi.dll` 仅允许本次确认的网络接口信息查询 `GetIfEntry`。检查不覆盖运行时按名称加载的所有模块。
- ELF 的 `port-source-inventory` 包含选取及排除项。各分片 `part*.txt` 按归档顺序列出成功编译的源文件，V8 的 `members.tsv` 映射对象及来源。归档可以包含被链接器剔除的代码。内核链接时拒绝未解析符号，Linux CLI 拒绝 ELF 解释器和 NEEDED 项。
- Android 仅允许链接 libc、libm、libdl、liblog、libandroid 和 libjnigraphics。Java 代码使用平台控件和本项目 JNI 入口。编译器、SDK、宿主系统、模拟器、UPX 与 GitHub Actions 属于构建或验证工具。
- 开发包未完成完整的开源许可与版本审核。正式发布前要按链接映射复核嵌套和仅头文件依赖，准备许可、修改记录、对应源码和必要的重新链接材料，并重新评估单进程内核处理外部网页的风险。

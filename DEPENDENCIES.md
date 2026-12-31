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

### Android 后台位图

[画面缓存](android/page-frame.hpp)复用上表的 zlib 1.4。[源码构建](ci/elf-network.sh)为网络归档中的函数加上 `mmb_net_` 前缀。宿主使用同批头文件和归档里的 `mmb_net_compress2` 和 `mmb_net_uncompress`，不引入系统压缩库。压缩级别为 `Z_BEST_SPEED`，临时输出和最终保留的压缩数据各限 1 MiB，zlib 内部工作区另计。仅在进程内保存从本页画面生成的数据。

### Android 临时文档授权

[系统选择器](android/Browser.java)通过不可导出的 `Browser$DocumentPicker` 接收文件。Android 14 的 [ActivityRecord](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/services/core/java/com/android/server/wm/ActivityRecord.java#L3418-L3423) 将结果中的 URI 授权关联到接收窗口。关闭输入流不会结束该窗口。[UriGrantsManagerService](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/services/core/java/com/android/server/uri/UriGrantsManagerService.java#L838-L865) 区分临时授权的持有方式，接收方直接调用撤销接口无法清除所有由窗口持有的授权。

选择窗口按项提取 `content` URI，通过 [ClipData](https://developer.android.com/reference/android/content/ClipData) 将读或写授权交给主进程内的非导出服务，随后关闭。系统将服务授权绑定到[本次启动](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/services/core/java/com/android/server/am/ActiveServices.java#L5430-L5436)。[stopSelfResult](https://developer.android.com/reference/android/app/Service#stopSelfResult(int)) 会[连同更早的启动一起清理](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/services/core/java/com/android/server/am/ActiveServices.java#L1612-L1635)。上传读取和串行文件操作各有独立的服务实例。服务使用 [START_REDELIVER_INTENT](https://developer.android.com/reference/android/app/Service#START_REDELIVER_INTENT) 保留启动编号，拒绝系统重送及缺少原窗口的请求。

[文档提供方测试](ci/documents/TestDocuments.java)通过 [checkUriPermission](https://developer.android.com/reference/android/content/Context#checkUriPermission(android.net.Uri,%20int,%20int,%20int)) 查询合成文档的权限。[模拟器测试](tests/android_ui.py)按浏览器包名核对 [Android 14 的授权列表](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/services/core/java/com/android/server/uri/UriGrantsManagerService.java#L1500-L1542)，不记录 URI 或文件路径。上述组件都使用系统 API，没有引入运行库或新的清单权限。

### Android 附件保存

[宿主](android/AttachmentTransfer.java)使用 Android 自带的 [ParcelFileDescriptor.createPipe](https://developer.android.com/reference/android/os/ParcelFileDescriptor#createPipe()) 创建一对管道端点。[标签管理](android/Pages.java)通过 Binder 向对应页面服务发送写端。原生代码用 NDK 的 `fstat` 和 `S_ISFIFO` 核对类型。宿主用 [Os.poll 和 Os.read](https://developer.android.com/reference/android/system/Os) 等待并分段读取，收到的数据先暂存于打开后即删除目录项的缓存文件。

完成长度和回执检查后，宿主才通过 [ContentResolver.openOutputStream](https://developer.android.com/reference/android/content/ContentResolver#openOutputStream(android.net.Uri,%20java.lang.String)) 写入选定文档。[界面重建](https://developer.android.com/reference/android/app/Activity#onRetainNonConfigurationInstance())时，仍在运行的标签保留确认结果。选择器请求仅存于当前进程，不写入系统恢复数据。这项改动未引入第三方库或新权限。[故障测试副本](ci/android-test-copy.sh)在临时模拟器中检查收到的句柄并模拟写入中断。普通开发包不包含这些故障步骤。

### Android 网页和默认同步的系统证书

[AndroidCAStore 的实现](https://android.googlesource.com/platform/external/conscrypt/+/refs/heads/main/platform/src/main/java/org/conscrypt/TrustedCertificateStore.java)以 `system:` 标识系统条目。[宿主](android/Browser.java)只读取这些条目。Android API 26 起提供的 [ASharedMemory](https://developer.android.com/ndk/reference/group/memory) 支持在移除写映射后用 `ASharedMemory_setProt` 限制后续映射为只读。Binder 交付描述符副本，页面映射在整个引擎生命周期内有效，无需另加权限或第三方库。

[Android 补丁](ci/android_page_trust.py)检查固定源码中的四处 curl 初始化，涉及 `WebURLLoaderManager.cpp` 两处、`WebURLLoaderManagerUtil.cpp` 和 `websocket/SocketStreamHandleCurl.cpp` 各一处。页面使用 [CURLOPT_CAINFO_BLOB](https://curl.se/libcurl/c/CURLOPT_CAINFO_BLOB.html) 引用映射，默认同步使用同一组系统证书的请求内副本。两者均关闭额外的 CA 目录，保留证书链和主机名校验。只有[独立 NDK 测试程序](ci/elf-page.cpp)从 `MMB_CA_FILE` 读取回环测试证书。

### Android WebDAV 的单次证书

[DavCertificate.java](android/DavCertificate.java) 使用 Android 平台的 [X509Certificate](https://developer.android.com/reference/java/security/cert/X509Certificate) 检查有效期、基本约束和密钥用途，对 DER 计算 SHA-256，向用户展示完整指纹。用户确认后，[宿主](android/host.cpp)将同一张公开证书交给[共享客户端](core/webdav.cpp)。客户端使用上述固定版本 curl 的 [CURLOPT_CAINFO_BLOB](https://curl.se/libcurl/c/CURLOPT_CAINFO_BLOB.html) 复制 PEM，仅在本次操作中替换信任根，仍校验证书链及主机名。

这项改动没有增加第三方运行库。[读取器测试](tests/dav_certificate.sh)在运行器临时目录中使用 JDK 自带的 keytool 和 OpenSSL 生成对照材料。[模拟器测试](tests/android_ui.py)只传入公开证书样例，临时 Apache 的私钥留在运行器上。证书样例、密钥和测试类都不打入开发 APK。

### Linux 页面套接字

[`--tcp-only`](linux/page_sockets.hpp)直接使用 [Linux seccomp 接口](https://docs.kernel.org/userspace-api/seccomp_filter.html)和[内核头文件](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/seccomp.h)，无需链接 libseccomp。过滤器按 [x86-64 的系统调用约定](https://man7.org/linux/man-pages/man2/seccomp.2.html)核对架构和套接字参数。主进程只在新页面的环境中设置 glibc 的 [`RES_OPTIONS=use-vc`](https://man7.org/linux/man-pages/man5/resolv.conf.5.html)。目标端口仍由 Landlock 管理。

[`--allow-ip`](linux/page_ip.hpp)复用静态 curl 的 [CURLOPT_OPENSOCKETFUNCTION](https://curl.se/libcurl/c/CURLOPT_OPENSOCKETFUNCTION.html)。[固定版本的连接实现](https://github.com/curl/curl/blob/e84766b621302deca6061aa5687a24e73bfaabbe/lib/cf-socket.c)将解析出的候选地址交给应用，回调对不匹配的地址返回 `CURL_SOCKET_BAD`。curl 可以继续尝试其他候选地址。该选项不替换域名、证书校验或系统解析器。

[Linux 构建补丁](ci/linux_page_ip.py)仅作用于运行器的固定源码副本，在 `WebURLLoaderManager.cpp`、`WebURLLoaderManagerUtil.cpp` 和 `websocket/SocketStreamHandleCurl.cpp` 的四处 curl 初始化路径接入回调。[符号和清单复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52786936893)确认 Linux 重编了这三个文件，链接结果各有一个 `mmbPageSocketPolicy` 和 `mmbConfigurePageSocket` 定义。主进程 WebDAV 使用独立句柄。该改动未新增第三方运行库。

[DNS 测试](tests/linux_dns.sh)使用运行器上的 util-linux 和 iproute2 创建独立挂载及网络命名空间，切回普通用户后运行 [Python 回环服务](tests/linux_dns.py)和实际 CLI。测试工具和[拒绝安装过滤器的启动器](tests/linux_no_filter.cpp)均不随开发包分发。

### Linux 兼容性测试环境

[运行 52846057211](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52846057211)用 [QEMU 8.2.2](https://github.com/qemu/qemu/blob/v8.2.2/LICENSE)（模拟器整体 GPLv2）和 KVM 启动下列六份发行版内核。Ubuntu 6.8 分别启用和关闭 Landlock。Linux 内核采用 [GPL-2.0-only 和 Linux 系统调用例外](https://github.com/torvalds/linux/blob/v6.12/COPYING)。[启动脚本](tests/linux_guest/boot.sh)使用独立的 APT 索引和发行版签名密钥，只解包来宾内核。下表记录该次运行下载的 amd64 软件包，后续运行会按签名索引重新解析版本。

| 软件源 | 软件包 | 版本 | 软件包 SHA-256 |
| --- | --- | --- | --- |
| [Ubuntu focal](https://archive.ubuntu.com/ubuntu/dists/focal/) | `linux-image-5.4.0-26-generic` | `5.4.0-26.30` | `5f619f3d9123f40603a164c6358fdcb1485b742c9bf497099bcc642076e0e782` |
| [Ubuntu jammy](https://archive.ubuntu.com/ubuntu/dists/jammy/) | `linux-image-5.15.0-25-generic` | `5.15.0-25.25` | `ad56f8c442a54d4f5ff2dff010d00321d53e32b543f3a92f3ba4e042d20a71da` |
| [Debian bookworm](https://deb.debian.org/debian/dists/bookworm/) | `linux-image-6.1.0-50-amd64` | `6.1.176-1` | `7b5597492a0a65aee61985a492e6bcc3f2cde830072a0e3b3d8c7e1b90279bd3` |
| [Ubuntu mantic 历史归档](https://old-releases.ubuntu.com/ubuntu/dists/mantic/) | `linux-image-6.5.0-9-generic` | `6.5.0-9.9` | `61c7d0e1f5494e62748a52fb0d1d0160b10150f8b73a16d618fe4b32f74537e2` |
| [Ubuntu noble](https://archive.ubuntu.com/ubuntu/dists/noble/) | `linux-image-6.8.0-31-generic` | `6.8.0-31.31` | `fd2ed023c84163e62c73d3b7b613a9b004bd31e335641c23d42bd249e489fbe6` |
| [Debian trixie](https://deb.debian.org/debian/dists/trixie/) | `linux-image-6.12.117+deb13-amd64` | `6.12.117-1` | `ca712d36790184f6ac125ce2b20ea4e2202ae6bb7817b7de268f1f0115ccda73` |

临时 [initramfs](https://github.com/torvalds/linux/blob/v6.12/Documentation/filesystems/ramfs-rootfs-initramfs.rst) 使用 Ubuntu 24.04 运行器自带的 [Python 3](https://github.com/python/cpython/blob/3.12/LICENSE) 及其动态依赖驱动测试，使用 [DejaVu Sans](https://github.com/dejavu-fonts/dejavu-fonts/blob/version_2_37/LICENSE) 提供字体。Python 采用 PSF 许可及随附声明，字体保留 Bitstream Vera 和 Arev 等许可。以上文件均用于虚拟机测试，不链接进浏览器，也不随开发包分发。

### Windows 目录权限和账户验证

[目录创建代码](windows/page_access.hpp)以进程主令牌的账户标识设置所有者，使用 [AddAccessAllowedAceEx](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-addaccessallowedaceex) 给本账户、LocalSystem 和本机 Administrators 设置可继承的访问项。通过 [SetSecurityDescriptorControl](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-setsecuritydescriptorcontrol) 设置 `SE_DACL_PROTECTED`，将描述符直接交给 [CreateDirectoryW](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createdirectoryw)。接口来自系统的 Advapi32 和 Kernel32。权限保护适用于支持访问列表的新建目录。网站数据额外授权沿用[受限令牌](https://learn.microsoft.com/en-us/windows/win32/secauthz/restricted-tokens)的专用标识。

[已有数据的检查](core/site_files.cpp)通过 [GetSecurityInfo](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-getsecurityinfo) 读取已打开对象的所有者和访问列表，句柄需要 `READ_CONTROL`。[文件访问权限](https://learn.microsoft.com/en-us/windows/win32/fileio/file-access-rights-constants)的初始三位在目录上分别对应列举、添加文件和添加子目录。检查包括[仅继承的授权项](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-ace_header)。[指针为空的 DACL](https://learn.microsoft.com/en-us/windows/win32/secauthz/null-dacls-and-empty-dacls)允许完全访问，不能视为私有。

[Owner Rights](https://learn.microsoft.com/en-us/windows-server/identity/ad-ds/manage/understand-special-identities-groups#owner-rights) 指向对象的当前所有者。[CPython 3.12.10](https://github.com/python/cpython/blob/v3.12.10/Modules/posixmodule.c#L5363-L5374) 创建 `0700` 临时目录时显式授权 SYSTEM、Administrators 和 OWNER RIGHTS。[权限检查](windows/page_access.hpp)先验证实际所有者，再接受 [WinCreatorOwnerRightsSid](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ne-winnt-well_known_sid_type)。[双账户测试](tests/windows_accounts.ps1)给同一份合成元数据更换所有者，单独验证这条规则。没有引入新的运行库。

[双账户验证](tests/windows_accounts.ps1)只在一次性 Windows 运行器上用 [New-LocalUser](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.localaccounts/new-localuser) 和 [ProcessStartInfo.UserName](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.processstartinfo.username) 运行临时普通账户的浏览器与检查程序。[迁移验证](tests/windows_ui.py)通过 [GetFileSecurityW](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-getfilesecurityw) 比对文件的访问列表，并独立检查[按名称查询](https://learn.microsoft.com/en-us/windows/win32/api/aclapi/nf-aclapi-getnamedsecurityinfow)的结果。测试使用系统组件及运行器的 Python，不增加浏览器依赖。

第二轮启用 [ProcessStartInfo.LoadUserProfile](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.processstartinfo.loaduserprofile)，不自行传入环境变量。[CreateProcessWithLogonW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createprocesswithlogonw) 可加载用户的注册表配置单元，在未传入环境块时由系统按用户配置生成环境。测试按临时账户的 SID 查询 [Win32_UserProfile](https://learn.microsoft.com/en-us/previous-versions/windows/desktop/userprofileprov/win32-userprofile)，核对本地路径和状态。只有本轮创建的账户、对应的非系统配置和测试目录会被清理。

### Windows 跨窗口存储通知

[宿主实现](windows/storage_updates.hpp)使用 Windows 自带的 Kernel32 和 Advapi32。通过 [FILE_ID_INFO](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_id_info) 取得配置目录的卷序列号与 128 位目录标识，结合登录会话编号区分通道。不同窗口以 [CreateFileMappingW](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-createfilemappingw) 打开同一份系统分页文件支持的共享内存。浏览器不在配置目录写入通知日志。

共享内存及[互斥量](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createmutexw)的句柄不可继承。创建时将所有者和唯一授权项指定为当前用户，打开后[复查对象权限](https://learn.microsoft.com/en-us/windows/win32/memory/file-mapping-security-and-access-rights)。[消息循环](windows/main.cpp)用 [WaitForSingleObject](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject) 尝试立即取得互斥量，忙时留到下一轮。没有增加第三方实现库。

## 内核缓存来源与构建工具

[Windows](ci/inputs/windows.tsv)、[Linux](ci/inputs/linux.tsv) 和 [Android](ci/inputs/android.tsv) 的清单分别固定 36、24、24 份原始 Actions ZIP。每行记录归档名、工作流、运行号、完整提交、构件编号和 SHA-256。[首次归档](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52751544221)核对来源和原始字节，Windows 只取 52573923329 中可用的 19 份内核分片，另取 52578536184 的第 15 号。ELF 基线包含生成后的源码树、字体、网络归档和 V8。缓存只复用本仓库从源码构建的结果。

[清单复核 52753453787](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52753453787)直接从保留的 ZIP 读取 74 份内核和 V8 清单，另从对应开发包的诊断构件取两份重编清单。共核对 76 份清单、118 份文本和 41 份去重声明。校验记录只说明文件和来源匹配，不能替代再分发许可复核。

[安装脚本](ci/install-oci.sh)在 Actions 中按平台下载官方工具并核对 SHA-256。下列工具只用于归档传输或回环验证，不链接到浏览器中。

| 工具及源码 | 用途 | 许可 |
| --- | --- | --- |
| [ORAS 1.5.0](https://github.com/oras-project/oras/tree/85bcd54c913eacf63fee3fd559252d2f5a3211b6) | Linux 和 Windows 的 OCI 客户端，推送、读取清单和按摘要下载 | [Apache-2.0](https://github.com/oras-project/oras/blob/85bcd54c913eacf63fee3fd559252d2f5a3211b6/LICENSE) |
| [Distribution 3.1.5](https://github.com/distribution/distribution/tree/f38ddef084a9ce6fe1060d51cd45ad3d3cbceb61) | 在临时 Linux 运行器的回环地址提供真实 OCI 仓库 | [Apache-2.0](https://github.com/distribution/distribution/blob/f38ddef084a9ce6fe1060d51cd45ad3d3cbceb61/LICENSE) |

按 [Docker Hub OCI 说明](https://docs.docker.com/docker-hub/repos/manage/hub-images/oci-artifacts/)保存 ZIP。[传输程序](ci/kernel_store.py)将清单中的文件名和层摘要逐项与 Git 清单或独立的 Actions 校验记录比较，再按已读清单的摘要拉取并逐文件复查。访问私有仓库的令牌使用 [Actions Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)，ORAS 通过标准输入登录，配置只在运行器临时目录中保留。临时仓库测试不使用 Docker Hub 令牌。

[临时仓库的认证测试](tests/kernel_tls.py)采用 [Distribution 的 TLS 和 htpasswd 配置](https://github.com/distribution/distribution/blob/f38ddef084a9ce6fe1060d51cd45ad3d3cbceb61/docs/content/about/configuration.md#htpasswd)。在 Ubuntu 24.04 运行器上使用系统 [OpenSSL](https://github.com/openssl/openssl/blob/openssl-3.0/LICENSE.txt) 命令生成只供本次运行的证书，通过 [Apache HTTP Server 的 htpasswd](https://httpd.apache.org/docs/2.4/programs/htpasswd.html) 从标准输入生成临时用户记录。两个工具均采用 Apache-2.0，只用于测试，不进入浏览内核、链接包或开发包。

## 三端开发构建的复核材料

[运行 52902402661](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52902402661)复核了 `9403ab0` 的 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899854370)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899824246) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899842745) 开发包。三份 ZIP 和各自程序的摘要、大小及下载入口与 README 一致，Android 的三个包内文件与下表一致。工作流还核对了 76 份编译清单、118 份文本和 41 份去重的文件头声明。登录 GitHub 后可[下载复核 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52902402661/artifacts/18304247178)，SHA-256 为 `c054fab95801cc4f29da49c6ef4ddc5ee9303cabbfdc522d1271e0d7cdd2e9d1`，预计北京时间 2027-01-30 12:37 到期。

上版[运行 52878999698](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878999698)复核了 [Windows `38a91f6`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52876887692)、[Linux `38a91f6`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52876877423) 和 [Android `38a91f6`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52876864717) 开发包。登录 GitHub 后可[下载复核 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878999698/artifacts/18294151713)，SHA-256 为 `a740f3c334dcb8578c4ce661bfa251bf4e2b6477d67564621b5a94c93864516f`，预计北京时间 2027-01-30 09:31 到期。

[Android 安装版本 12](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900594693) 运行前记录了开发 APK 内下列文件的大小和 SHA-256。DEX 包含 `DavCertificate`、`AttachmentTransfer`、`Pages$LeavePlan`、`UploadSelection`、`Pages$Selection`、`Pages$DocumentRead`、`Browser$SystemRoots`、`Browser$DocumentPicker`、`Browser$DocumentAccess`、`Browser$UploadAccess`、`Browser$DocumentGrant` 十一个类名、`requestNavigation`、`confirmForm`、`answerForm`、`loadRoots`、`pageTrust`、`pageCookies`、`pageStorage`、`createSocketPair`、`serveCookies`、`serveStorage`、`shareReadOnly`、`receiveUpload`、`acquireUnstableContentProviderClient`、`openAssetFile`、`stopSelfResult` 方法名和“选择文件上传”“取消读取”“重新提交表单？”提示、`navigationRevision` 字段名、“重试保存”“仍然关闭”“仍然退出”三个操作的文字、启动重试标记、线程名 `PageCookies`、`PageStorage` 及 `MiniBrowserFrames`、`MiniBrowserHeap` 两个诊断标记，未检出主动退出、延迟退出、附件故障注入、压缩延迟、测试输入法和测试文档服务的六个已知标记，也未检出 `takePersistableUriPermission`。此检查用于区分当前的普通包和[临时测试副本](ci/android-test-copy.sh)，只覆盖指定字符串，无法证明不存在其他测试代码。

复核记录确认 Android 的重编清单包含[页面证书补丁](ci/android_page_trust.py)涉及的三个源码文件。剥离符号前的清单中各有一个 `mmbPageTrust` 和 `Browser.shareReadOnly` 定义。普通 APK 中的原生库含 `mini-readonly` 标记，未检出 `MMB_CA_FILE` 和 `roots.pem` 字符串。DEX 保留[清理旧文件](android/Browser.java)使用的两个文件名。

[持久 Cookie 的通信代码](android/cookie-channel.inc)使用 Android 系统接口和 NDK。Android 14 的 [createSocketPair](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/core/java/android/os/ParcelFileDescriptor.java#L539-L550) 创建一对本地流式套接字。[getFd](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/core/java/android/os/ParcelFileDescriptor.java#L738-L755) 借出描述符，所有权仍归 Java 的 `ParcelFileDescriptor`。应用只在绑定页面时传递一次端点。每块最多 256 KiB，开始通信后每端按 5 秒期限收发。等待下一次请求时不计时，读写套接字时不持文件锁。

[网页存储](android/storage-channel.inc)在同一次页面绑定中另传一个端点，与 Cookie 共用[传输实现](android/channel-io.inc)，收发一轮请求的期限为 15 秒。主进程检查文件名和长度，按键合并后再核对配额。锁只覆盖本地文件操作。三端共用[记录格式](core/storage_records.hpp)，在编译时核对固定版 Blink 的[每个存储区 10 MiB 配额](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/third_party/blink/public/mojom/dom_storage/storage_area.mojom#L53)。增加的长度字段不计入网页配额。

[文件管理](core/site_files.cpp)用互斥量串行处理主进程内四个页面的工作线程和管理操作，保留 [F_SETLK 进程级锁](https://man7.org/linux/man-pages/man2/fcntl_locking.2.html)。[复核程序](tests/notices.py)确认 Android 原生库各有一个 `Browser.serveCookies`、`mini::sites::cookieChannel`、`Browser.serveStorage`、`mini::sites::storageChannel`、`mmbStorageChannel` 定义，Linux 有一个 `mini::sites::cookieStore` 定义。相应入口在另一端的清单中均未出现。符号只能说明链接结果。实际写入进程由模拟器中的[持久 Cookie 测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878413929)和[网页存储测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877465617)分别核对。未新增第三方库或系统权限。

| APK 内文件 | 字节数 | SHA-256 |
| --- | ---: | --- |
| `AndroidManifest.xml` | 3,688 | `7f837ff5f60234a322b5953519356c6c14adbcf0dff968ee6800ae05503919e8` |
| `classes.dex` | 126,616 | `8b475f8045c50f1f45c4b192f1e5f9f6ff66f6f9acf0df593db3094cf74fe1ba` |
| `lib/arm64-v8a/libmmb.so` | 95,815,928 | `6c92319845eedff4def2dbf03420d02e64d5e334e130d9836cf2629654028ecd` |

Android 的 [`versionCode`](https://developer.android.com/studio/publish/versioning) 升至 12。与[版本 11 的复核记录](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878999698)相比，DEX 增加 36 字节，清单与 ARM64 库大小不变，三个文件的摘要都已改变。完整 APK 仍为 95,891,976 字节。[升级检查](ci/upgrade/apk.py)以完整 APK 摘要确定签名输入，使用 Android Build Tools 35.0.0 的 [apksigner](https://developer.android.com/tools/apksigner)、`aapt` 和 `zipalign` 逐个检查签名证书、包名、版本号及 16 KiB 对齐，并比较重签前后清单、DEX、原生库和可能存在的资源表。上表记录按次签名的原始开发包。

- `provenance.json` 记录开发包和 76 份编译清单的运行、提交和摘要。[复核程序](ci/notices.py)核对三端完整的构建提交，下载 ZIP 并检查摘要，再记录包内唯一文件的名称、大小和 SHA-256。[验收程序](tests/notices.py)核对 README 中的下载链接、版本、文件大小和两组校验值。复核材料不含程序或完整符号表。Windows 使用 20 份内核清单（第 15 号来自修复构建）和 12 份 V8 清单。Linux 和 Android 各有 20 份内核清单、1 份重编清单和 1 份 V8 对象清单。归档内可能有未链接的对象，清单也不覆盖全部头文件和生成数据。
- `notices.json` 索引 118 份文本，包括文件头摘录和外部参照。`components.tsv` 统计去重后的候选源文件。找到许可文件的目录也可能只涵盖嵌套依赖。没有找到独立文本的三个组件列在下表。V8 内的 SipHash 和 inspector_protocol 单独统计。
- Windows 另由 [ci/bridge.py](ci/bridge.py) 重编 21 个直接链接的对象。[ci/pipe_wait.py](ci/pipe_wait.py) 修改了 `mojo_lite.cc` 和 `system/wait.cc`，[ci/site_data.py](ci/site_data.py) 将本项目的[网页存储实现](ci/site-data.inc)接入 `content/browser/DomStorageProviderImpl.cpp`。[ci/link132.py](ci/link132.py) 核对检查程序和 GUI 的链接映射，确认同步读取函数来自 `boundary-10.obj`，网页存储后端来自 `boundary-12.obj`，`StorageNamespace::GetCachedArea` 来自 `boundary-16.obj`。GUI 的文件选择入口来自 `boundary-20.obj`。
- [网页上传](README.md#网页文件上传)使用固定版本的 Blink 表单编码器和 curl。[构建补丁](ci/form_upload.py)修改运行器副本中的 `mbnet/FlattenHTTPBodyElement.h` 与 `mbnet/WebURLLoaderManager.cpp`，跳过长度为零的数据块，并用 [CURLOPT_SEEKFUNCTION](https://curl.se/libcurl/c/CURLOPT_SEEKFUNCTION.html) 从头重读保留的正文。[界面适配](ci/view_defaults.py)补齐 `RendererBlinkPlatformImpl.cpp` 中的文件控件提示和计数。未引入新的第三方库或文件访问权限。
- [系统文件选择](README.md#从系统选择文件上传)通过[适配脚本](ci/file_picker.py)修改运行器上的 `third_party/blink/renderer/core/html/forms/file_input_type.cc` 和 `content/renderer/WebLocalFrameClientImpl.cpp`。[Windows](windows/upload.inc) 使用 `GetOpenFileNameW` 和只读文件映射。[Android](android/UploadSelection.java) 使用 `ACTION_OPEN_DOCUMENT` 和只读共享内存。Android 原生库各含一个 `mmbPendingFiles`、`mmbAnswerFiles`、`mmbInvalidateFiles` 定义和 `Browser.shareReadOnly`、`Browser.receiveUpload` 两个 JNI 入口，Linux 均无这些符号。未新增第三方库或应用权限。
- [Windows 上传读取线程](windows/upload.inc)以 [ReadFile](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-readfile) 分块读取。取消时先撤销交付，再用 [CancelSynchronousIo](https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-cancelsynchronousio) 请求中止读操作。受[设备和驱动的取消支持](https://learn.microsoft.com/en-us/windows/win32/fileio/canceling-pending-i-o-operations)限制，工作线程可能稍后才返回。此项只使用系统 API 和 C++ 标准库。
- [Android 上传读取](android/UploadSelection.java)使用 [CancellationSignal](https://developer.android.com/reference/android/os/CancellationSignal) 请求取消查询和打开操作。打开后的流由 [AssetFileDescriptor](https://developer.android.com/reference/android/content/res/AssetFileDescriptor) 处理文件片段，[Os.poll](https://developer.android.com/reference/android/system/Os#poll(android.system.StructPollfd%5B%5D,%20int)) 每次最多等 200 毫秒再检查取消状态。文档服务报告可靠管道错误时丢弃整批文件。仅在 Actions 模拟器上安装自研[测试文档服务](ci/documents/)，开发包未添加权限或第三方库。
- Android 14 的 [ContentResolver](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/core/java/android/content/ContentResolver.java#L1858) 将只读打开转为通配类型请求。[DocumentsProvider](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/core/java/android/provider/DocumentsProvider.java#L1455-L1458) 处理该请求时没有转发取消信号。安装版本 7 使用 [ContentProviderClient.openAssetFile](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/core/java/android/content/ContentProviderClient.java#L492-L506) 直接打开用户授权的 URI，[系统文档服务](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/core/java/android/provider/DocumentsProvider.java#L1358-L1363) 据此将信号传至 `openDocument`。 相关 API 已列入 [Android 8.0 的公开接口](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-8.0.0_r1/api/current.txt)，实际运行覆盖 Android 14 模拟器。
- [表单历史](README.md#重新提交表单)使用固定树的 Blink `HistoryItem`，[控制器适配](ci/view_defaults.py)直接复制内存条目。[导航适配](ci/form_navigation.py)在页面进程保留待确认请求，沿用三端已有的网络加载器。Linux 和 Android 的重编清单都包含 `content/browser/PageNavController.cpp`、`content/renderer/WebLocalFrameClientImpl.cpp` 和 `mbnet/LoaderFactoryImpl.cpp`。ELF 符号表均包含一个 `mmbPendingForm` 定义，只有 Android 包含 `mmbAnswerForm`。Windows 的重提行为由[原生界面测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52814756496)验证。未新增第三方依赖。
- [跨站嵌入页存储分区](README.md#跨站嵌入页存储分区)修改运行器副本的 `third_party/blink/renderer/modules/storage/storage_namespace.cc`。复用 Blink 的 [BlinkSchemefulSite](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/third_party/blink/renderer/platform/network/blink_schemeful_site.h) 和祖先链标志区分顶层网站。第一方沿用原文件名。嵌入分区的文件名在来源后加 `p` 和顶层网站序列化结果的 SHA-256 小写十六进制值。摘要由已有的源码构建版 OpenSSL 计算，只用来区分文件，不加密内容。带随机标识的临时存储区和顶层来源不透明的存储区不落盘。
- [嵌入页跨标签更新](README.md#嵌入页跨标签更新)复用同一套 OpenSSL 实现，取完整分区文件名的 SHA-256 作为通知标识，文件名和磁盘格式不变。[页面进程](core/site_updates.hpp)登记标识，成功提交后报告标识、写入页网址和清空标志。[Windows](windows/main.cpp) 和 [Android](android/Pages.java) 按标识转发。接收页再核对来源并读取自己的文件。[本次复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52786936893)在 Android 原生库中各找到一个 `mmbWatchStorage` 和 `mmbRefreshStorage` 定义，Linux CLI 中均未找到。没有增加第三方依赖。
- [网站数据保存提示](README.md#网站数据未保存)沿用固定版本 Blink 的[每个存储区 10 MiB 配额](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/third_party/blink/public/mojom/dom_storage/storage_area.mojom#L53)、[UTF-16 计量规则](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/third_party/blink/renderer/modules/storage/storage_area_map.cc#L12)和[微任务检查点](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/third_party/blink/renderer/modules/storage/cached_storage_area.cc#L122)。[Windows GUI 链接检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779595049/job/163364800130)确认 `mmbStorageStatus` 和 `mmbRetryStorage` 均来自 `boundary-12.obj`。Linux 和 Android 的[符号复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52786936893)在各自的 ELF 中均找到一个 `mmbStorageStatus` 定义，只有 Android 包含 `mmbRetryStorage`。手动重试使用原有的页面进程通信机制，由 Blink 线程处理当前标签中仍有效的失败项。没有增加第三方库。
- [WebSocket 发送队列](ci/websocket_transport.py)复用固定树中的 Blink `FileReaderLoader`。[组合切片](ci/blob_slices.py)由 `content/renderer/BlobRegistryImpl.cpp` 读取。Windows 的检查程序和 GUI 均从 `boundary-9.obj` 链接异步读取器，从 `boundary-14.obj` 链接注册表。Linux 和 Android 复核了这两个源文件的重编清单及最终符号 `WebSocketChannelCurl::BlobLoader::DidFinishLoading` 和 `BlobEntry::read`，没有新增第三方库。
- [ci/windows_menu.py](ci/windows_menu.py) 在运行器的固定源码副本中修改 `content/ui/ContextMeun.h`。隐藏菜单初始化时不再请求前台，保留右击时调用的 `TrackPopupMenuEx`。重编 `content/browser/LocalFrameHostImpl.cpp` 后，检查程序和 GUI 的链接映射均确认 `ShowContextMenu@LocalFrameHostImpl` 来自 `boundary-15.obj`。[Windows GUI 构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779595049)还确认了页面可见性实现来自 `boundary-1.obj`。
- [页面文件权限](windows/page_access.hpp)使用 Windows 令牌和访问列表 API。[证书读取](windows/page_trust.hpp)使用已有的系统库 Crypt32 解析及重新编码公开证书。[TLS 补丁](ci/tls_defaults.py)在固定副本的 `WebURLLoaderManager.cpp`、`WebURLLoaderManagerUtil.cpp` 和 `websocket/SocketStreamHandleCurl.cpp` 对接静态 curl 的内存证书接口。[构建记录](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779595049/job/163364800130)确认 GUI 中的 `mmbPageTrust` 来自 `boundary-3.obj`。没有引入额外的预制库或系统 DLL。
- Linux、Android 已按开发包运行号确认重编清单包含 `mojo_lite.cc`、`system/wait.cc`、`storage_namespace.cc`、`content/browser/DomStorageProviderImpl.cpp` 和 `content/browser/MbWebview.cpp`。两端的 ELF 符号表均包含 `StorageNamespace::GetCachedArea`。三端均在运行器副本的 `MbWebview.cpp` 中[调整了网页缩放](ci/view_defaults.py)，只将配置倍率应用到布局。三端宿主另行编译本项目的 [core/site_files.cpp](core/site_files.cpp)，用于列出和清理本地存储，管理配置目录中的持久 Cookie。Windows 的[令牌和文件权限](windows/page_integrity.hpp)及[窗口挂载](windows/channel.hpp)使用 Windows 系统 API，未新增第三方库。宿主源码不计入上述内核分片。
- [Cookie 适配脚本](ci/cookie_adapter.py)修改固定源码副本中的 `mbnet/cookies/WebCookieJarCurlImpl.cpp` 与 `mbnet/WebURLLoaderManager.cpp`，沿用已有的 [Chromium Cookie 解析器](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/net/cookies/canonical_cookie.cc)和 [curl 存储实现](https://github.com/curl/curl/blob/e84766b621302deca6061aa5687a24e73bfaabbe/lib/cookie.c)，没有引入额外依赖。内核启用内存存储，三端宿主注册[本地持久化回调](core/cookie_store.inc)。Windows 的两个链接映射均确认脚本写入函数来自 `boundary-13.obj`。GUI 映射还核对同一对象的 `mmbCookieProfile`。Linux 和 Android 的重编清单均包含这两个源码文件，ELF 符号复核检查 `WebCookieJarImpl::setCookiesFromDOM` 和 `mmbCookieProfile`。两端程序还各自包含一个 `mini::sites::cookieScopes` 和一个 `mini::sites::eraseCookieScope` 定义。Windows 宿主在替换部分清理后的记录前，为临时文件设置与网页存储相同的权限和低完整性标签。[界面与读写验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780702446)确认其他范围的记录仍然可以更新。
- [跨站 Cookie 访问](README.md#跨站嵌入和-cookie)复用 Blink 的 [Document::SiteForCookies](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/third_party/blink/renderer/core/dom/document.cc#L6083) 和 [net::SiteForCookies](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/net/cookies/site_for_cookies.cc)。子框架从父文档取得站点上下文。脚本、Cookie Store 和 WebSocket 访问遵守同一祖先链判断。[Windows 链接映射](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779595049/job/163364800130)验证 `attachCookieTransfer`、`RestrictedCookieManagerImpl::GetCookiesString` 和 `WebSocketHandshake::clientHandshakeMessage` 分别来自 `boundary-13.obj`、`boundary-17.obj` 和 `boundary-18.obj`。两端 ELF 重编清单均含这三个实现文件，符号表各有一个网络入口、两个 `GetCookiesString` 重载和一个握手定义。Linux 的握手方法返回 `std::string`，链接名称带 `B5cxx11`，Android 无此标记。[复核代码](ci/notices.py)按两种形式匹配完整的无参数 `const` 函数定义。
- [传输适配](ci/cookie-transfer.inc)使用固定版本 curl 的 [CURLOPT_PREREQFUNCTION](https://github.com/curl/curl/blob/e84766b621302deca6061aa5687a24e73bfaabbe/docs/libcurl/opts/CURLOPT_PREREQFUNCTION.md) 在每次 HTTP 请求发出前确认目标和凭据模式。每个任务使用单独的临时库。回调通过同线程的空闲句柄更新临时库，避免在传输过程中给活动句柄[重新设置选项](https://github.com/curl/curl/blob/e84766b621302deca6061aa5687a24e73bfaabbe/docs/libcurl/curl_easy_setopt.md)。允许写入的响应经内核解析后合入本机记录。重定向时通过 [CURLINFO_EFFECTIVE_METHOD](https://curl.se/libcurl/c/CURLINFO_EFFECTIVE_METHOD.html) 读取当前请求方法。
- [顶层导航](README.md#顶层导航和-samesite)参考 [IETF 的 RFC 6265bis 第 22 版草案](https://www.ietf.org/archive/id/draft-ietf-httpbis-rfc6265bis-22.txt)第 5.6.7、5.7 和 5.8.3 节。原生地址输入在请求附加数据中标记，网页发起的导航使用 Blink 提供的发起方来源。Linux 与 Android 的 ELF 符号表各有一个 `content::markHostNavigation` 定义。curl 的七列记录不含 SameSite，[适配层](ci/cookie-adapter.inc)在共享锁内另存策略，[持久化回调](core/cookie_store.inc)把 `S`、`L` 或 `N` 与制表符放在每条记录前，文件标记为 `MMBC2`。旧的 `MMBC1` 按 Strict 读入。未引入额外依赖。
- [刷新操作](README.md#刷新前进后退与重新访问)参考同一草案第 5.2 和 8.8.5 节。固定版本的 [Blink](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/third_party/blink/renderer/core/loader/frame_loader.cc)区分宿主和网页发起的刷新。[适配脚本](ci/cookie_adapter.py)在 `mbnet/LoaderFactoryImpl.cpp` 逐跳记录跨站情况，提交顶层文档时通过 `WebDocumentLoader::ExtraData` 保存标记。原生刷新只读取当前文档的标记，地址栏重新访问独立判断。[Windows 检查程序与 GUI](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779595049/job/163364800130)的链接映射均将 `BodyLoaderClient::WillFollowRedirect` 和 `BodyLoaderClient::DidStartLoadingResponseBody` 定位到 `boundary-19.obj`。Linux 和 Android 的[符号复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52786936893)还检查了 `CrossSiteDocument::Clone`，两个平台的三个函数均各有一个定义。
- Android 另核对了五个重编文件。`content/viz/OffscreenDisplayClient.cpp` 使用本项目的[画面队列](core/frame.hpp)。原生库的符号表中 `mmb_net_compress2` 和 `mmb_net_uncompress` 各有一个函数定义。`mbvip/core/mb.cpp` 和 `content/renderer/PlatformEventHandler.cpp` 接入本项目的[输入法](ci/android-editing.inc)、[滚动与双指手势](ci/android-scroll.inc)。[Android 补丁](ci/elf_revision.py)在 `third_party/blink/common/input/web_gesture_event.cc` 保持触屏缩放和平移的先后顺序，在 `third_party/blink/renderer/core/frame/visual_viewport.cc` 处理新文档首次读倍率时尚未完成的布局，并在 `MbWebview.cpp` 将用户设定的布局倍率与设备显示倍率分开。
- [Android 后台脚本回收](ci/android-heap.inc)只追加到运行器的 Android `MbWebview.cpp` 副本。复核的 Android ELF 中有一个 `mmbTrimHiddenHeap` 定义，Linux 中没有。该函数调用固定树中 [V8 的低内存通知](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/v8/src/api/api.cc#L10259)，没有增加第三方库。系统通知等级依据 [AOSP 的 ComponentCallbacks2](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-15.0.0_r1/core/java/android/content/ComponentCallbacks2.java)。[模拟器检查](tests/android_ui.py)使用 Android 14 的 [am send-trim-memory](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/services/core/java/com/android/server/am/ActivityManagerShellCommand.java)，[系统服务](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-14.0.0_r1/services/core/java/com/android/server/am/ActivityManagerService.java)对前台进程允许注入的等级有限制。
- `comparison.tsv` 逐文件对照三端清单的路径并集，比较平台补丁应用前的原始字节。差异可能包含换行或格式变化。`path_match` 的 `same_path`、`candidate`、`unresolved` 分别表示同名路径、异名候选和缺少参照。下表的字节比较和声明比较均含候选。`headers/` 按 SHA-256 去重，收录了 41 份文件开头的声明。

| 组件及比对依据 | 同路径 | 异名候选 | 缺少参照 | 全文字节相同 | 全文字节不同 | 首段声明相同 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Chromium DEPS](https://github.com/chromium/chromium/blob/c252d6a429e2ccfd21d062e643983b145e8bf0a7/DEPS) 对应的 [V8](https://github.com/v8/v8/tree/625e932f21c984db3f9fba8b56b9afa4e977994c) | 1,007 | 9 | 1 | 1 | 1,015 | 1,016 |
| [Chromium 组件记录](https://github.com/chromium/chromium/blob/c252d6a429e2ccfd21d062e643983b145e8bf0a7/third_party/abseil-cpp/README.chromium) 对应的 [Abseil](https://github.com/abseil/abseil-cpp/tree/4794821d8b081c66829b40a6b3608616b35be9d2) | 7 | 1 | 0 | 0 | 8 | 8 |
| MiniBlink 版本头对应的 [libuv 1.50.0](https://github.com/libuv/libuv/tree/8fb9cb919489a48880680a56efecff6a7dfb4504) | 36 | 0 | 0 | 0 | 36 | 36 |

1,061 个路径中，1,050 个能按同路径比对，10 个仅有[异名候选](ci/notices.py)。唯一缺少参照的 [default-platform-wrap.cc](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/v8/src/libplatform/default-platform-wrap.cc) 在文件开头没有许可或版权声明，指定 V8 版本中也没有同名文件，需要另查来源及适用许可。异名匹配不能证明来源，首段声明一致也不能证明实现一致。标为 `comparison_only` 的外部许可只供比对。

在固定源码中，[electron/nodeblink.cpp](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/electron/nodeblink.cpp#L156) 调用该包装类。Linux CLI 和 Android JNI 在移除符号前的清单都含 `mbCreateWebView`，均未匹配到 `DefaultPlatformWrap` 和 `nodeCreateDefaultPlatform`，两端各匹配到一个 `mini::sites::list` 和一个 `mini::sites::erase` 定义，仅 Android 匹配到 `mmbPageVisible` 和 `Browser.siteData` 的 JNI 入口。按完整 C 符号名检查，Android 的 `mmbScroll`、`mmbPinch` 和 `mmbEdit` 各有一个文本段定义，Linux 三项均为零。复核材料保留这两份符号清单的来源、摘要和名称匹配次数。名称检查不能排除内联或其他改名的代码，也未覆盖 Windows 的完整链接映射。

重跑[许可工作流](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/notices.yml)前确认基线归档或原始分片、开发包、诊断和符号清单仍可下载。更换开发包或分片时，需要同步更新 [ci/notices.py](ci/notices.py) 的构建号、修订和来源，以及 [tests/notices.py](tests/notices.py) 的对应检查。[运行 52835821477](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52835821477)增加了对本文 APK 成员表的逐行核对。更换 APK 时也需同步更新上表，成员大小及摘要可在工作流日志的 `APK member` 行查看。旧材料仅适用于上述构建。

## 如何核查

- 参考目录 `ref/` 不进入 Actions。构建在运行器重新获取固定修订，移除上游对象文件、实现库和二进制启动资源。保留可读的生成 C++、头文件和 IDL。49 的媒体验证和 InjectTool 不进入 132 浏览器。
- [curl 发布标签](https://github.com/curl/curl/releases/tag/curl-8_24_0)对应的 [curlver.h](https://github.com/curl/curl/blob/e84766b621302deca6061aa5687a24e73bfaabbe/include/curl/curlver.h) 保留了 `8.24.0-DEV` 字符串，版本号为 `0x081800`。三端直接构建该 Git 修订。`tests/network.c` 检查实际链接版本、解码器和协议列表，预期仅有 HTTP、HTTPS、WS、WSS。网页 WebSocket 交互由 `tests/realtime.py` 独立验证。
- Windows 每个静态库有对应的源码列表。链接前检查 20 个分片的网络输入摘要并排除 132 内含的 curl 与 OpenSSL 实现。`ci/link132.py` 用链接映射核对 curl、TLS、加密和两个解码器的符号来源，另检查直接导入的系统 DLL。[Windows 构建 52582792201](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52582792201) 的页面检查程序和 GUI 均通过。系统 IP Helper 库 `iphlpapi.dll` 仅允许本次确认的网络接口信息查询 `GetIfEntry`。检查不覆盖运行时按名称加载的所有模块。
- 页面权限限制使用系统接口。Windows 的[启动器](windows/process.inc)通过系统的 `advapi32` 创建受限令牌及页面进程，并由作业对象限制进程数。Linux 的[规则](linux/page_files.hpp)使用 Landlock 系统调用，按[内核 v6.12 的 UAPI 定义](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/landlock.h)和运行时 ABI 决定传入的字段。两端均未增加第三方实现库。
- ELF 的 `port-source-inventory` 包含选取及排除项。各分片 `part*.txt` 按归档顺序列出成功编译的源文件，V8 的 `members.tsv` 映射对象及来源。归档可以包含被链接器剔除的代码。内核链接时拒绝未解析符号，Linux CLI 拒绝 ELF 解释器和 NEEDED 项。
- Android 仅允许链接 libc、libm、libdl、liblog、libandroid 和 libjnigraphics。Java 代码使用平台控件和本项目 JNI 入口。编译器、SDK、宿主系统、模拟器、UPX 与 GitHub Actions 属于构建或验证工具。
- 开发包尚未完成开源许可与版本审核。正式发布前要按链接映射复核嵌套和仅头文件依赖，准备许可、修改记录、对应源码和必要的重新链接材料。页面分进程可以限制崩溃影响，仍需逐端验证渲染进程的文件、网络及其他系统权限。

# Features

## 目的
从固定的 MiniBlink 132 源码构建内核，让 Windows 原生浏览器、Linux 静态 CLI 和 Android 应用共用配置与网络行为。MiniBlink 49 用于旧工程依赖对照。当前重点是验证实际浏览、文件和同步操作，并明确日常使用前的限制。

## 状态规则
implemented 表示该项的指定验证已通过。in progress 表示尚缺验证或实现。planned 表示未开始。deferred 表示暂缓。

## 最近的兼容性验证

- **网页生成文件上传 · implemented**　[适配代码](ci/form_upload.py)跳过多段正文中的空数据块，保留空文件的表单头和后续字段。三端的[真实 HTTP 测试](tests/uploads.py)覆盖零字节文件、File、FormData、多文件控件、连续 308 和 307 重定向、刷新与后退。Windows 与 Android 取消后不重发，明确确认才发送相同正文。Linux 保留首次回执。详见[范围与运行记录](README.md#网页文件上传)。
- **系统选择文件上传 · implemented**　[内核适配](ci/file_picker.py)只接受用户在顶层 HTTP(S) 页面发起的选择。[Windows](windows/upload.inc) 和 [Android](android/UploadSelection.java) 向原标签传递文件名和数据，上限为 16 个文件、合计 16 MiB。[两端回归](README.md#从系统选择文件上传)验证了单选、多选、取消、超限、控件被替换和页面跳转。暂不支持目录、拍照和按 `accept` 筛选。
- **Windows 后台读取上传文件 · implemented**　[读取线程](windows/upload.inc)分块读取所选文件并在后台准备匿名映射。用户可取消，超过 30 秒自动放弃。切换标签和导航会使旧结果失效。[字节锁回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837880208)核对了 16 MiB 上限、取消后保留原选择、重新选择和退出。网络共享与失去响应的存储驱动仍待验证。

- **顶层表单重提 · implemented**　[历史控制器](ci/view_defaults.py)直接复制内存中的历史条目。[内核适配](ci/form_navigation.py)将需要重发的 POST 留在页面进程，Windows 和 Android 用户取消后留在当前页面，Linux 非交互模式保留首次回执。[回环测试](tests/form_history.py)已验证刷新、前进后退、跨站偏好、301、302、303、307、308 重定向以及页面跳转后原确认失效。[文件上传测试](tests/uploads.py)另验证含内存文件的表单。子框架和真实交易流程仍待验证。

- **Android 覆盖安装 · implemented**　[升级验证](tests/android_upgrade.py)在 Android 14 模拟器分别用同一临时证书从[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833899798) 和[版本 4](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833888446) 覆盖安装版本 5，验证保留主页、缩放、书签、持久偏好和网页草稿。两轮各核对 8 次请求，旧版 MMBC1 偏好按 Strict 迁移，MMBC2 的 Lax 策略保留。签名不一致和降级时系统拒绝安装，重开仍能读到数据。下载表中的开发包仍按次签名。
- **Android 固定签名 · in progress**　[手动工作流](.github/workflows/android-ui.yml)可在升级测试通过后单独签署[已复核的新版](ci/upgrade/apk.py)，不接受自行上传的安装包。[配置和使用限制](README.md#android-覆盖安装与数据保留)列出签名配置、下载有效期和数据迁移边界。长期密钥签署、真机覆盖安装与正式分发仍待验证。

- **顶层导航与 SameSite · implemented**　[导航适配](ci/cookie_adapter.py)区分地址栏访问和网页发起的导航。[每一跳](ci/cookie-transfer.inc)按站点、请求方法和重定向链筛选记录。三端已用[阅读偏好](README.md#顶层导航和-samesite)验证直接访问、跨站链接、表单和 302、303、307 跳转。未标明策略的记录按 Lax 处理，None 要求 Secure。
- **刷新与页面重开 · implemented**　[导航适配](ci/cookie_adapter.py)在提交顶层文档时记录此前是否跨站。原生刷新保留该判定，脚本刷新和地址栏重新访问各自判断。[回归](tests/cookie_history.py)在 Windows、Android 14 模拟器各检查 19 次请求，Linux 用三个进程检查 9 次。重开后只读到持久偏好。

- **跨站嵌入时隔离普通 Cookie · implemented**　脚本和网络按协议、站点及祖先链判断。跨站子框架不能使用或覆盖网站的普通偏好，[传输层](ci/cookie-transfer.inc)逐次复查重定向和 Fetch 凭据模式，WebSocket 握手保留符合条件的 `HttpOnly` 记录。三端各通过 [35 次请求](README.md#跨站嵌入和-cookie)，Linux 另验证 HTTPS 主站、子域和跨协议嵌入。当前不保存 `Partitioned` 记录。
- **三端内核缓存 · implemented**　[构建指纹](ci/engine_cache.py)覆盖平台、工具链、基线、内核补丁和共享头文件。命中后仍按当前提交链接应用并执行平台检查。三端通过[强制重编、首次生成和缓存复用](README.md#内核缓存实测)。更换上游源码、公共 ABI、基础编译选项或依赖时仍需全量构建和复核基线。
- **内核复用预检 · implemented**　[只读工作流](.github/workflows/kernel-readiness.yml)在三端构建环境计算当前指纹，说明 `auto` 的读取顺序，列出匹配构建、已复核构建和基线的保留时间。缺少令牌却启用了自动发布时给出提示。[文件变化测试](tests/kernel_fingerprint.py)在临时副本核对界面、内核、工作流和各平台基线的改动。预检与恢复共用[归档选择逻辑](ci/kernel_store.py)。[预检](README.md#构建前检查可复用的内核)只读 Actions 元数据和校验记录，私有仓库和 ZIP 内容另行验证。
- **长期复用内核 · implemented**　[校验记录](ci/oci/receipts.py)将平台、基线、构建指纹和完整 ZIP 摘要关联起来。在 Git 中固定记录并上传对应的链接包后，可在 Actions 归档过期时继续验证并复用。相同输入再次编译时按摘要区分产物。手动导入在选定的成功构建内核对原始记录与链接包，同一指纹后来产生新包也可复核旧包。
- **私有 Docker Hub 缓存 · in progress**　[归档与发布](README.md#可选的-docker-hub-私有仓库)可按运行号或 `pinned` 导入三端链接输入。[只读检查](.github/workflows/verify-kernel-hub.yml)独立恢复链接包和基线，不使用 Actions 归档。[三端实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52836032827)验证了临时 OCI 仓库以及未配置令牌时直接从 Actions 下载。[OCI 不可达时](tests/kernel_fallback.py)，`auto` 已验证从 Actions 下载链接包和基线，`hub` 对已固定的包停止读取。私有仓库的登录、上传和回读仍待验证。默认不发布。
- **Windows 键盘与焦点 · implemented**　[窗口和网页控件](README.md#windows-键盘与焦点)在导航、切换标签和还原窗口后恢复输入。慢页面返回时保留正在编辑的地址，后台准备右键菜单时保留前台焦点。已验证系统合成按键和 Unicode 文本，实体键盘与拼音输入法待测。
- **网站阅读偏好 · implemented**　脚本写入时使用内核的 `CanonicalCookie` 解析器，[适配代码](ci/cookie-adapter.inc)向 curl 传递主机范围、路径和过期时间。三端已通过[同一页面及连续翻页](README.md#网站阅读偏好)的第一方偏好更新和删除。
- **持久 Cookie · in progress**　[本机文件](core/cookie_store.inc)按配置目录保存，分别合并各页面进程的改动。会话记录留在对应进程。Windows 和 Android 的“网站数据”可逐组或全部清理。Linux 用 `--cookie-scopes` 列出范围，用 `--clear-cookie-scope` 精确清理一组，`--clear-persistent-cookies` 清除全部。[清理范围和使用限制](README.md#保存和清除持久-cookie)与逐站清理 `localStorage` 分开说明。`MMBC2` 明文保存策略，`MMBC1` 的有效记录按 Strict 迁移。已验证顶层表单重提。分区 Cookie、子框架表单、复杂历史恢复和完整登录流程仍待验证。
- **按范围清理持久 Cookie · implemented**　[共享管理接口](core/site_files.cpp)按主机和是否包含子域分组，仅返回范围及有效条数。确认清理时持锁重读最新文件，保留其他组的有效记录。[Windows 窗口](windows/site_files.inc)、[Android 原生界面](android/Browser.java)和 [Linux CLI](linux/command.cpp) 已通过[双主机读写](tests/preference_profile.py)。[父域与子域](tests/cookie_scopes.py)跨端口验证在 Linux 完成。

- **网页缩放 · implemented**　Windows 启动时读取配置，Linux 使用 `--zoom`，两端均按可见视口验证 50%、75%、100%、125% 和 300%。Android 14 模拟器通过菜单验证 125%、75% 和恢复 100%。[三端数据](README.md#网页缩放)覆盖设置后的实际显示范围。
- **Android 触摸滚动 · implemented**　[网页视图](android/Browser.java)按位图比例换算两轴位移，补齐单指抬起时尚未报告的移动，点按停止惯性。切页、导航、尺寸和窗口焦点变化会结束手势。[NDK 适配](ci/android-scroll.inc)给 Blink 发送一次开始、连续更新和一次结束。已验证嵌套区域、反向拖动、菜单缩放、缺少移动事件和切换标签。真机流畅度和拖放待测。
- **Android 双指缩放 · implemented**　[双指手势](README.md#双指缩放与平移)只放大当前页的可见区域。张开双指时可同时移动焦点，等距拖动可平移，合拢可缩回。菜单倍率决定布局，新文档不继承上一页的临时放大。ARM64 独立程序和 Android 14 模拟器已验证，真机手感和不同设备上的表现待测。
- **逐站管理本地存储 · implemented**　[共享文件管理](core/site_files.cpp)按协议、主机和端口汇总本机 `localStorage` 文件。Windows 和 Android 通过“网站数据”确认清理，Linux 提供 `--site-data` 和 `--clear-site-data`。同一来源的各分区一并删除，保留其他来源、标签会话和书签。仅核对文件名和格式标记，多文件清理可能部分失败。[操作说明](README.md#查看或清除一个网站的本地存储)
- **开发包复核 · implemented**　[开发包表](README.md#010-dev-开发包)列出当前版本、体积和下载地址。[复核材料](DEPENDENCIES.md#三端开发构建的复核材料)包含对应提交、源码清单、包及文件摘要，另核对 APK 的清单、DEX、原生库和已知测试标记。下方历史构建体积只用于追溯。签名、稳定分发和许可工作仍在进行。
- **Android 手动休眠 · implemented**　[标签管理](android/Pages.java)和[原生界面](android/Browser.java)允许用户确认释放后台网页的进程。保留标签、标题和地址，未保存的表单、脚本状态和页内历史会丢失。确认时跳过已换地址、加载中、有附件待处理或网站数据待补写的标签。选回后需要手动重新访问。模拟器已验证，真机内存和恢复耗时待测。
- **后台页面 · implemented**　Windows 最小化、Android Activity 停止显示以及两端切换标签时，宿主通知 Blink 更新文档可见性并暂停合成。回到前台后原有动画继续，同源标签仍能收取存储事件。未承诺暂停所有定时器或网络请求。
- **Android 多页资源 · in progress**　[页面服务](android/PageService.java)断开画面 1 秒后尝试[压缩最后一帧](README.md#android-后台位图压缩)，保留页面进程，不写入文件。`suite=frames` 核对双页像素和交互，`suite=frameheap` 在临时副本的同一组进程中比较压缩前后的原生堆分配。文档持续隐藏 15 秒后，按 V8 已用堆或外部内存的 16 MiB 阈值[回收脚本内存](README.md#android-后台脚本内存)。`suite=pageheap` 核对前台保护、隐藏页压力回收、快速切回和按 Home 键后的应用恢复。`suite=memory` 对照模拟器 APK 的常驻和换出量及 ARM64 运行器上静态 NDK 程序的四进程采样。两种运行环境不同，仍需在真机测量长期占用、内存压力下的行为和切回延迟。
- **网页存储 · in progress**　`localStorage` 在脚本检查点按键合并并写入磁盘，`sessionStorage` 只留在本标签。三端已验证重开和清空。Linux 已验证并发写入与旧数据迁移。Windows 已验证[独立窗口并发写入不同键和重启读回](README.md#windows-验证记录)。Windows 和 Android 在同一宿主的同源标签间发送更新和删除事件，快速连续修改可能合并。网页数据不参与配置同步。Linux 已验证两个进程同时占用剩余配额时只有一次写入成功，另一进程报告警告。Windows 和 Android 已验证同站不同端口的嵌入页分步补写，也验证了两个同源标签争用配额。第三页读到先保存的一项，原页面释放空间后，另一页自动补写。长时间并发编辑仍待验证。
- **跨站嵌入页存储分区 · implemented**　[内核适配](ci/site_data.py)在 Blink 查找缓存前按顶层网站和祖先链选择存储区。[三端验证](README.md#跨站嵌入页存储分区)覆盖两个网站嵌入同一来源、跨站嵌套、同站换端口、重开与清理。界面清理时，页面只检查各自的文件。Linux 另验父子域和 HTTP、HTTPS 区分。Storage Access API 授权行为未验证。
- **嵌入页跨标签更新 · implemented**　[Windows 和 Android](README.md#嵌入页跨标签更新) 在同一嵌入分区的文件提交后通知其他标签。Windows 也支持跨窗口更新。四页测试覆盖双向编辑、删除、清空、会话隔离和重启读回。直接访问同一组件及从其他网站嵌入时都没有收到无关事件。快速写入可能合并，通知积压时可能需要刷新。
- **网站数据保存失败提示 · implemented**　[存储后端](ci/site-data.inc)按页面进程统计未能提交的存储区，保留待补写内容。Windows 和 Android 在标题和标签中提醒，Linux 输出带时间戳的警告。三端已通过[配额边界、写入失败和恢复测试](README.md#网站数据未保存)，Linux、[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52795658358) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52798093298)均已验证空间不足时保留旧稿、清理临时文件及恢复后重启读回。
- **手动重试保存 · implemented**　[Windows 菜单](windows/settings.inc)和 [Android 菜单](android/Browser.java)在所选标签有待写数据时提供重试。命令送达前核对页面进程或标签身份。[存储后端](ci/site-data.inc)在 Blink 线程用弱引用逐项补写，失败时保留提示和内容，成功后通知其他同源标签。已验证文件不可写、恢复后重试、嵌入页和重启读回。网页进程退出后无法补写。
- **关闭前保护网页草稿 · implemented**　[Windows](windows/tabs.inc) 与 [Android](android/Pages.java) 检查还可重试的 `localStorage` 修改，关闭时检查当前标签，退出时包含后台页。可取消、保持页面重试，或明确放弃。若确认期间另一个标签开始报告写入失败，旧确认失效。[两端测试](README.md#网站数据未保存)核对保存失败、恢复后补写、重启和明确放弃。普通表单和系统强制结束不在保护范围内。
- **导航前保护网页草稿 · implemented**　[Windows 窗口](windows/main.cpp)与 [Android 界面](android/Browser.java)在用户主动刷新、前进后退、回主页或打开网址前检查当前标签的待写数据。取消和重试保留原页，只有明确继续才执行当前操作。导航记录有变化时旧确认失效。[两端实测](README.md#网站数据未保存)核对实际请求和重启后的草稿。普通表单和网页自行发起的导航不在保护范围内。
- **Windows 跨窗口更新 · implemented**　[独立窗口](README.md#windows-跨窗口更新)在同一次登录中共用配置目录时，同源页面可接收写入、删除和清空事件。[共享内存](windows/storage_updates.hpp)保留最近 32 条通知，落后时按来源补读。快速更新可能合并，初始化失败时只保证同窗口通知。已验证交替写入、同时修改同一个键及重启读回。多账户和长时间运行待测。
- **页面进程权限 · in progress**　[Linux 页面规则](linux/page_files.hpp)从 Landlock ABI 3 起限制文件读写，ABI 4 起禁止显式 TCP 绑定并支持按目标端口限制连接，ABI 6 起限制跨域信号和抽象 Unix 套接字。Windows [页面启动器](windows/process.inc)使用低完整性受限令牌和每页独立的单进程作业。[额外的访问检查](README.md#windows-页面权限)排除当前用户标识，单独授权网站目录和识别过的记录。Windows 仍可读取授权给共享组的文件及使用网络，Android 的[附件目标文件](README.md#android-保存附件)由主进程写入，页面服务仍共用应用 UID。三端均缺完整沙箱。
- **Linux 页面仅用 TCP · implemented**　[`--tcp-only`](README.md#页面仅用-tcp)让 glibc 通过 TCP 解析域名，在引擎启动前用 [seccomp](linux/page_sockets.hpp) 拒绝新建 UDP 等网络套接字。无法安装时拒绝加载，可叠加 Landlock 目标端口限制。默认关闭，不限制主进程同步、已打开的描述符和出站地址。外部解析器需支持 TCP。
- **Linux 网页地址限制 · implemented**　[`--allow-ip`](README.md#限制页面目标-ip)支持单个地址和网段，最多 64 条不同规则。页面进程[逐个核对 curl 的候选地址](linux/page_ip.hpp)，覆盖 HTTP(S)、跳转、子资源和 WS/WSS。默认不启用。该检查只作用于网页加载器，系统 DNS、宿主 WebDAV 和其他进程级网络接口不在其范围内。
- **同步管道读取 · implemented**　[ci/pipe_wait.py](ci/pipe_wait.py) 修复读取已写完并关闭的 Mojo 数据管道时出现的等待。三端真实管道验证覆盖先写后读、先等后写。Android 在单页连续加载 40 份文档，整段和分段发送模块均返回 40 次回执。旧版多页加载偶尔停顿的原因还未确定。
- **Android 启动与恢复 · in progress**　[标签管理](android/Pages.java)在旧进程退出后才复用同一服务，等候时可取消。退出等待与绑定合计限时 45 秒，内核和内置首页分别限时 90、30 秒。服务已连接但尚未收到首条状态时，进程退出可自动重试一次。已就绪页面退出后只能手动重开。[模拟器验证](README.md#android-14-模拟器验证--1ef2ec6)覆盖普通包连续冷启动及临时副本连续退出。`45ed34c` 的[冷启动测试](README.md#android-冷启动与显示)也曾出现内核就绪前退出，自动重试后收到请求但未读到可见标题。同一 APK 随后通过 16 次冷启动。`8de6889` 也曾连续两次在启动时退出，随后同一 APK 通过[表单复测、8 次冷启动和四页测试](README.md#android-冷启动与显示)。故障原因和真机表现仍待核实。
- **再分发许可 · in progress**　[复核记录](DEPENDENCIES.md)包含 76 份编译清单、118 份文本和 41 份去重的首段声明。V8、Abseil 和 libuv 共 1,061 个候选路径，10 个仅有异名参照，另有一个包装文件没有参照。需要核对实际链接代码、仅头文件依赖及对应的许可和重新链接材料。
- **网络库 · implemented**　三端独立程序校验了同一组 curl、OpenSSL、zlib 和 Brotli 源码的运行时版本。仅启用 HTTP、HTTPS、WS 和 WSS。Windows 的内核分片复用需要匹配网络归档摘要，链接后再用映射表核对实际符号来源。
- **网页通信 · implemented**　[真实网页](README.md#websocket-二进制消息)通过 WS 和 WSS 交换中文和二进制消息。三端均已验证带偏移的视图、组合 Blob、嵌套切片、64 KiB 帧、空消息、缓冲量归零及关闭顺序。Android 14 模拟器在普通包测 WS，临时证书副本测 WSS。文件型 Blob、大消息内存、长时间断线重连和真机待验证。
- **动态文档 · implemented**　Linux CLI 的 `--wait-ms` 在总时限内等待页面脚本，主文档变化时忽略旧回调。回环 HTTP 已通过跳转、外部脚本、样式、图像和 UTF-8 内容验证。
- **HTTPS 和 WebDAV · implemented**　Linux CLI 的两个配置目录已与真实 Apache mod_dav_fs 完成条件读写和冲突恢复。短时弱 ETag 只在重读取得相同内容和强 ETag 后才能用于后续更新。
- **公网兼容性 · in progress**　三端已验证 gzip、deflate 和 Brotli，并能访问 example.org 及 IANA 示例域名说明页。Linux 核对标题与正文，Win32 和 Android 模拟器核对地址与显示标题。复杂应用、登录流程和媒体播放尚未验收。
- **动态应用 · implemented**　三端都已在 HTTP 清单页完成模块导入、Fetch、中文 JSON、Canvas 像素读回、页面内路径切换和一次 POST。Linux 还验证回执正文。外部复杂应用待测。
- **单页导航 · implemented**　三端脚本及 Windows、Android 原生按钮都能前进和后退，不重复下载同一文档。连续创建 55 条历史后最多保留 50 条，回退 49 步再访问新路径时只保留两条。
- **Android 网页输入 · implemented**　[输入连接](android/Browser.java)核对当前标签与焦点，[Blink 适配](ci/android-editing.inc)区分 UTF-16 单元删除与 Unicode 码点删除。ARM64 独立程序已验证光标两侧各删除一个补充字符。Android 14 模拟器已验证英文编辑、滚动、中文组词、候选替换、退格和提交。真机常用输入法和组合表情仍待测试。
- **Android 界面重建 · implemented**　Activity 因旋转重建或从后台返回时保留原有页面服务和网页状态。同一标签可继续编辑地址草稿，退出后不保留。原生画面缓冲支持局部更新、跨行复制和完整刷新，已通过组件和四标签模拟器检查。
- **访问状态与最近访问 · implemented**　桌面和移动端共用 `core/navigation.hpp`。仅在内存保留 32 个不同的已提交地址。Windows 已验证证书错误提示和重试地址。Android 模拟器已验证失败重试、前进后退和列表清空。

## 当前能力
- **配置 · in progress**　共享 C++ 实现 UTF-8 主页、缩放、书签及原子更新。HTTPS WebDAV 支持条件创建和强 ETag 更新。Windows、Linux 与 Android NDK 程序已通过 TLS 文件读写与冲突验证。Android 14 模拟器上，[普通 APK](README.md#android-webdav-同步)通过系统选择器读取单张 PEM 或 DER 格式的 CA，核对指纹后只用于本次同步。临时 Apache 服务已验证创建、更新、冲突保护、拉取和重启恢复。外部部署和真机仍需验证。
- **附件 · implemented**　`core/attachment.hpp` 每次接收一个最多 16 MiB 的主文档附件。Windows 验证了取消和中文路径保存，Android 模拟器通过系统选择器保存，两端各核对 131,072 字节。Linux 验证完整上限、拒绝覆盖、超限和传输中断时不留残缺文件。
- **Android 附件保存 · implemented**　[主进程](android/AttachmentTransfer.java)用匿名管道接收原标签的附件，核对确认的大小、管道结束和成功回执后才写入文档。[模拟器](README.md#android-保存附件)已验证取消、16 MiB 上限和故障后恢复。系统选择器可能创建空文档，写入文档服务时中断仍可能留下部分内容。真机及第三方文档服务待测。
- **多标签 · in progress**　Windows 最多 8 个，Android 最多 4 个。每个视图保留各自的脚本和导航状态。Windows 每页独立运行 MiniBlink，退出后可以重开原地址。Android 在四个私有服务进程中各运行一个视图，前台通过匿名共享内存获取画面。移动端多页内存和长期稳定性还需跟踪。
- **依赖源码构建 · implemented**　`ci/` 和 `tests/` 在 GitHub Actions 从源码构建网络、字体、兼容层和 MinGW 媒体静态库，运行小型链接测试。旧版本仅用于可行性验证，发布前需升级和复查许可。
- **49 MSVC 媒体库 · implemented**　`ci/native-media.sh` 和 `ci/prepare49.py` 在 x86 和 x64 上构建、链接及运行 FFmpeg 静态验证程序。未测试整个 49 内核。
- **132 V8 与 ICU · implemented**　`ci/snapshot.py`、`ci/generate.py` 和 `ci/embed132.py` 从源码生成资源并验证 JavaScript 运算及中文数字格式。完整和精简数据集均通过，精简数据包为 12,425,296 字节。
- **132 Windows x64 内核 · implemented**　`ci/kernel.py` 分组编译其余内核源码，`ci/link132.py` 直接链接，`ci/page-check.cpp` 已验证离线 DOM、标题回调和退出。应用不需要随附内核 DLL，仍依赖 Windows 系统 API。
- **Win32 原型 · in progress**　`windows/main.cpp` 提供版本标题、地址栏和基本导航，已接入配置与后台同步，设置读写及 HTTPS 回归通过。当前开发包 UPX 压缩至 27,951,616 字节，压缩前后的离线窗口检查均通过。真实 HTTP 导航和移除调试函数后的回归检查已通过。下一步验证失败提示、权限和证书错误处理，复查上游依赖及隔离措施。
- **Linux 与 Android 的 V8 静态库 · implemented**　`ci/elf_v8.py`、`ci/elf-link.sh` 和 `ci/elf_archive.py` 为两个目标分别生成快照与内置代码，合并成 `libminiv8.a`。独立静态消费端已在 x64 和 ARM64 运行器通过 JavaScript 和中文格式化验证。Android 使用 NDK 静态 ELF，尚未在设备运行。
- **FreeType 和位图传递 · implemented**　`ci/elf-fonts.sh` 从源码构建 FreeType 2.15.0。两端通过真实字形渲染测试。`core/frame.hpp` 复制、裁剪和合并 32 位像素更新，单帧上限 64 MiB。组件测试静态链接 MiniBlink 视图注册表，覆盖跨线程注销、旧编号、像素传递和缩放，两个平台已验证页面脚本及绘制像素。
- **Linux 与 Android 页面内核 · implemented**　`ci/elf_manifest.py` 分别解析 7,461 和 7,445 个候选路径。`ci/ports.py` 复用 V8 编译宏，每端已编译 26 个关键文件，覆盖 Mojo、渲染、HTML 解析、软件合成、输入、Skia 字体和 epoll。Linux 已通过完整静态链接、页面与网络验证。Android NDK 静态程序通过 ARM64 页面和网络检查，APK 已生成。

- **Linux CLI · implemented**　网页在独立进程执行，主进程计时并校验完整结果。需要 `/proc/self/exe`。支持正文、标题、配置、同步、`--wait-ms`、`--download`、`--version`、`--verison`、`-h`、`-d` 和 `-color`。已全量构建，UPX 后重测通过。
- **Android 界面 · in progress**　原生 Activity、JNI、导航、键盘、文件导入导出和同步已接入。开发 APK 已签名，待系统界面和设备验收。

## 计划功能
- **浏览体验 · in progress**　Android 14 模拟器曾在旋转和后台恢复后关闭标签时退出。已修正两个线程同时更新视图销毁计数以及合成器解除双向引用时的竞争，原崩溃调用栈仍待确认。需要继续测量长期占用，并验证真机输入法、系统文档选择和 WebDAV 交互。
- **发布准备 · in progress**　复核依赖版本和再分发许可，验证页面进程权限边界、真机稳定性、内存及安装体积。完成前仅供开发验证。
- **分发 · in progress**　Linux 提供纯静态可执行文件，检查动态依赖。可由 UPX 处理的可执行文件超过 20 MiB 时压缩并再次测试。单独核对 Windows 系统 DLL 和 Android 平台依赖。
- **macOS · deferred**　保留平台接口，暂缓界面和产物。

## 技术原则
本地仅编辑与审阅。GitHub Actions 完成全部编译和测试。固定上游提交并审查依赖许可。预生成机器码、静态实现库、导入库和系统 API 分别核对。

## 交付顺序
三端已经能从源码构建开发包、执行页面脚本并读写配置。当前适合在可信页面上验证浏览和同步。以下工作决定何时可以扩大使用范围。

1. **页面权限与数据**　验证 Windows 多账户、共享组权限和长时间并行运行，继续收紧 Android 服务权限，核对 Linux 低版本内核的兼容性、网页加载器之外的网络访问以及默认模式下的 UDP 范围。继续验证慢速存储和 Android 真机文档提供方的文件读取、子框架表单重提及复杂历史恢复时的 SameSite 规则、分区 Cookie、缓存、大量嵌入分区同时写入时的通知与恢复、Android 真机空间不足、断电及多标签长期并发编辑时的行为，保持网页数据与可同步配置分离。
2. **日常浏览**　在 Android 真机上测冷启动、连续切换四页、休眠再访问、中文输入及系统文件选择。用独立测试账户验证外部部署的 WebDAV 服务，包括系统证书、私有 CA 和版本冲突。继续检查复杂网页、登录流程和媒体播放。
3. **稳定分发**　核对各平台最终链接的依赖、许可和对应源码，用长期保管的密钥签署连续两个版本，在真机验证覆盖安装和配置保留。当前 Actions 下载有有效期，Android 按次签名的开发包不能直接覆盖其他签名的安装。

## 变更记录
- 2026-12-31　[Windows 开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837428129)更新至 `f5b7a2a`，复用了系统文件选择的内核。新增读取进度提示和取消按钮，压缩后通过[慢速读取与上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837880208)。
- 2026-12-31　[缓存预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52836017625)每个平台通过 10 项检查和 40 项文件改动测试。用离线响应验证目标仓库的账号、名称及私有状态。[默认读取和故障回退](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52836032827)使用真实 Actions 归档和临时 OCI 仓库，未连接 Docker Hub。
- 2026-12-31　[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52834433300) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52834345798)分别完成 8 次系统文件选择和 6 次表单正文校验。选择时更换控件或跳转页面，两端均丢弃旧结果，重新选择后才交给网页。
- 2026-12-31　[三端复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833877028)通过。Android 14 模拟器从版本 1 和 4 分别[升级到版本 5](README.md#android-覆盖安装与数据保留)。三端[缓存复用](README.md#内核缓存实测)比从固定基线重编分别节省 Windows 3 分 51 秒、Linux 2 分 47 秒和 Android 2 分 35 秒。
- 2026-12-31　[开发包表](README.md#010-dev-开发包)更新至 Windows 和 Linux `2fb2c0a`、Android `ec80d11`。Android 安装版本升至 5，增加对文件选择器 Java 类、JNI 和 Blink 入口的复核。
- 2026-12-31　[临时 OCI 验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52830929162)通过后，固定了 `2fb2c0a` 的三份[内核链接包](ci/inputs/)。Windows 新增第 21 个适配对象。Android 修改宿主后[复用同一内核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52831550478)，重新生成了 APK。
- 2026-12-31　开始接入[系统文件选择器](README.md#从系统选择文件上传)。Windows 使用只读匿名映射，Android 使用只读共享内存，页面进程不接收本机路径或文档 URI。
- 2026-12-31　扩展[网页上传测试](README.md#网页文件上传)，在原构建和复用内核后重新链接的程序上均通过。每轮 Windows 和 Android 各核对 11 次请求，Linux 核对 8 次，覆盖空文件、连续跳转及离开回执页后的重提。
- 2026-12-31　[三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824860187)各检查 34 项文件改动。[临时 OCI 恢复和连接失败回退](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824874229)通过。仅更新校验记录、说明、复核脚本和测试后，[跨提交复用](README.md#内核缓存实测)比从固定基线重编分别节省 Windows 4 分 34 秒、Linux 2 分 28 秒、Android 2 分 36 秒。
- 2026-12-31　[三端构建复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824844276)核对开发包和 APK 成员摘要。Android 14 模拟器分别从[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824909364) 和[版本 3](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824893445) 升级到版本 4，每次核对 8 次请求和重启后保留的数据。
- 2026-12-31　[三端开发包](README.md#010-dev-开发包)更新到 `e427c86`，Android 安装版本升至 4。修复多文件赋值时页面退出和空文件截断表单的问题。[回环 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824089574)校验了本批链接包，[记录](ci/inputs/)已更新，未向 Docker Hub 发布。
- 2026-12-31　[Android 公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52819791056) 和[临时副本启动恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52819775991)通过。模拟器检查现在会[筛选应用的原生崩溃栈](tests/android_crashes.py)，恢复后仍报告捕获到的故障。
- 2026-12-31　[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817624441) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817857270)各验证 42 次页面请求。待确认的表单结果自行跳转后，点击旧确认框不会重发原 POST。[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817873805) 也覆盖五种重定向后的脚本刷新。Android [四次新建第四页和 ARM64 独立渲染](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52818348703)通过。
- 2026-12-31　[轻量预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52818287758)通过三端文件改动、编译器及独立基线检查。[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52818333046)验证预检匹配的三份链接包和 84 份基线 ZIP，拒绝摘要不符的输入。发布作业已跳过。
- 2026-12-31　Android 版本 1、2 分别[覆盖升级到版本 3](README.md#android-覆盖安装与数据保留)，核对偏好迁移、保留草稿和会话清理。[三端复核材料](DEPENDENCIES.md#三端开发构建的复核材料)已更新 APK 成员摘要、表单确认标记和 ELF 入口。
- 2026-12-31　[开发包](README.md#010-dev-开发包)更新到 Windows `57cf808`、Linux `d1f02c6` 和 Android `8de6889`。Android 安装版本号升到 3，升级检查可以选择旧版 1 或 2。新增[重提确认](README.md#重新提交表单)的使用说明和二进制复核项。
- 2026-12-31　[三端缓存实测](README.md#内核缓存实测)确认修改内核后从基线重编，命中后跳过适配代码编译并继续验证页面。新增单次 POST 回执检查，覆盖历史条目复制时的页面退出回归。[临时 OCI 恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813942227)和[拒绝连接后的回退](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813166415)均通过。未发布到 Docker Hub，未替换 Git 中的校验记录。
- 2026-12-31　[内核预检](ci/oci/readiness.py)单独列出当前版本首次导入 Docker Hub 的参数。即使旧包仍能从 Actions 下载，指纹不符时也只建议核对匹配的运行号或重编。缺少基线时优先提示恢复归档。
- 2026-12-31　[三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52805887237)确认当前工具链和源码仍可使用已复核的三个链接包。[临时 OCI 仓库恢复和故障回退](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52805903584)通过，实际使用的 84 份基线 ZIP 与预检所列归档一致。未向 Docker Hub 上传。
- 2026-12-31　Windows `5bfd6b9` 与 Android `c9d44c0` 复用已有内核，增加[导航前的草稿保护](README.md#网站数据未保存)。对照旧开发包，[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52803160710) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52803162575)在用户取消或选择重试后均未额外加载文档。确认期间即使网页后退再前进，回到同一网址，原来的刷新确认也已失效。[三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802522032)通过，Android 清单和 ARM64 库摘要不变。
- 2026-12-31　[三端内核恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52799157265)在临时 OCI 仓库校验三份链接包和 84 份基线 ZIP。回读期间禁止上传和访问 Actions 归档，另验仓库不可达时的自动回退。Docker Hub 未发布。
- 2026-12-31　[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52798093298)在仅剩约 4 MiB 时先后两次保存失败，旧稿摘要未变。释放空间后原页补写成功，重启读回完整内容。共享测试页还通过了 Android [配额](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52798170490)与[关闭保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52798191673)、[Windows NTFS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52798174960) 和 [Linux 配额与并发](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52798172553)回归。
- 2026-12-31　[Windows NTFS 空间不足测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52795658358)在新建的 128 MiB 虚拟盘上验证了写入失败、旧文件不变、原页重试和重启读回。测试只调整临时卷的挂载权限，应用沿用原页面权限。
- 2026-12-31　`341cbe6` 在[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52792838335) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791039343) 验证了关闭确认及两页同时重试。[内核复用](README.md#内核缓存实测)沿用 `c980909` 的链接输入。[开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791692607)与[安装版本 1 到 2 的覆盖测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791710292)通过。
- 2026-12-31　`7533281` 将 Android 安装版本号改为 2，新版通过 [10 组应用回归](README.md#010-dev-开发包)。[复核 52786936893](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52786936893)核对新版 APK、源码、清单和签名前的输入记录。与前一批相比，DEX 和原生库摘要不变。[升级测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52786517789)完成 8 次请求，验证 `240c1e2` 的持久偏好按 Strict 迁移、网页草稿编辑后重启读回、导出配置不含网站数据，以及签名冲突和降级时保留现有安装。
- 2026-12-30　`7c46b5e` 增加[三端 OCI 故障切换测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52783900502)。固定链接包、关闭发布时，验证连接被拒绝后的严格停止和自动回退。三份链接包、84 份原始 ZIP 均从 Actions 恢复并核对成功。
- 2026-12-30　`c980909` 修复了[跨站进入后连续刷新和跳转后刷新](README.md#刷新前进后退与重新访问)多发 Strict 偏好的问题。Windows、Linux 和 Android 14 模拟器分别通过 [8、9 和 10 组应用回归](README.md#010-dev-开发包)。[复核 52782188179](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52782188179)核对三端包、APK 成员、导航符号、76 份编译清单、118 份文本和 41 份去重声明。
- 2026-12-30　`74ec597` 固定[本批链接输入](ci/inputs/)。[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52781651093)在禁用归档读取后恢复了三端链接包。另用 [Actions 归档重链](README.md#内核缓存实测)，Windows、Linux、Android 分别节省 3 分 38 秒、2 分 17 秒、2 分 17 秒。没有向 Docker Hub 上传。
- 2026-12-30　[复核 52776439247](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52776439247)核对上一批三端开发包和文件摘要、APK 内部文件、Linux 与 Android 原生导航函数、76 份编译清单和 41 份去重文件头声明。[跨提交复用](README.md#早期内核缓存记录)在 Windows、Linux、Android 各节省 5 分 29 秒、1 分 57 秒、3 分 31 秒。本次使用 Actions 归档。
- 2026-12-30　`462416a` 在[导航回归](README.md#顶层导航和-samesite)中增加临时记录的策略切换，并核对仅改变 SameSite 后重启读到的结果。三端各通过 25 次请求，Linux 另通过 25 次使用隔离 DNS 和临时证书的请求。
- 2026-12-30　`d8e9db3` 更新[三端链接包记录](ci/inputs/)。[临时仓库验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52775275201)核对每个指定运行的独立记录，验证禁用归档读取后的恢复。私有 Docker Hub 上传未执行。
- 2026-12-30　`930f876` 实现[顶层导航的 SameSite 规则](README.md#顶层导航和-samesite)，`d730c91` 修正新版文件测试中三个主机范围的预期数量。三端均通过 21 次导航和 35 次嵌入请求，Linux 另验证 HTTPS、子域和旧文件迁移。
- 2026-12-30　提交 `0505a46` 固定了 `0e558ec` 三端成功构建的链接包记录。[按记录导入](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52769699531)逐项比对了原构建记录，三端均在临时仓库恢复成功。另三次 [Actions 归档复用](README.md#内核缓存实测)跳过适配代码编译，重链及平台验证均通过。尚未向 Docker Hub 发布。
- 2026-12-30　[三端 OCI 恢复验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52768214206)先核对 `240c1e2` 的成功构建，再断开恢复代码对 Actions 归档的读取，按候选校验记录从临时仓库拉取、解包和清点三份真实链接包。基线变化和指纹变化均不命中，摘要末位损坏时没有解包。
- 2026-12-30　`240c1e2` 的[跨站 Cookie 回归](README.md#跨站嵌入和-cookie)在 Windows、Linux 与 Android 14 模拟器各核对 35 次请求，Linux 另核对六次 HTTP(S) 访问。三端开发包分别通过 7、6、9 组应用回归。[复核 52765228343](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52765228343)核对包及文件摘要、HTTP、DOM 和 WebSocket 符号、76 份编译清单、118 份文本和 41 份去重声明。Android 真机、分区 Cookie、顶层导航的 SameSite 规则和再分发许可仍待核实。
- 2026-12-30　[84 份基线 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755028733)已另存 30 天。[回环验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52757449239)使用 `5873cf1` 生成的三份链接归档，按独立记录核对来源、指纹和内容。命中缓存后的应用通过 Windows 窗口和嵌入页、Linux 公网及 WebDAV 和存储分区、Android 14 模拟器常规操作和嵌入页回归。运行号与用时见[内核缓存实测](README.md#内核缓存实测)。
- 2026-12-30　`c78b33f` 的[嵌入页跨标签更新](README.md#嵌入页跨标签更新)在 Windows 同窗口、跨窗口和 Android 14 模拟器中各完成 14 次文档请求。三端开发包通过 Windows 10 组、Linux 6 组、Android 15 组回归。[复核 52749119438](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52749119438)核对包和文件摘要、存储通知符号、76 份编译清单、118 份文本和 41 份去重声明。Android 真机和再分发许可仍待核实。
- 2026-12-30　[跨站嵌入页存储分区](README.md#跨站嵌入页存储分区)在三端各完成 39 次文档请求。Linux 和 Android 使用 `9b2cf87`，Windows `09ef63c` 另将用户清理与网页脚本清空的通知分开。Windows 9 组、Linux 6 组、Android 14 模拟器 14 组回归通过。[复核 52744447887](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52744447887)核对三个开发包、重编清单和网页存储符号，真机和再分发许可仍待确认。
- 2026-12-30　`55548b6` 的开发包通过 Windows 8 组、Linux 5 组和 Android 14 模拟器 13 组回归。[复核 52738619292](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52738619292)验证三端包和文件摘要、Android 的菜单文字和重试符号，以及 76 份编译清单、118 份文本和 41 份去重声明。Windows 使用系统菜单点击，模拟器的 WSS 使用临时证书副本，真机和再分发许可仍待核实。
- 2026-12-30　`55548b6` 在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52738029839) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52736583434)验证文件不可写时手动重试失败，解除限制后从菜单补写两个存储区，重启可读回。两端还通过了[三个同源标签的配额测试](README.md#网站数据未保存)。
- 2026-12-30　[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52733279753) 和 [Android 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52733294161)在主页面已补写、嵌入页仍未保存时继续显示提醒。[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52734276770)验证两进程写满同一来源配额后，保留已提交数据，释放配额并重新写入后能读回两项修改。[三端复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52732851326)核对了 `92f3541` 的开发包、链接符号、76 份编译清单、118 份文本和 41 份去重的首段声明。
- 2026-12-30　`92f3541` 在三端通过 [10 MiB 配额和保存失败回归](README.md#网站数据未保存)。Linux 在只剩 3 MiB 空间时保留旧文件，恢复空间后写入并读回超过 6 MiB 的文件。Windows 和 Android 模拟器验证同页继续编辑可补写，重启读回两次修改。Android 还验证未保存标签不参与手动休眠。
- 2026-12-30　Android `4f284d9` 完成[四轮多标签验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52725343378)，累计打开并关闭 12 个动态标签，每轮原页都能继续交互。浏览、输入法、附件、网站数据、Apache WebDAV、公网 HTTPS 和 WS/WSS [回归记录](README.md#010-dev-开发包)已更新。[三端复核 52727146361](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52727146361)核对了摘要、76 份清单、118 份文本、41 份去重声明和 Android 回收入口。
- 2026-12-30　Android `4f284d9` 通过[四轮脚本堆回收验证](README.md#android-后台脚本内存)。切换标签后注入 `RUNNING_CRITICAL` 时每次收回约 32 MiB 已用堆，页面进程与表单内容保留。普通隐藏时一轮跳过，三轮回收耗时约 91 至 589 毫秒。最后一轮按 Home 键后注入 `BACKGROUND`，回收耗时约 44 毫秒。重新打开应用后原文档仍可操作。四页模拟器合计 PSS 仍约 1 GiB，包含换出量。
- 2026-12-30　`aba1264` 在三端通过 [WS/WSS 二进制消息测试](README.md#websocket-二进制消息)。[旧 Linux 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52718214892)未送达首条 Blob，[中间版本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52720409766)把组合切片的第 4 个字节从 254 读成了 255。修正后，服务端逐帧核对切片、64 KiB 消息和三种空消息，网页确认缓冲量归零并正常关闭。
- 2026-12-30　当时的三端开发包均来自 `aba1264`，已通过各自的浏览、网站数据和附件回归。[复核 52722399447](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52722399447)确认包内摘要、重编文件、读取器符号及 76 份清单、118 份文本和 41 份去重的首段声明。Android 使用 API 34 模拟器，WSS 使用临时证书副本。
- 2026-12-30　Android `2d3fcb9` 在[四轮多页回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714193025)中累计打开和关闭 12 个动态标签。[两轮同进程对照](README.md#android-后台位图压缩)中，三个后台页的原生堆分配均合计减少 6,590 KiB，常驻 PSS 短时增加。[三端复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52715405898)核对私有 zlib 符号和五种已知测试标记。
- 2026-12-30　Android `2d3fcb9` 复用静态 zlib 压缩后台画面，重新连接时直接还原到共享内存。[ARM64 原生检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52713911325)核对逐字节恢复、局部和并发刷新及压缩失败时保留原图。
- 2026-12-30　Android `45ed34c` [首次冷启动测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52708805701)在页面服务自动重试后收到主页请求，未读到预期标题。补充帧回执和屏幕像素检查后，同一 APK 在[两台模拟器](README.md#android-冷启动与显示)各通过 8 次冷启动，均未重试。[第四页连续开关 4 次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52710853653)也通过。最初的退出原因仍待查。
- 2026-12-30　Android `45ed34c` 再次通过[八项传输测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52708727891)。[三端复核 52709729793](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52709729793)核对新版 APK、Windows `c03fc08` 及 Linux `46689c8` 的下载和摘要。DEX 包含正式传输类，未发现四个已知测试标记。复核材料包括 76 份编译清单、118 份文本和 41 份去重声明。
- 2026-12-30　Android `45ed34c` 修正了在系统文件选择器横屏后重复询问是否保存附件的问题。[普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52708714555)验证旋转后只确认一次，保存并读回 16 MiB，恢复竖屏后继续浏览。[上一版的八项传输测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52706323584)还验证了写端迟迟不关闭和回执缺失时的超时处理。
- 2026-12-30　Android `b8390cb` 将系统文件句柄留在主进程。[普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52705568626)通过取消、超限和完整 16 MiB 保存测试。[临时测试副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52705408852)核对管道类型、数据长度、回执、页面退出及后续恢复。
- 2026-12-30　[三端复核 52703294363](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52703294363)核对 Windows `c03fc08`、Linux 与 Android `46689c8` 的下载链接、构建提交、文件大小和摘要，另检查 APK 三个成员和两端 ELF 符号。[复核材料](DEPENDENCIES.md#三端开发构建的复核材料)包含 76 份清单、118 份文本和 41 份去重声明。V8、Abseil 和 libuv 的许可仍需人工复核。
- 2026-12-30　[旧包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52700831515)没有通知另一个 Windows 窗口更新草稿。`c03fc08` 通过[三轮跨窗口验证](README.md#windows-跨窗口更新)，每轮检查 40 次交替写入、同键冲突和重启后的最终值。Windows [新包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52701472972)还通过常规浏览、Cookie、键盘、页面可见性及 WS/WSS 回归。
- 2026-12-30　[三端复核 52699424174](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52699424174)核对了 `46689c8` 的 ZIP、单文件摘要及 APK 内三个成员。Linux 与 Android 各自链接了范围统计和精确清理两个函数。[复核材料](DEPENDENCIES.md#三端开发构建的复核材料)含 76 份清单、118 份文本及 41 份去重声明。正式再分发许可仍待核对。
- 2026-12-30　`46689c8` 在三端接入[持久 Cookie 范围管理](README.md#保存和清除持久-cookie)。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52698333842) 验证清理后文件仍可由受限页面写入。[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52698979810) 用隔离 DNS、两个端口和 9 次 HTTP 访问验证父主机、含子域和子主机三个范围。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52697751660) 的 25 次访问覆盖新标签、取消与确认、保留会话和重启读回。
- 2026-12-30　[三端复核 52695610018](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52695610018)核对了 Linux `5cc668c`、Windows 和 Android `a6c9133` 的 ZIP 及单文件摘要、APK 成员、两个 ELF 的符号。Linux 另核对三处源码和两个地址策略符号。76 份清单、118 份文本及 41 份去重声明见[复核材料](DEPENDENCIES.md#三端开发构建的复核材料)。
- 2026-12-30　Linux [5cc668c](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52694444761) 增加 `--allow-ip`。压缩前后验证同端口不同地址、IPv6 和 DNS。另通过[附件与宿主同步](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52695079474)及[不同地址间的 WS 和 WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52695092950)。[使用说明](README.md#限制页面目标-ip)记录与端口及协议限制的组合方式。
- 2026-12-30　[三端复核 52692687609](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52692687609)核对 Linux `65eb2de`、Windows 和 Android `a6c9133` 的 ZIP 和单文件摘要、APK 成员及 Linux 与 Android 的 ELF 符号。76 份清单、118 份文本、41 份去重声明和 Linux 系统接口来源见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。
- 2026-12-30　Linux [65eb2de](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52691346900) 压缩前后使用独立回环 DNS 验证仅 TCP 模式、未放行 53 时停止解析及放行后脚本标题正确。[回归记录](README.md#页面仅用-tcp)另涵盖拒绝安装过滤器、公开 HTTPS、附件、WS/WSS、宿主 WebDAV、重定向和 Fetch。Windows、Android 开发包保持 `a6c9133`。
- 2026-12-30　[三端复核 52690026524](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52690026524)核对了 `a6c9133` 的 ZIP 与单文件摘要、普通 APK 的三个成员、DEX 内的证书读取类名和两个 ELF 的符号。76 份清单、118 份文本和 41 份去重声明见[复核材料](DEPENDENCIES.md#三端开发构建的复核材料)，再分发许可仍待确认。
- 2026-12-30　三端[开发包](README.md#010-dev-开发包)统一到 `a6c9133`。Android 在[普通包实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52688320271)中用单次 CA 完成 Apache WebDAV 读写，验证错误主机名、错误证书和冲突提示，确认网页及下一次同步继续使用系统证书。[读取器检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52689297227)和[静态客户端回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52687370595)分别覆盖证书输入和 TLS。WSS 回环测试仍使用独立副本。
- 2026-12-30　[三端复核 52686292072](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52686292072)再次核对 Windows `0895268`、Linux 和 Android `a1f4cde` 的 ZIP 与单文件校验值、APK 的三个成员和两个 ELF 的符号。76 份清单、118 份文本和 41 份去重声明的复核结果见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。
- 2026-12-30　Windows [0895268](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52685002637) 首个内置文档在控件挂载后 6 秒未回标题时，最多重开一次。收到标题或用户导航后取消，不重放网络请求。[验证记录](README.md#windows-验证记录)包括受限进程超时检查及三轮压缩包双窗口测试。内核偶尔未返回标题的原因仍待查明。
- 2026-12-30　Windows [507c188](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52682933042) 修复同一用户同时打开两个窗口时偶发的目录共享冲突。保持禁止共享删除，超时停止启动。[压缩包验证](README.md#windows-验证记录)覆盖双窗口旧权限迁移、不同键并发写入、重启读回和长短两种占用。
- 2026-12-30　[三端复核 52681506970](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52681506970)再次核对 Windows `7ce6871`、Linux 和 Android `a1f4cde` 的 ZIP 与单文件校验值、APK 的三个成员和两个 ELF 的符号。76 份清单、118 份文本和 41 份去重声明的复核结果见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。
- 2026-12-30　Windows [`7ce6871`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52679968374) 通过额外的受限 SID 检查隔离仅授权给账户的文件。网页使用宿主传入的公开证书，站点数据按目录、新文件和旧记录分别授权。[压缩包验证](README.md#windows-验证记录)覆盖私人目录启动、证书错误提示、存储迁移和原有交互。Windows 的共享组读取权限、网络及多账户行为仍待核对。
- 2026-12-30　[三端复核 52676401859](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52676401859)再次核对 Windows `c0327d6`、Linux 和 Android `a1f4cde` 的 ZIP 与单文件校验值、APK 的三个成员和两个 ELF 的符号。76 份清单、118 份文本和 41 份去重声明的复核结果见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。
- 2026-12-30　Windows [`c0327d6`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52675163018) 保留右键菜单并修正预加载失焦，内核单独验证按键和输入事件。压缩后的开发包通过[键盘回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52675995058)和[复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52676184157)，另通过窗口交互与公网、网站偏好、存储、WS/WSS 和页面可见性验证。
- 2026-12-30　[三端复核 52669425129](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52669425129)核对 Windows `641499a`、Linux 和 Android `a1f4cde` 的 ZIP 和程序摘要、APK 中的三份文件、两端 ELF 符号、76 份清单、118 份文本及 41 份去重声明。Windows 链接映射另由 GUI 构建核对。复核材料和再分发前需确认的组件见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。
- 2026-12-30　Windows [`641499a`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52668334343) 将页面进程降到低完整性。宿主核对并嵌入网页控件，标签栏快捷键在宿主执行。独立测试确认页面可以写网站目录，不能改写普通测试配置或附件。[压缩包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52668988360)验证四个实际页面进程、恢复、文件保存和公开网页。[旧偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52669003612)及[网站存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52669014087)验证重启升级与拒绝异常锁文件。仍需收紧[文件读取和网络权限](README.md#windows-原型)，实测焦点在网页时的键盘操作。
- 2026-12-30　`a1f4cde` 将持久 Cookie 移到当前用户或配置目录，保留原程序目录中的旧文件。[回环阅读页](README.md#保存和清除持久-cookie)在 Linux 通过 22 次访问检查，Windows 与 Android 14 模拟器各通过 14 次。覆盖 HTTP 和脚本写入、重启和清除，Linux 另验目录隔离、并发合并和自然到期。用例使用虚构的阅读偏好，未测试真实登录。
- 2026-12-30　[三端复核 52663964028](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52663964028)核对 Windows `0109750`、Linux 和 Android `a1f4cde` 的文件及 ZIP 摘要、76 份清单、118 份文本和 41 份去重首段声明。Windows GUI 链接映射和两份 ELF 符号表均确认包含 `mmbCookieProfile`。复核材料与剩余许可工作见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。
- 2026-12-30　Windows `0109750` 以客户区尺寸创建网页控件。[首次复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52663610181)及[第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52663819715)、[第三轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52663829621)均通过六次启动、窗口交互、进程恢复和公网访问检查。300% 下的首个视口均为 343 × 210，50% 为 2056 × 1262。
- 2026-12-30　[三端复核 52658575852](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52658575852)确认 `ac91564` 的程序及 ZIP 摘要、76 份清单、118 份文本和 41 份去重首段声明。Windows 链接映射和两个 ELF 符号表均核对了脚本 Cookie 写入入口，详细记录见[复核材料](DEPENDENCIES.md#三端开发构建的复核材料)。
- 2026-12-30　三端旧包在网页和服务器交替修改阅读偏好后留下重复值。`ac91564` 修正主机范围及立即过期的表示，原五次请求和翻页扩展的九次请求均通过。[下载与校验](README.md#010-dev-开发包)列出三端新构建。
- 2026-12-30　[Android 四轮多页测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652974651)开关 12 个动态标签后原页仍可操作。两次旧滚动测试记录位移 994 个 CSS 像素、末段时长为零。按手势边界计时后，[两轮复测](README.md#android-14-模拟器验证--1ef2ec6)分别测得 886 和 1,233 毫秒，保留原位移和时长下限。
- 2026-12-30　[三端复核 52654738351](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52654738351)核对 Android `1ef2ec6` 与 Windows、Linux `2b6c6dc`，检查 76 份清单、118 份文本及 41 份去重的首段声明。普通 APK 的 DEX 包含自动重试日志，未检出指定的三处测试标记。
- 2026-12-30　Android `1ef2ec6` 在发送导航前最多自动重建一次页面服务。[普通包连续冷启动 8 次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653047512)均只请求一次主页，两轮临时副本测试确认连续失败后停止，用户再次访问时前两页仍可用。
- 2026-12-30　Android 首个页面在一次冷启动中退出。同一 APK 两次重跑均完成 40 份分段脚本文档。[恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52651018394)在临时副本中主动结束首个服务，手动重试后主进程未变，随后两页都能操作。
- 2026-12-30　[三端复核 52651308025](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52651308025)确认 Android `b67566f` 与 Windows、Linux `2b6c6dc` 的包和文件摘要，检查 76 份清单、118 份文本和 41 份首段声明。Android 的滚动、双指和编辑入口各有一个定义，Linux 三项都为零。[当前材料](DEPENDENCIES.md#三端开发构建的复核材料)保留了待查的依赖。
- 2026-12-30　[旧包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650641378)在文档头部首次读取到上一页的两倍倍率。[新版](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650629491)首次和后续都为一倍。同文档前进、后退均保留了两倍倍率和位置，未重复请求。
- 2026-12-30　Android [`b67566f`](README.md#android-14-模拟器验证--b67566f) 接入双指缩放，修正平移与缩放的顺序、换页时菜单倍率丢失以及新文档脚本首次读取上一页倍率的问题。两轮模拟器检查覆盖实际画面、点击命中、标签隔离、平移与换页。Windows 和 Linux 继续使用 `2b6c6dc`。
- 2026-12-30　`2b6c6dc` 的 [Android 模拟器验证](README.md#android-14-模拟器验证--2b6c6dc)覆盖 15 组浏览、存储、网络及多页工作流。追加测试 52641837224 的系统滑动命令未产生足够的惯性。改用相同的触摸事件时间后，三次自然滑动均为 994 像素，点停只移动 292 至 325 像素，下一次点按正常。真机和高负载下的手势仍待测。
- 2026-12-30　[三端复核 52643118245](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52643118245)核对了 `2b6c6dc` 的三个 ZIP、单文件摘要、76 份编译清单、118 份文本和 41 份首段声明。Android 重编清单包含两个输入适配文件，`mmbScroll` 和 `mmbEdit` 各匹配一个定义，Linux 两项均为零。仍须核查最终分发的依赖和许可。
- 2026-12-30　三端 `2b6c6dc` 的[缩放回归](README.md#网页缩放)通过。修改前 Android 125% 的可见范围从 574 × 959 缩到 367 × 614，修正后为 459 × 767。Windows 和 Linux 的开发包分别压至 28,550,144 和 34,044,232 字节。三端均已使用真实 HTTP 页面核对尺寸。
- 2026-12-30　Android `37c4ff3` 补发单指抬起的位移。旧包[仅有按下和抬起](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52639504313)时误触。新版 `2b6c6dc` 的[同一手势](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641331309)在 125% 缩放下移动了 196 像素，未触发点击。[单独输入测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641851173)在没有移动事件的 95 毫秒快滑后继续滚动，位移合计 795 像素。
- 2026-12-30　[中间包的第二个页面进程](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52640201487)在内核就绪前退出，系统栈只显示模拟器转译层。新包通过[四页休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641341893)和[第四页重复启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641354455)。将三个后台标签休眠后，常驻与换出 PSS 合计由 959,803 降至 293,258 KiB。启动退出的根因尚未确认。
- 2026-12-30　Android `226f0c4` 修复短距离拖动滚过多屏。约 240 个 CSS 像素的慢拖在旧版 52636409479 移动了 5,500 像素，在新版 52637681366 移动了 249 像素。52637011604 的 SDK 编译发现所选三参数构造方法未公开，改用公开接口后 52637291515、52637313047 通过，静态 ARM64 检查核对了内外层的精确位移。
- 2026-12-30　Android `33c7700` 的 [14 次模拟器工作流](README.md#android-14-模拟器验证--33c7700)均通过。52633685510 四次重开第四页成功。52633699634 休眠三个后台标签后，常驻与换出 PSS 合计由 944,449 降到 293,562 KiB。带临时证书的副本通过了 WSS 和 Apache WebDAV。此前 06b6f4d 在 52632490336 因系统镜像解压失败而未启动输入法测试，单独重跑该作业通过。
- 2026-12-30　[三端复核 52634708400](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52634708400)核对了 Android `33c7700`、Windows `1b6ebf4` 和 Linux `cd4639e` 的下载记录与摘要。共复核 76 份清单、118 份文本和 41 份首段声明。再分发许可仍待逐项确认。
- 2026-12-30　调整模拟器的菜单点击时序后，06b6f4d 的 52633513920 和 33c7700 的 52633711569 都完成了三次快速重开。33c7700 的延迟退出副本 52633670595 也验证了等待时取消，故障恢复 52633736343 和分段加载 52633748727 分别验证了重建故障页和接收 40 次正确回执。
- 2026-12-30　Android [构建 52633220820](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633220820)加入按 Unicode 码点双向删除。旧包 52632905103 保留了光标两侧的补充字符。新版 33c7700 在 ARM64 独立程序和模拟器 52633657319 的输入法检查中都成功删除，回环服务器收到“测试42”。52633760248 核对了两个公开 HTTPS 页面。
- 2026-12-30　旧版 09b0658 快速关页重开 52631415650 通过，延迟退出副本 52631402134 在旧进程再次绑定后崩溃。06b6f4d 在 52632467528 三次重开并取消第四次等待，均未重放导航。普通包测试 52632477885 的模拟器点击未触发新建操作，现仅在没有绑定或等待记录且菜单仍打开时重新定位按钮。
- 2026-12-30　[构建复核 52630104589](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52630104589)确认 Windows `1b6ebf4`、Linux `cd4639e` 和 Android `09b0658` 的包链接、大小、摘要及 76 份编译清单、118 份文本和 41 份首段声明。服务器私钥和测试证书分开存放后，Linux 52630233039 再次通过 WS/WSS 文本、二进制和关闭检查。
- 2026-12-30　[Windows 构建 52628871572](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52628871572)的两个模拟页面创建子进程均被系统拒绝，宿主对照成功，关闭一个作业不影响另一个。[压缩后程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52629744036)的四个实际页面令牌通过核对，包含故障重开。52629726733、52629758417、52629772631 通过网站存储、WS/WSS 和可见性回归。
- 2026-12-30　Windows 52627125356 创建页面时缺少主令牌分配权限。补齐后 52627382921 的 HTTP 通过，首个受信任 HTTPS 检查失败。52628871572 的目录对照证实，受限页无法读取运行器默认私有临时目录的样例，可以读取明确授予运行用户权限的样例。只调整了临时测试目录并分开存放服务端私钥，证书验证和页面权限规则保持生效。
- 2026-12-30　Linux `cd4639e` 的[构建 52627987630](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52627987630)在 ABI 8 验证文件、TCP 绑定、抽象 Unix 套接字和信号范围。`--allow-tcp-port` 在 UPX 前后均通过双端口访问、重定向和 Fetch。52628522976 验证只允许 443 时的公开 HTTPS 页面，以及宿主 WebDAV 拉取和页面端口限制同时生效。52628509890 和 52628538779 通过存储、WS/WSS 检查。
- 2026-12-30　[三端构建复核 52625509573](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52625509573)核对了 Windows `ce34c0d`、Linux `928fac7` 和 Android `09b0658` 的文件摘要，以及 76 份编译清单、118 份文本和 41 份首段声明。两端 ELF 均含网站存储的列出和删除函数，Android 还包含对应 JNI 入口。V8、Abseil 和 libuv 的许可仍待人工复核。
- 2026-12-30　[Windows 旧包复现](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52624097794)中，名称符合网页存储规则的目录导致清理弹出错误。`ce34c0d` 在打开文件前跳过目录和重解析点，仍核对实际句柄。[相同用例](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52625153234)通过，目录与无关文件均保留。52625167355、52625179840 和 52625193920 通过窗口与公网、WS/WSS 和页面可见性验证。
- 2026-12-30　Android `09b0658` 的 52622380493 在两个标签中验证了清理、会话保留、重启和不同端口。52622392263、52622460986、52622417848、52622874734 分别通过浏览等四组检查、公网、休眠和第四页启动。此前的偶发退出仍待定位。
- 2026-12-30　Linux `928fac7` 的 52621727370 在 UPX 压缩前后通过 CLI 检查。52622227259 用两个配置目录和两个端口验证删除范围。52622240786 和 52622255156 通过公开网页、Apache WebDAV、附件、动态应用和 WS/WSS。
- 2026-12-30　新增 `suite=tabstart`。52619189794 保留前三页，第四页四次新进程启动、访问和关闭均成功。ARM64 Linux 运行器的静态 NDK 对照也完成四轮。52619201616 再次通过休眠及重开检查。这些测试均未复现 52617596882 的启动失败。
- 2026-12-30　[扩展休眠复跑](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52618665067)使用相同 APK 和测试提交。休眠标签横竖屏切换不联网，手动重开后保留 `localStorage` 草稿并清空 `sessionStorage` 会话标记。启动故障仍需跟踪。
- 2026-12-30　`12586a6` 扩展休眠回归 52617596882 中，模拟器第四页连接服务后、内核就绪前退出。尚未请求第四页或执行休眠。主进程仍在，调用栈未能确定根因，保留为待查问题。
- 2026-12-30　52617234724 复核 Windows `f905bd3`、Linux `ae9f364`、Android `12586a6` 三端开发包及 76 份清单、118 份文本、41 份首段声明。Android 原包通过 WS（52616715102）和 40 次分段加载（52616755740）。测试副本通过 WSS（52616728945）、WebDAV（52616743641）和慢启动（52616768450）。
- 2026-12-30　`12586a6` 的模拟器回归通过。52615582355 覆盖浏览、附件、配置、中文输入和界面重建。52615597006、52615612881、52615627847、52615656267 分别覆盖存储、故障恢复、后台动画和公开网页。
- 2026-12-30　Android 开发包 `12586a6` 来自 52615163293。52615567827 验证取消、休眠、单独重开和确认期间变更地址。休眠三个后台页后，模拟器常驻 PSS 从 448,204 降到 123,516 KiB，换出量从 500,596 降到 170,182 KiB。52615640765 另测动态页和静态 NDK 程序。
- 2026-12-30　`f905bd3` 在 52613619778 完成四轮开关共 12 个动态页，第一页始终可用。52613664905、52613701780 分别通过 Apache WebDAV 和慢启动测试。52614654061 按 README 复核三端开发包链接、提交、ZIP 及解压文件校验值。
- 2026-12-30　旧包 52611738079、52611750831 切换标签后缺少隐藏事件。新版 `f905bd3` 使用 Windows 52612351387 和 Android 52612339117，52613418350、52612759761 验证两次隐藏时动画帧计数均不变，恢复后原文档继续运行。52613433577、52612777019 验证后台标签仍收到网页存储变化。
- 2026-12-30　52613159321 和 52613175387 分别测量旧版和新版。Android 模拟器四页合计为 1,054,604 和 1,059,243 KiB，其中换出量分别为 529,230 和 500,330 KiB。ARM64 运行器的静态 NDK 程序四页常驻 PSS 合计为 94,799 和 94,770 KiB。没有证据表明四页内存显著下降。
- 2026-12-30　[Android 四轮开关标签](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608149874)使用 `ae9f364` 普通开发包。共开关 12 个动态标签，原页面只请求一次并保持可用。四页合计 PSS 最高采样为 1,102,432 KiB，四次关回一页后为 287,877、288,700、288,044 和 290,715 KiB。模拟器使用 ARM64 转译，真机待测。
- 2026-12-30　Linux 52609363468、Windows 52609379318、Android 52609393335 验证了不同端口的网页数据独立。两个图形界面还验证了清空通知的事件字段、接收页即时读回和退出后重开。
- 2026-12-30　`ae9f364` 的 Windows 52608531370、Linux 52608193819 通过常规回归，52608546010、52608208291 通过 WS 和 WSS。Android 普通包 52608064998、52608178268、52608079429、52608092118、52608133552 分别覆盖界面、公网、故障恢复、WS 和分段脚本。52608105709 和 52608121944 使用带测试证书的副本验证 WSS 和 WebDAV。52608164092 在测试副本中延迟第二页内核 55 秒，实测 64,395 毫秒后就绪。
- 2026-12-30　`ae9f364` 的 Windows 52607483693、Linux 52607456025、Android 52607469119 增加同源标签存储更新。Windows 52608465992 和 Android 52608062701 保留两个页面进程，双向通知及删除通过事件内容和请求顺序验证。Linux 52608038876 在启用文件限制时验证两个独立页面同时编辑、旧数据迁移与特殊字符。52608811348 核对新版三端构建清单与声明。
- 2026-12-30　旧版 Linux 52603760662 立即退出丢失草稿，Windows 52603774087 新标签未读到草稿，Linux 和 Android 52603790606 清空后旧数据重现。`35b598b` 改为在 Blink 检查点写入，Windows 转到当前用户目录。Linux 52605850502、Windows 52605915493、Android 52605863782 均通过存储回归。
- 2026-12-30　[Android 十二轮长测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52597996700)使用 `8de7d69`，共开关 36 个动态标签，服务器收到 36 次正确回执，原宿主和首个页面进程保留，首个页面只请求一次。四页合计 PSS 最高 1,112,736 KiB，首轮和末轮关回一页后分别为 288,879 和 292,791 KiB。此版本尚未引入分阶段启动限时。
- 2026-12-30　Android `2740f32` 普通包 52599953892 四轮开关 12 个动态标签，四页合计 PSS 最高 1,104,421 KiB，关回一页后为 287,175 至 289,863 KiB。52599941190 因模拟器拒绝暂停进程而中止。52601234203 用测试副本延迟第二页内核线程 55 秒，实测 79,857 毫秒后就绪，两页仍可操作。测试脚本更新后 52601247730 和 52601261502 再次通过 DAV 和 WSS。
- 2026-12-30　[三端复核 52600049573](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52600049573)对照 Windows `68e6c1c`、Linux `8de7d69` 和 Android `2740f32` 的构建输入。可比的 1,060 份首段声明一致，仅一份源文件的原始字节完全相同。声明和来源需分别核实。
- 2026-12-30　Android `2740f32` 构建 52599485937 将旧版 52598132435 的启动超时和实际进程退出分开处理。52599965989 通过恢复及重开，52599976269 通过浏览、中文输入、配置及生命周期，52599990017 通过公网，52600016054 通过 WS，52600044490 取得 40 次分段加载回执。52600004550 和 52600030310 用临时证书副本通过 WebDAV 和 WSS。
- 2026-12-30　Windows `68e6c1c` 构建 52597959702 压缩至 28,529,664 字节。52598823934 通过窗口交互、页面故障恢复和公网检查，52598837291 通过 WS 和 WSS。Linux `8de7d69` 构建 52597506283 压缩至 34,030,820 字节，验证了文件规则和页面回收，52598077778 通过公网、动态应用、附件和 Apache，52598092713 通过 WS 和 WSS。
- 2026-12-30　52597110017 在原版管道中复现先关闭再读时一直等待。修复后 Windows 52597959702、Linux 52597506283、Android NDK 52597492209 均验证剩余数据和读完后的结束通知。Android 52594583235 曾停在 `Loading basket`，修复前 52596089120、52596797439 和修复后 52598025858、52598009045 的单页连续加载均通过，无法据此确定停顿原因。
- 2026-12-30　[许可复核 52593553820](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52593553820)验证 76 份清单和 118 份文本的摘要。V8、Abseil 和 libuv 的上游文本只供比对，目录对应关系、源文件差异和发布前所需材料见 [DEPENDENCIES.md](DEPENDENCIES.md)。
- 2026-12-30　Android `17932f6` 构建 52591607065 通过 52592153655 单页恢复及完整退出后重开、52592167114 浏览与输入等四项、52592179807 公网页面、52592193463 临时副本 WebDAV、52592206948 普通包 WS、52592223339 临时副本 WSS。52592137983 四轮开关 12 个动态页面，四页合计 PSS 最高 1,096,600 KiB，关回一页依次为 288,671、289,084、287,834、288,353 KiB，均为模拟器采样。
- 2026-12-30　`26ec0e5` 的二进制网页消息测试在 Windows 52590630938、Linux 52590644273、Android 普通包 52590657547 和 WSS 临时副本 52590669143 均通过。测试副本与普通包的 JNI 库逐字节相同。
- 2026-12-30　Android `e12e05b` 的 52588446799 已验证单页重启，系统返回没有结束应用。增加确认退出后，`77f4e3b` 的 52590041675 已验证取消、页面进程清理和移除任务，立即重开后首页一直处于加载中。`17932f6` 改为只在配置变化时交接会话，内置文档不再等待网络提交。
- 2026-12-30　Linux `80625d3` 构建 52589184878 压缩至 34,026,964 字节，压缩前后均通过 HTTP 加载过程中停止页面进程和超时回收验证。5 秒时限下，暂停后的两次命令总耗时为 5.03 和 5.38 秒，均返回 2，没有部分附件。52589692466 通过公开网页、应用、附件和 Apache，52589677615 通过 WS 与 WSS。
- 2026-12-30　Windows `cb521b6` 构建 52586073629 通过压缩前后检查，UPX 后 28,530,176 字节。普通 GUI 回归 52587015252 中，宿主 3764 和第一页 3192 在第二页 6104 退出后仍可操作，重新访问启动 7468，实际请求两次，关闭和宿主意外退出均已验证清理。52587000118 通过 WS 和 WSS。`windows/process.inc` 使用 Windows 10 起支持的进程创建作业列表，已验证崩溃恢复，尚未隔离用户权限。
- 2026-12-30　Windows 52582792201 复用 52573923329 与 52578536184 的源码分片，内核和 GUI 均核实五个网络符号的来源。GUI 从 71,757,312 字节压缩至 28,523,520 字节，压缩前后均验证 TLS 1.2、1.3 和错误证书拒绝。52583572717 通过动态页面、附件和公网检查，统一页面入口后，52583908196 和 Linux 52583922699 通过 WS 和 WSS，Android 52583936795 通过 WS。
- 2026-12-30　Android 重链 52578880978 的普通 APK 在 52579745916 通过 WebSocket，52579777730 通过公网，52579792236 的临时副本通过 Apache 条件读写。52579804981 开关 12 个动态页面后保留首个标签，四轮关页后 PSS 依次为 313,805、321,847、324,992、329,361 KiB，需长期跟踪。
- 2026-12-30　Android 52579763309 的配置、中文输入和生命周期作业通过。浏览作业首次运行单页导航时，第二次加载已取得两个脚本模块，后续 JSON 请求未到达，页面停在 Loading basket。同一 APK 的独立导航 52581434802 和完整浏览复测 52581419083 均通过，首次停顿原因尚未确认。
- 2026-12-30　Linux 52573145078 和 Android 52573164485 全量构建通过，作为新重链基准。Linux 52577445947 和 Android 模拟器 52577636988 通过带 WebCrypto 的动态页面。Android 52577652956、52577667608 和 52577681380 分别通过公网、测试副本同步和多标签压力检查，四轮关页后 PSS 为 330,191 至 337,454 KiB。
- 2026-12-30　Linux 的旧版与新全量包均在收到 WebSocket 关闭帧后退出。52578245769 定位到工作线程在锁释放后仍访问接收队列。使用 pthread 等待线程退出，按提交给传输队列的原始字节数通知 Blink。重链 52578866546 通过 52579657742 的 WS、WSS 中文通信和正常关闭测试，52579673583 的其他四组回归也通过。
- 2026-12-30　Windows 52572708523、Linux 和 Android 52572701087 的网络库独立检查通过。curl 8.24.0 对应源码报告 8.24.0-DEV，OpenSSL 3.5.10、zlib 1.4 和 Brotli 1.2.1 一致。52573181179 通过 Linux 和 ARM64 运行器上的配置文件及 HTTPS WebDAV 回归。已增加 TLS 版本协商、证书主机名和网页 WebCrypto 回归。
- 2026-12-30　Android 52564828386 通过 ARM64 连续 24 次绘制和关页。普通 APK 在模拟器 52565333275 通过公网，52566671633 通过重新安装后的配置恢复、旋转和中文输入，52565356375 通过 12 次动态页面开关，四轮关闭后 PSS 从 311,488 增至 328,668 KiB。测试专用副本 52566268395 和 Linux 52566290324 通过 Apache 同步回归。
- 2026-12-30　Windows 52559605812、Linux 52559778193 和 Android 52559707481 的浏览作业通过脚本历史与分支验证。Android 52559724242 通过公开网页，52561804713 通过清除测试数据后的配置恢复。52559707481 的生命周期作业在关闭标签时异常退出。独立运行 52559565676 开关 12 个动态页面成功，四轮关闭后进程 PSS 为 327,720 至 334,374 KiB。
- 2026-12-29　Linux 52551753679 和 Android 52551720634 完成 20 个分片全量构建。Android 52552765798 通过旋转、地址草稿、四标签与配置恢复，52554105573 通过系统输入通道中文提交。Windows 52552202579、Linux 52552961266 和 Android 52552765798 通过动态清单页。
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

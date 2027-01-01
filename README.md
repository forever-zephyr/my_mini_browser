# My Mini Browser

Windows x64 原生浏览器和 Linux x64 静态 CLI 已从源码链接 MiniBlink 132，支持脚本和 HTTP(S) 页面。Android arm64 已从源码生成开发 APK，NDK 静态程序通过 ARM64 运行器的页面和网络验证。当前只供开发验证，请勿用于日常上网、登录或处理敏感信息。所有编译、链接和运行测试都在 [GitHub Actions](https://github.com/forever-zephyr/my_mini_browser/actions) 执行。本地的 `ref/` 保存上游参考树，不提交到本仓库。

## 项目目标与进展

项目从固定版本的 MiniBlink 132 源码构建网页内核，自行生成 V8 快照和内置代码。MiniBlink 49 仅用于对照旧依赖。三端共用 [core/](core/) 的地址处理、配置、附件和 WebDAV 逻辑。可以在不同平台间同步主页、缩放和书签，网页自身的登录状态和表单内容不在同步范围内。

| 入口 | 谁负责网页 | 已验证的使用场景 |
| --- | --- | --- |
| [Windows 原生窗口](windows/main.cpp) | 每个标签一个子进程，最多 8 页 | 前进后退、保存附件、重开退出的页面 |
| [Linux 静态命令行](linux/main.cpp) | 每次访问启动一个进程，主进程检查超时和返回结果 | 执行页面脚本后提取标题或正文、下载附件、同步配置 |
| [Android 原生界面](android/Browser.java) | 最多 4 个独立页面服务，共享内存传递当前页画面 | 模拟器中的触控、中文输入、配置恢复、旋转和多页切换 |

当前重点是页面权限隔离、复杂网站兼容性、Android 真机和持续运行时的内存占用。macOS 暂缓。各项验收范围见 [features.md](features.md)，依赖来源和再分发准备见 [DEPENDENCIES.md](DEPENDENCIES.md)。

日常改界面或主程序时，GitHub Actions 可复用同平台、同指纹的内核链接包，仍会重新链接并测试应用。修改本平台的内核补丁、共享头文件或工具链会改变指纹。找不到可验证的匹配包时，从固定基线重编适配代码。可先[查看预检结果](#构建前检查可复用的内核)或[对照实际耗时](#内核缓存实测)。当前用 Actions 保存缓存。OCI 传输已在运行器的临时仓库验证，尚未接入 Docker Hub。

## 0.1.0-dev 开发包

三个开发包都支持[网页生成的文件上传](#网页文件上传)。Windows 和 Android 还支持[从系统选择文件上传](#从系统选择文件上传)。两端在刷新或前进后退需要再次发送表单时，会先让你[确认是否重提](#重新提交表单)。Linux 命令行会跳过需要确认的重提，保留第一次的回执。Windows 和 Android 也会在导航或关闭页面前提醒你处理[未保存的网站数据](#网站数据未保存)。Android 安装版本号 `versionCode` 为 25，可[取消配置导出和附件保存](#android-取消保存)。导入配置或选择 WebDAV 证书时可[取消读取](#android-配置和证书读取)。等待主文档响应时可[停止加载](#android-停止加载)。支持[用快捷键和工具栏复制、剪切及粘贴网页文字](#android-网页剪贴板)以及[逐页核对休眠确认](#后台标签与动画)，由主进程保存[网页本地存储](#android-安装版本-11-的网页本地存储)和[持久 Cookie](#android-安装版本-10-的持久-cookie)，[文件操作结束后释放临时授权](#android-安装版本-9-的文档授权)。网页和默认同步使用[内存中的系统证书](#android-网页的系统证书)。

三个开发包都支持[顶层导航的 SameSite 规则](#顶层导航和-samesite)、[跨站嵌入时隔离普通 Cookie](#跨站嵌入和-cookie)、[跨站嵌入页存储分区](#跨站嵌入页存储分区)、[网站数据保存失败提示](#网站数据未保存)、[网页发送二进制消息](#websocket-二进制消息)、[按范围管理持久 Cookie](#保存和清除持久-cookie)、[网页缩放](#网页缩放)和[逐站管理本地存储](#查看或清除一个网站的本地存储)。Windows 和 Android 支持[同一嵌入分区跨标签更新](#嵌入页跨标签更新)，也可从菜单[重试保存网站数据](#网站数据未保存)。Windows 支持[跨窗口更新网页存储](#windows-跨窗口更新)，Linux 可[按目标 IP 限制网页连接](#限制页面目标-ip)或[仅用 TCP](#页面仅用-tcp)。Android 支持[回收后台脚本内存](#android-后台脚本内存)、[后台位图压缩](#android-后台位图压缩)、[主进程保存附件](#android-保存附件)和[为本次 WebDAV 同步选择 CA 证书](#android-webdav-同步)。

登录 GitHub 后可下载，链接预计在北京时间 2027-01-07 22:20 至 2027-01-08 00:58 到期。页面权限隔离和再分发许可复核尚未完成。表中的 [Android 开发包](#android-覆盖安装与数据保留)每次单独签名，无法直接覆盖不同签名的旧安装。导出配置可保留主页、书签和缩放，卸载仍会删除网页草稿。

| 平台与构建 | 获取及启动 | ZIP SHA-256 |
| --- | --- | --- |
| [Windows x64 · c78c94c](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52982905263) | [下载 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52982905263/artifacts/18336758072)，运行 `MyMiniBrowser.exe` | `47938d9b964104f44a0bfb1e58fb68ecd52ddc6712459c49e96ef3cc1e1858eb` |
| [Linux x64 · 3d8cd13](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979201414) | [下载 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979201414/artifacts/18336117129)，解压后执行 `chmod +x mmb` 和 `./mmb --version` | `974aa657b52a9cc44af6969546667207f9f5ec284276bc69f09dd196da97fb90` |
| [Android arm64 · 6d6a872](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53003809479) | [下载 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53003809479/artifacts/18344724518)，解压得到 `MiniBrowser-dev.apk`，最低 Android 8.0 | `7fcc5b51242888daf6b2bec2b3f3b9828d9646eaad393277ad2138c31b144667` |

解压后可以用下表核对单个文件。

| 文件 | 解压后字节数 | 文件 SHA-256 |
| --- | ---: | --- |
| `MyMiniBrowser.exe` | 28,615,680 | `18fa839851526912be8974684ed8a167f1eadfed9e9432af74f51df7449de5a1` |
| `mmb` | 34,073,848 | `aa9aa980cc6b68cef9ce8e6fb7d62a8b97d6cb61440b3fc34ad641baa5ede111` |
| `MiniBrowser-dev.apk` | 95,908,360 | `db699f0c254674f2c043fe17b912cd0414218717e74d6b9d543985448f7d2ae5` |

Windows 可在等待主文档响应时[停止加载](#windows-停止加载)，并向网页提供[功能键、方向键和编辑键的名称与位置](#windows-键盘与焦点)。Windows 和 Android 支持[点击网页链接打开新标签](#网页链接打开新标签)。关闭新标签后，原页面和草稿仍保留。Android 支持[网页剪贴板](#android-网页剪贴板)和[连续按键与文字输入](#按键和文字的先后顺序)。

#### 当前开发包的验证

[Windows 压缩后的程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52982905263)通过了[键盘与焦点](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983791966)、[停止加载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983807225)、[常规浏览及页面恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983824254)、[表单历史](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983849329)、[新标签链接](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983870939)、[导航保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983889372)和[公网 TodoMVC](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983911759)。键盘与停止测试下载的可执行文件摘要均与上表一致。

[Linux 重编后的 CLI](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979201414)与此前 `1a330a7` 的可执行文件摘要一致，[四项回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52980862744)覆盖公网 HTTPS、真实附件、网页脚本和临时 Apache WebDAV 服务上的创建、读取、更新与冲突处理。

[Android 安装版本 25](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53003809479)通过[宿主和 ARM64 组件检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53003445334)。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004481904)用原始 APK 核对了 Example Domain 和 IANA 的 HTTPS 地址与标题。[系统选择器测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004499193)拒绝超限响应，并在旋转后保存和读回完整的 16 MiB 附件。

同一 APK 通过了[八项基础回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004528948)、[取消保存](#android-取消保存)、[系统文件选择](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53005236939)、[上传中断与重试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004558836)、[配置和证书读取](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004541924)及 [WebDAV 同步](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004570674)。[两条升级路径](#android-覆盖安装与数据保留)使用临时重签的副本。界面验证均使用 Android 14 模拟器，真机仍待测试。

[八次冷启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53005182162)均只请求一次主页，无自动重试。[停止加载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53005207301)关闭三次挂起的连接并保留原页草稿。按住停止时页面已加载完毕，松手未误触刷新。[页面恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53005218502)中，脚本加载中断后，只有手动重新访问才再次请求文档和脚本。

[三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53006050925)确认下载链接、构建提交、文件大小和摘要相符，Android 的安装版本、升级输入和三个 APK 成员一致。许可审核进度见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。

#### Android 安装版本 24 的验证记录

[Android 安装版本 24](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995063581)复用内核构建 `52979184056`，通过[宿主及 ARM64 组件检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995001418)。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995465217)用两个页面进程分别打开 Example Domain 和 IANA，核对了 HTTPS 地址和标题。与版本 23 相比，安装清单与 DEX 有变化，ARM64 原生库的 SHA-256 相同。

同一开发包通过[八项基础回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995497536)、[系统文件选择](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995445979)、[上传中断与重试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995429807)、[配置和证书读取](#android-配置和证书读取)以及 [WebDAV 同步](#android-webdav-同步)。[旧版覆盖安装](#android-覆盖安装与数据保留)使用临时重签的副本。上述界面检查均在 Android 14 模拟器完成，真机仍待验证。

[连续八次冷启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52999673838)每次只请求一次已保存的主页，没有自动重试。[停止加载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52999641951)关闭了三次等待中的连接，保留原页草稿。按下停止后页面恰好加载完成，松手没有触发刷新。[页面恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52999655269)只替换已退出的页面进程。[附件保存](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52999625565)拒绝超限文件，在系统选择器内旋转后仍能逐字节读回 16 MiB 文件。

#### Android 安装版本 23 的验证记录

提取两端共用的主文档取消代码后，[重新构建的 Android APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979184056)通过了[停止加载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52980013206)和[八项默认回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52980042119)。[公网 HTTPS 测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52980026552)核对了安装清单、DEX 和原生库，三者与当时的版本 23 各自相同。重新构建时的临时签名不同。

[Android 安装版本 23](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974083279)通过了[宿主和 ARM64 组件检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974048706)。Android 14 模拟器上，[停止加载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974415637)能断开挂起的连接并保留原页草稿。[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974436429)在两个页面进程中分别打开 Example Domain 和 IANA。[页面恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974457012)验证了下载脚本时页面进程退出，只有手动重新访问才会再次请求文档和脚本。

[八项默认回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974487718)覆盖浏览、配置恢复、生命周期、中文输入、选区、连续按键、剪贴板和快捷键。可在 [Android 工作流](.github/workflows/android-ui.yml) 选择 `suite=all` 和 `build=52974083279` 复现。停止加载需另选 `suite=stop`。

同一开发包通过了[公网待办](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974876382)的剪切粘贴改名、勾选和两次重启，[连续八次冷启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974893357)每次只请求一次主页，无自动重试。[分段加载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974908937)连续完成 40 轮脚本模块导入、Fetch 和 UTF-8 JSON 提交。结束时模拟器上主进程和一个页面进程合计 PSS 为 365,350 KiB，其中 56,539 KiB 在交换区。[表单历史](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974471842)也通过了跨站导航、重提确认和过期确认处理。[从版本 1 和 22 升级](#android-覆盖安装与数据保留)后配置和草稿均保留。早前启动和公网访问时两次原生崩溃的原因仍未确定。

[本次三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52984356801)确认上表中的下载地址、构建提交、ZIP 和单文件摘要均与实际产物一致。[版本 23 首次复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52975867763)时，Windows、Linux 均使用 `1a330a7`。当时的检查范围见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。

#### 安装版本 22 同期的浏览和存储回归

[Android 版本 22](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52960935673)通过了[宿主和 ARM64 组件检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52960903862)。[剪贴板快捷键测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52961716628)验证了网页中的选区、系统剪贴板、连续剪切粘贴、焦点变化、密码框和中文表单。[公网 HTTPS 测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52961732513)在两个页面进程里分别载入 Example Domain 和 IANA。以上界面测试使用 Android 14 模拟器，外接键盘真机验证仍待完成。

[八项默认回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52962873713)覆盖浏览、配置恢复、生命周期、中文输入、编辑选区、连续按键、工具栏和输入法剪贴板、键盘快捷键。连续按键检查逐一核对 124 个网页事件。在 [Android 工作流](.github/workflows/android-ui.yml) 选择 `suite=all` 和 `build=52960935673`，保持 `public_sites` 关闭即可复现。

[公网待办应用](#公网待办应用)首次加载时页面进程在编辑前退出。原包在新模拟器上通过了剪切粘贴改名、连续输字改名和两次重启验证，首次退出原因仍未确定。

Android 14 模拟器上，[连续八次冷启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52961748187)没有自动重试，[双标签读写和清理后重启](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52961771706)也通过了。上个版本的[启动崩溃](#android-冷启动与显示)尚未定位。使用临时证书的[覆盖安装](#android-覆盖安装与数据保留)验证了升级后配置和草稿仍可读取。[三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52962919107)比对通过，具体范围见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。

#### 安装版本 21 同期的浏览和存储回归

[Android 版本 21](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52954603823) 通过了[宿主和 ARM64 组件检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52954359200)、[网页剪贴板](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52955178603)、[系统证书和公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52955191890)以及[前后台页面可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52955595483)验证。Windows 与 Linux 沿用版本 20 同期的构建。

[Android 七项默认回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52956782133)已通过，覆盖基本浏览、配置恢复、生命周期、中文输入、选区、连续按键和剪贴板。另测了[链接打开新标签](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52955584453)、[公网待办应用连续改名](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52955641643)及[覆盖升级](#android-覆盖安装与数据保留)。[存储测试首次重启](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52955823738)在页面内核就绪前连续退出，[同一 APK 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52957129436)完成了双标签同步、逐站清理和重启。详见[冷启动记录](#android-冷启动与显示)。

[三端复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52956424134)核对了开发包、安装版本、下载链接、ZIP 和解压文件摘要。[复核材料](DEPENDENCIES.md#三端开发构建的复核材料)包括 76 份编译清单、118 份文本及 41 份去重文件头声明。

#### 安装版本 20 同期的浏览和存储回归

[三端复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949856177)核对了下载链接、提交号、ZIP 和程序摘要、Android 升级目标及 [APK 内的三个文件](DEPENDENCIES.md#三端开发构建的复核材料)。[复核材料](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949856177/artifacts/18323473109)包括 76 份编译清单、118 份文本和 41 份去重文件头声明。

| 检查内容 | Windows x64 | Linux x64 | Android 14 模拟器 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52948594799) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52948526308) | [系统证书与公网网页](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52948207553) |
| 网页链接打开新标签 | [鼠标点击](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949345641) | 单页 CLI | [触屏点击](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949326979) |
| 切换标签和后台恢复 | [窗口最小化与还原](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949903132) | 单页 CLI | [页面可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949104883) |
| Cookie 与导航 | [同站和跨站](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52948609233)、[历史与刷新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949917105) | 见[导航测试](#顶层导航和-samesite) | [同站和跨站](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52948225744)、[历史与刷新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949084463) |
| 站点存储 | [双窗口同步和清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949886843) | [并发写入和旧格式](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949931192) | [双标签清理和重启](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949871941) |

Android 使用 API 34 x86_64 模拟器转译 ARM64 应用。[默认六项](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949071824)覆盖基本浏览、配置恢复、生命周期、中文输入、选区和连续按键，并核对了 124 个按键和输入事件。版本 1 和 19 分别[升级到版本 20](#android-覆盖安装与数据保留)后，原有配置和草稿均保留。另有 [ARM64 Linux 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52947391557)检查 NDK 静态程序，尚缺 Android 真机结果。

#### 安装版本 19 同期的浏览和存储回归

[三端复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52942559290)已核对当时的下载链接、提交号、ZIP 和解压文件摘要，以及 Android 升级目标和 [APK 内部文件](DEPENDENCIES.md#三端开发构建的复核材料)。[复核材料](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52942559290/artifacts/18320791148)包括 76 份编译清单、118 份文本和 41 份去重的文件头声明。

| 检查内容 | Windows x64 | Linux x64 | Android 14 模拟器 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941189735) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941441937) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52943092993/job/163913921641) |
| 公网待办应用 | [全选改名](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941201480) | [筛选和清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941454633) | [核对高亮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941124315)、[连续按键](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941082258) |
| 网页输入 | [全选和焦点](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941176389) | 不适用 | [按键顺序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52943092993/job/163913922002)、[选区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52943092993/job/163913922152)、[中文输入](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52943092993/job/163913922064)、[双击](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941146955) |
| 多页写入和重启 | [嵌入组件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941215701) | 不适用 | [嵌入组件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941174886)、[四个标签](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941191905) |
| 网页本地存储 | [双窗口写入和重启](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52943383145) | [并发写入与按站清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52943395775) | [双标签同步、清理和重启](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52943370562) |

Android 使用 API 34 x86_64 模拟器转译 ARM64 应用。[默认的六项回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52943092993)均通过，覆盖浏览、配置恢复、生命周期、中文输入、选区和连续按键。[证书检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941136848)访问两个公网 HTTPS 页面。用临时证书从版本 1 和 18 [覆盖安装到版本 19](#android-覆盖安装与数据保留)后，重启仍能读到原有配置和草稿。另有 [ARM64 Linux 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52940213664)执行 NDK 静态程序检查，尚缺 Android 真机结果。

#### 安装版本 18 同期的浏览和存储回归

[复核工作流](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52937089779)已核对下载链接、提交号、ZIP 摘要、解压文件的大小及摘要、Android 升级目标与 [APK 内部文件](DEPENDENCIES.md#三端开发构建的复核材料)。[复核材料](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52937089779/artifacts/18318188229)包括 76 份编译清单、118 份文本和 41 份去重的文件头声明。

| 检查内容 | Windows x64 | Linux x64 | Android 14 模拟器 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935296352) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935507543) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935133883) |
| 公网待办应用 | [全选改名](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935286776) | [筛选和清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935516858) | [双击和全选改名](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52936637557) |
| 网页输入 | [全选和焦点](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935274427) | 不适用 | [中英文输入](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935133883/job/163887305154)、[选区和批量编辑](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935120287)、[双击](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935183147) |
| 多页写入和重启 | [嵌入组件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935268026) | 不适用 | [嵌入组件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935162398)、[四个标签](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935176880) |

[Android 网页证书](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935148228)验证了两个公网 HTTPS 页面和系统信任根。已用临时签名分别从版本 1 和 17 [覆盖安装到版本 18](#android-覆盖安装与数据保留)。模拟器为 API 34 x86_64，使用 ARM64 转译。另有 [ARM64 Linux 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52934375864)执行 NDK 静态程序检查，尚缺 Android 真机结果。

#### 安装版本 17 同期的浏览和存储回归

[三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930724062)逐一核对了下载表中的链接、提交、ZIP 摘要、解压文件大小和摘要，以及版本 17 的升级输入和 [APK 内文件](DEPENDENCIES.md#三端开发构建的复核材料)。[复核材料](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930724062/artifacts/18314944511)包含 76 份编译清单、118 份文本和 41 份去重的文件头声明。

| 检查内容 | Windows x64 | Linux x64 | Android 14 模拟器 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930114707) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926905732) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926499693) |
| 公网待办应用 | [全选改名](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930095329) | [筛选和清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926890414) | [双击改名](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926439316) |
| 网页输入 | [选区和焦点](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930075531) | 不适用 | [点按](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926424580)、[输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926486701) |
| 多页写入和重启 | [嵌入组件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930141880) | 不适用 | [嵌入组件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52927627259)、[四个标签](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52927642571) |

Android 版本 17 在[两个公网 HTTPS 页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926509669)核对了地址、页面标题和系统证书使用情况。[覆盖安装](#android-覆盖安装与数据保留)分别从版本 1 和 16 升级。

#### 安装版本 16 同期的浏览和存储回归

[上期复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52921742345)记录了 `7eb5af5` 的三端构建和文件校验结果。

Windows 和 Android 的写入页曾在 72 个组件中只收到 64 份回执。这次两端都在原页面收齐 72 份，重启后读回全部草稿和回执。测试期间每页同时登记的上限仍是 64 个分区，详见[等待期间的写入和名额释放](#嵌入页跨标签更新)。

| 检查内容 | Windows x64 | Linux x64 | Android 14 模拟器 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919601424) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919859536) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919434071) |
| 常规存储和重启 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919619045) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919875565) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919460260) |
| 嵌入分区隔离 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919643534) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919890782) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919490021) |
| 同一分区跨标签更新 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919632661) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919477141) |
| 等待写入、组件轮换及重开 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919588339) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919406253) |

Android 安装版本 16 还通过了[两个公网 HTTPS 页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919423305)和[四个标签同时编辑](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919447382)的检查。四个标签共核对 512 次主进程写入和 1,536 次跨页更新，冷启动后四份草稿都能读回。

#### 安装版本 15 同期的浏览和存储回归

[版本 15 同期的复核记录](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52916334517)保留了当时的三端构建和文件校验结果。

Android `ca9dad3` 修复了[后台标签在确认休眠时刷新](#后台标签与动画)后被误关的问题。[常规回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52914869334)覆盖浏览、配置、旋转、后台恢复和中文输入。[双页 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52914859263)、[导航前提醒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52914882997)、[关闭前提醒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52914895682)及[两条覆盖安装路径](#android-覆盖安装与数据保留)均已通过。当时的 Windows 和 Linux 沿用下方 `4605f7a` 的程序。

[版本 15 存储回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52915979005)核对了双标签写入、删除、逐站清理和重启后读回。[嵌入页更新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52915990110)中，同页替换组件后仍收齐了 64 份回执，重启后能读回 72 个来源的草稿。[四轮多页测试](#android-多页稳定性与资源回收)另检查了进程、线程和描述符数量。

#### 安装版本 14 同期的浏览和存储回归

[版本 14 同期的复核记录](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52912870993)保留了三个开发包及其依赖清单的校验结果。

`4605f7a` 修复了[页面内替换嵌入组件后收不到更新](#嵌入页跨标签更新)的问题。Windows 和 Android 从 61 份实时回执恢复到 64 份。Android 还通过了[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911568517)、[四个标签同时编辑](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911582744)和[两条升级路径](#android-覆盖安装与数据保留)。四个标签共核对 512 次主进程写入和 1,536 次跨页更新，冷启动后四份草稿都能读回。

| 检查内容 | Windows x64 | Linux x64 | Android 14 模拟器 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911835054) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911915710) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911628856) |
| 常规存储和重启 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911822529) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911902645) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911619803) |
| 嵌入分区隔离 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911813697) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911892035) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911609392) |
| 同一分区跨标签更新 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911804098) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911593510) |
| 同页替换组件及连续导航 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911792822) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911556978) |

#### 安装版本 13 同期的浏览和存储回归

[安装版本 13 同期的开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52908729837)记录了 `38a02eb` 的三个程序和 APK 内文件的校验结果。

`38a02eb` 修复了[连续导航后部分嵌入页收不到更新](#嵌入页跨标签更新)的问题。Windows 和 Android 各验证 64 个实时回执，并在重开后读回 72 份草稿。Android 还通过了[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907240939) 和[两条覆盖安装路径](#android-覆盖安装与数据保留)。

| 检查内容 | Windows x64 | Linux x64 | Android 14 模拟器 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907538674) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907569909) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907425446) |
| 常规存储和重启 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907523868) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907556906) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907414478) |
| 嵌入分区隔离 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907509450) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907541610) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907263678) |
| 同一分区跨标签更新 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907498121) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907253134) |
| 40 和 72 个来源连续访问 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907488849) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907228853) |

#### 安装版本 12 同期的浏览和存储回归

[安装版本 12 同期的开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52902402661)记录了 `9403ab0` 的三个程序和 APK 内文件的校验结果。

`9403ab0` 修复了[多个嵌入页同时保存草稿](#嵌入页跨标签更新)时可能遗漏更新的问题。Windows 和 Android 各用 40 个不同来源的组件验证双向写入和重开。Android 安装版本 12 还通过了[双页公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900594693)和[四页同时编辑](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900621396)。后者核对 512 次主进程保存和 1,536 次跨页更新，强制停止后能读回四份最终草稿。

| 检查内容 | Windows x64 | Linux x64 | Android 14 模拟器 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901322443) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901337361) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901283957) |
| 常规存储和重启 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900569394) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900942333) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901298493) |
| 嵌入分区隔离 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900581030) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900954204) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901306849) |
| 同一分区跨标签更新 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900558416) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900607764) |
| 40 个分区同时更新 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900546458) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900578003) |

#### 安装版本 11 同期的浏览和存储回归

[当时的复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878999698)核对了 76 份编译清单、118 份文本和 41 份去重的文件头声明。

以下测试使用 `38a91f6` 的开发包。Windows 和 Linux 使用压缩后的程序。Android 使用 Android 14 模拟器，基本浏览一项包括配置、前后台切换和中文输入。另有[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877489982)、[文档授权](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877600905)和[页面退出恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877611622)的独立测试。

| 检查内容 | Windows x64 | Linux x64 | Android arm64 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878004058) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877951896) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877590921) |
| 网站存储与清理 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878013784) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877963740) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877501930) |
| 嵌入分区 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878025829) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877973791) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877512092) |
| 配额与重试 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878037501) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877984920) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877544868) |
| 同一分区跨标签更新 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878047802) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877522438) |
| 并发写入 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878060866) | 包含在配额测试中 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877532339) |
| 关闭前提醒 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878072603) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877568270) |
| 导航前提醒 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878082818) | 不适用 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877580031) |
| 磁盘空间不足 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878094397) | 包含在配额测试中 | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877556672) |

#### Android 安装版本 11 的网页本地存储

页面启动时不再接收应用资料目录。[网页存储后端](ci/site-data.inc)通过[独立套接字](android/storage-channel.inc)按记录名读取、检查或提交本次改过的键。[主进程](core/site_files.cpp)在锁内读取最新记录，再合并改动或清空该存储区。写入临时文件并同步后才替换原文件。与旧版共用文件名、[UTF-16 记录格式](core/storage_records.hpp)及每个存储区 10 MiB 的配额。Windows 和 Linux 继续使用原来的文件访问方式。

[对照测试](tests/android_cookie_store.py)在两个端口访问网页，核对两个标签的增删和通知、取消清理、逐站清理和重开。两版的这些操作都成功。[版本 10](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52876036581)的 6 次替换均无法从临时文件名确认进程，未通过新增断言。[版本 11](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877465617)的 6 次替换均带主进程号。复现时在 [Android 工作流](.github/workflows/android-ui.yml) 选择 `suite=sitefiles` 和 `build=52876864717`。[观察程序](tests/android_cookie_writer.c)在模拟器上配对重命名事件，只读文件名。

[ARM64 测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877265425)在第五条连接停在半条消息时，通过另外四条连接合并了 80 个键。测试还覆盖旧格式中文与表情、空键、空值、内嵌零、未配对的 UTF-16 代理项、配额、文件锁、链接、畸形消息和断连。[模拟器低空间测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877556672)在可用空间为 4,190,208 字节时保留原有 30 字节文件。释放空间后，同页重试写成 6,291,476 字节，冷启动读回的文件摘要一致。

[四页测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878413929)记录了主进程的 5 次持久 Cookie 替换。从单页到四页、休眠三页、重新打开一页再关闭，`PageCookies` 与 `PageStorage` 各自的线程数都依次为 1、4、1、2、1，原前台会话保留。两段测试各核对 7 次请求。[首次运行](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877477948)中模拟器切页和输入第二个地址用了约 29 秒，超过测试服务器的 25 秒等待上限。该项测试改为最多等 60 秒，仍需两个请求都到达才响应。浏览器超时未变。[偏好回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877622480)另核对了 25 次访问及清除操作。

文件暂不可写时可[重试保存](#网站数据未保存)。通信中断后页面不会自行写文件，该页的新改动可能丢失。页面仍与主进程共享应用 UID，可访问应用文件和网络。主进程检查记录名格式，尚未按页面来源限制可请求的记录。第三方分区仍由内核选择。

#### 安装版本 10 同期的浏览和 Cookie 回归

以下测试使用 `d5e25a1` 的开发包。Windows 和 Linux 均测试压缩后的程序。Android 使用 Android 14 模拟器，基本浏览一栏含配置、前后台切换和输入法检查，另测了[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872306583)、[文档授权](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872333602)和[页面退出恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872347708)。

| 检查内容 | Windows x64 | Linux x64 | Android arm64 |
| --- | --- | --- | --- |
| 基本浏览 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872722625) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872661120) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872319049) |
| 持久偏好与清理 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872733709) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872671332) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872251515) |
| 跨站嵌入 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872746575) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872685799) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872266076) |
| SameSite 导航 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872759527) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872697811) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872277144) |
| 导航历史 | [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872769683) | [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872710829) | [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872291913) |

#### Windows 已有配置的权限检查

[Windows `48dde37`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52861743807)复用 `52856507291` 的内核，跳过内核编译。程序从 71,913,984 字节压至 28,606,464 字节。压缩前后都通过窗口自检、TLS 1.2 和 1.3、未知证书及主机名错误检查。

[普通窗口](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862075996)在旧配置目录带有仅向新文件传递的共享读取授权时显示受影响位置，退出后原有权限和空目录均未变。测试改为只允许读取属性后，窗口正常启动，授权仍保留。该运行还验证了公网 HTTPS、页面恢复、历史记录和附件保存。遇到同类提示时请参考[恢复步骤](#windows-提示配置或网站数据存在共享授权)。

同一压缩包通过[双账户验证](#windows-双账户验证)、[双窗口存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862087932)、[偏好迁移与清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862101269)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862148768)、[空间不足与重试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862124011)、[系统文件选择](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862135664)和 [WS 与 WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862162978) 测试。

[两窗口交替写入](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862112370)在约 348 秒内逐次核对了 4,096 次改动的旧值和新值。两个宿主和两个可见页面合计私有内存较首次采样增加 2,684 KiB，句柄减少 8 个。第三个窗口读到了最终值，且会话存储为空。两窗口同时写入同一键后结果一致，重启仍能读回。这是一次运行的采样。

[上一批开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52869422642)核对了当时各包的下载链接、构建提交、大小和摘要，以及 Android 安装版本 9 的清单、DEX 和 ARM64 库。

#### Android 安装版本 10 的持久 Cookie

[双标签测试](tests/android_cookie_store.py)让两个页面分别设置阅读偏好，再检查合并、清除、旧页面继续访问和重启后的结果。[版本 9](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52871074841)与[版本 10](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872239418)的 7 次请求和页面检查都通过。两次测试各观察到 5 次文件替换。旧版由两个页面进程写入，未通过新增的写入进程检查。新版全部由主进程写入。这两次运行使用当时的 `suite=cookiestore`。从安装版本 11 起，该用例还会检查网页本地存储线程。[观察程序](tests/android_cookie_writer.c)只在一次性模拟器中配对重命名事件，从临时文件名读取进程号，不读取 Cookie 内容。

[主进程](android/Browser.java)为每个页面服务创建一对套接字。[页面端](android/cookie-channel.inc)只提交持久记录的增改和删除，主进程在文件锁内合并，解锁后返回仍有效的持久记录。会话 Cookie 留在原页面进程。文件暂时不可用时，下次同步可重试。通信中断后，该页面只使用内存，关闭后可能丢失未保存的偏好。

[四标签复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52874147805)先重跑上述双标签检查，再让四页同时保持打开。主进程的 `PageCookies` 工作线程从 1 个增至 4 个，休眠三个后台标签后只剩前台页的原线程。重新访问第三页时建立新线程，关闭该页后回到 1 个。第三页删除的持久偏好在第四页下次访问时消失，第四页自己的会话偏好仍在。两阶段各核对 7 次 HTTP 请求及页面结果。

[ARM64 检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52871907824)用四个工作线程合并 80 次更新，并验证残缺消息、超长输入、断连和旧格式迁移。[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872306583)验证了两个标签的地址、标题及证书文件清理。页面服务与主进程仍共用应用 UID，页面端会收到完整的有效持久记录，仍能访问应用文件和网络。跨网站的 Cookie 选择由浏览内核执行。

#### Android 安装版本 9 的文档授权

[版本 8 的对照测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52865306011)中，服务器已收到完整的 16 MiB 文件，文档提供方仍能查到浏览器有权读取原文件。[版本 9](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867454506)改由临时窗口接收系统选择结果。主窗口只收到一次性编号。上传读取和附件保存各用一个非导出的服务管理授权，操作结束时释放。版本 9 至 23 的配置导入、导出和 WebDAV 证书读取与附件保存共用串行队列。[版本 24](#android-配置和证书读取)将配置和证书读取分开处理。

[宿主检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867444717)和[构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867454506)均已通过。只改动 Android 宿主时，构建复用了 `52856266118` 的内核，跳过内核编译。与版本 8 相比，APK 中的 ARM64 库摘要相同。[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867818609)核对了两个标签的地址和标题，运行前后都没有在应用目录发现系统证书副本。

在 Android 14 模拟器上，[独立文档服务](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867753663)观察到 10 次读授权生效并释放，包括截断、打开时取消、超时、切页、退到后台和导航。5 次管道停顿时都只有读权限，旋转屏幕后等待超时的一次在 29.747 秒关闭读取端。[系统选择器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867766867)、[配置往返](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867792303)、[16 MiB 附件保存](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867806240)和[浏览、四页切换与输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867830332)均通过。

[WebDAV 实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867779566)验证了证书输入被拒绝和显示指纹时，系统都已收回文件访问权限。随后在运行器上的 Apache 服务实际创建、更新并拉取配置。并发修改返回 412，重启后可以读回已拉取的配置。

[并发测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867742555)用临时 APK 延迟附件回执，同时让网页读入之前保存的 128 KiB 文件，逐字节核对内容。读完时系统只列出待保存附件的写权限，保存超时后授权列表为空。八种附件传输情况都通过。[共用服务的早期实现](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867103778)也通过了这个用例。分开服务是为了让两个任务独立结束，测试没有复现共用服务导致的额外滞留。

#### Android 安装版本 8 的网页证书

[普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52856266118)在 Android 14 模拟器上用两个页面服务分别打开 example.org 和 IANA。[版本 7 对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52855534864)能打开两站，启动和访问完成后均检测到 `roots.pem`，因此未通过新增检查。[版本 8](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857116488)两次检查均未发现证书副本，两个标签的标题、地址和进程符合预期。

[宿主检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52856259553)验证了 JNI 入口、帧传递、文件选择和单次 CA 读取器。独立 NDK 程序在 ARM64 上验证了 TLS 1.2 和 1.3，拒绝未知证书及错误主机名。[加密 WebSocket 测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857127537)用只加入回环 CA 的临时测试副本验证文本、二进制、Blob 顺序和正常关闭。

普通 APK 通过[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857166596)、[文件选择及 16 MiB 上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857153674)和[文档服务读取、取消及超时](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857221770)。[启动恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857181478)用临时副本模拟页面退出和延迟启动，验证自动重启一次、保留其他标签及达到重试上限后等待用户操作。

#### Windows 新建目录的访问权限

[Windows `eddf407`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52849929448) 阻止父目录的共享读取授权传入新建的配置和网站目录。构建复用 `52829531789` 的内核，跳过内核编译，程序由 71,905,280 字节压至 28,604,416 字节。压缩前后均检查离线页面和网络导航。压缩版通过[双账户复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52851630971)、[双窗口存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52851644163)、[Cookie 偏好迁移](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52851617698)、[窗口与公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52850458766)、[空间不足](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52850474765)、[配额争用](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52850489155)和[文件选择](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52850502933)。

[当时的三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52852210682)核对了该批次的构建提交、下载链接、ZIP 和程序摘要，以及 Android 安装版本 7 的清单、DEX 和 ARM64 库。复核包包含 76 份编译清单和 118 份文本，见[下载与覆盖范围](DEPENDENCIES.md#三端开发构建的复核材料)。[缓存预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52852223429)确认三端均可从 Actions 复用内核。

#### Android 安装版本 7 的文档服务取消操作

[Android `2779fb4`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842158146) 修复了[打开文件时无法取消](#从系统选择文件上传)的问题。[源码检查与 ARM64 测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842151869)通过。新包和上一个版本都从 `52829519679` 恢复了已核对的链接包，跳过内核编译，使用各自的界面代码重新链接应用。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842467472)通过单选、多选、取消、超限、替换控件、跳转和旋转检查。同一 APK 通过[慢速文档服务](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842452944)、[浏览、配置、生命周期与输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842481624)和[两条升级路径](#android-覆盖安装与数据保留)。

[三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52843939199)核对了下载表、APK 中的清单、DEX 和 ARM64 库，复核材料包含 76 份编译清单和 118 份文本。见[复核 ZIP 与文件摘要](DEPENDENCIES.md#三端开发构建的复核材料)。

#### Android 安装版本 6 的后台读取验证

[Android `97724d9`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52839759625) 将安装版本升到 6。文件读取独立于配置和 WebDAV，支持[取消和超时](#从系统选择文件上传)。[源码检查与 ARM64 测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52839751378)通过。构建复用了 `52829519679` 的内核，按当前提交重新链接应用，跳过了内核编译。

Android 14 模拟器已通过[系统文件选择与旋转](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52840077189)、[网页生成文件上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52840106378)和[附件保存](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52840134265)。上传和保存均核对了完整的 16 MiB 文件。[浏览、配置恢复、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52840091908)、[42 次表单请求](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52840120605)、[后台可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52841499408)、[关闭保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52841514774)、[导航保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52841527154)和[两条升级路径](#android-覆盖安装与数据保留)均通过。[三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52841353233)逐项比对了当时的下载表、76 份编译清单、118 份文本和 [APK 内三个文件的大小及摘要](DEPENDENCIES.md#三端开发构建的复核材料)。

#### Windows 后台读取上传文件

[Windows `f5b7a2a`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837428129) 复用了 `52829531789` 的已校验内核，程序由 71,903,744 字节压至 28,605,440 字节。压缩后通过[文件锁与上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837880208)、[网页生成文件上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837921117)、[表单重提](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837907777)、[键盘与焦点](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837893471)以及[窗口、附件与公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837882634)。Linux 沿用下列构建。

同一份压缩程序通过[关闭保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52838315925)、[导航保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52838329327)和[窗口可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52838303618)。[三端复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52838526066)已核对当时的下载表、APK 内部文件、76 份编译清单和 118 份文本，详见[复核材料](DEPENDENCIES.md#三端开发构建的复核材料)。

#### 系统选择文件开发包的验证记录

- 上一版 Windows `2fb2c0a` 从 71,899,136 字节压到 28,603,392 字节。压缩后通过[系统文件选择](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833114038)、[网页生成文件上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52830628167)、[表单重提](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52830647309)和[窗口、附件与公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52830664422)。
- Linux 从 90,353,960 字节压到 34,073,352 字节。压缩后的文件与上一批逐字节相同。通过[网页上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52830835262)、[表单重提](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52830846806)和[公网 HTTPS、附件、模块与 Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52830861225)。
- Android 安装版本 5 在[原生 ARM64 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52831526792)验证画面传递和选取文件的数据格式。[开发 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52831550478)复用了 `2fb2c0a` 的内核，修正了打开系统选择器时 Activity 暂停可能误发取消的问题。Android 14 模拟器通过[系统文件选择](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52832772959)、[网页生成文件上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52832783132)、[42 次表单请求](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52832795789)、[附件保存](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52832811676)、[浏览、配置、生命周期与输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52832826010)以及[两条升级路径](#android-覆盖安装与数据保留)。
- [上一批三端开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833877028)核对了下载表、76 份编译清单和 118 份文本。APK 内的清单、DEX 和 ARM64 库摘要见[复核记录](DEPENDENCIES.md#三端开发构建的复核材料)。[再次复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52835821477)直接从 APK 读取并逐项比对了该表的三个文件名、大小和 SHA-256。

#### 网页上传开发包 `e427c86` 的验证记录

- Windows 从 71,888,384 字节压到 28,587,008 字节。压缩后通过[文件上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824002617)、[表单重提](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824148242)、[跨站导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824162752)和[窗口、附件与公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824178955)。
- Linux 从 90,353,960 字节压到 34,073,352 字节。压缩后通过[文件上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52823972762)、[脚本刷新表单](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824107908)、[跨站导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824120618)和[公网 HTTPS、附件、模块与 Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824135097)。
- Android 通过[宿主与帧传递](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822738920)、[独立 ARM64 页面检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822767160)和[模拟器文件上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52823569162)。同一 APK 还通过[模拟器浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52823868448)、[表单重提](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52823835847)、[跨站导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52823849131)以及[两条覆盖安装路径](#android-覆盖安装与数据保留)。
- [三端复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824844276)核对提交、ZIP、程序、APK 成员、76 份编译清单和 118 份文本。与上一批相比，Android 清单和原生库的摘要已变化，DEX 摘要不变。见[复核记录](DEPENDENCIES.md#三端开发构建的复核材料)。

#### 表单历史开发包的验证记录

- Windows `57cf808` 从 71,887,872 字节压至 28,585,984 字节，压缩后通过[表单重提](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52814756496)、[跨站导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52814770281)、[刷新与重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52814785325)、[窗口与附件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52814802429)和[导航草稿保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52814815451)。
- Linux `d1f02c6` 从 90,353,960 字节压至 34,072,512 字节，压缩后通过[脚本刷新表单](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813014126)、[跨站导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813026879)、[刷新与重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813042976)、[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813059416) 和 [公网 HTTPS、附件、模块和 Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52814859170)。
- Android `8de6889` 通过[宿主与帧传递](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815009255)和 [ARM64 独立页面检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815020257)。与上一批安装版本 2 的 APK 相比，更新了表单重提确认和页面历史处理。Android 14 模拟器已通过[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815469650)、[跨站导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815437661)、[刷新与重新访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815453927)、[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52819791056)、[五种表单跳转](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817857270)以及[两条覆盖安装路径](#android-覆盖安装与数据保留)。
- Android [首次表单检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815424020)在打开首页时连续两次退出，未进入表单操作。同一 APK 随后通过[表单复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52816563857)和 [8 次冷启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52816576980)。详见[故障与复测范围](#android-冷启动与显示)。
- [开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815890068)核对了三端包及编译清单、Android 表单确认界面标记、Linux 和 Android 内核的表单入口。解压后的 APK 成员大小和摘要见[复核记录](DEPENDENCIES.md#三端开发构建的复核材料)。

#### Windows `5bfd6b9` 和 Android `c9d44c0` 的验证记录

- Windows x64 从 71,879,680 字节压到 28,582,400 字节。压缩后通过[导航时保护草稿](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52803160710)、[关闭与退出](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802019244)、[键盘和焦点](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802035242)、[窗口、附件和公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802049715)、[NTFS 空间不足](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802068541)、[配额与重试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802083466)、[刷新与重新访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802101218)和[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802119855)。
- Android 的[宿主与帧传递](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52801746284)和[ARM64 独立程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52801754437/job/163441271328)通过检查。Android 14 模拟器通过[导航时保护草稿](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52803162575)、[关闭与退出](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802079424)、[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802096894)、[页内历史](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802114474)、[刷新与重新访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802177467)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802160994)、[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52803881808)、[存储空间不足](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802131046)、[配额与重试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802147718)、[休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802192601)、[页面进程恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802208749)和[覆盖安装](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802535377)。真机交互仍待验证。
- [开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802522032)核对了三个平台的包、编译清单及许可文本。与 `341cbe6` 相比，APK 的清单和原生库摘要不变。新增的导航检查位于 DEX，详见[复核记录](DEPENDENCIES.md#三端开发构建的复核材料)。

#### 开发包 `341cbe6` 的验证记录

- Windows x64 的 GUI 由 71,878,656 字节压至 28,582,400 字节。压缩后通过[关闭和退出保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52792838335)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791053411)、[配额与重试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791012650)、[NTFS 空间不足](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52795658358)、[多标签争用](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791032739)、[窗口交互与公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791121580)。
- Android 的[宿主与帧传递](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52790482039)和[ARM64 独立程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52790516844/job/163403038073)通过检查。Android 14 模拟器通过[关闭和退出保护](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791039343)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52790968293)、[配额与重试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52790930991)、[存储空间不足](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52798093298)、[多标签争用](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52790949977)、[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791101224)、[手动休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791139968)、[页面进程恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791163254)、[覆盖安装](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791710292)。进程恢复测试首次运行在安装前遇到模拟器内存不足，同一 APK 在新模拟器通过。真机仍待验证。
- [开发包复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791692607)检查了该批次的 ZIP、可执行文件和 APK 摘要。Android 的原生库与 `7533281` 相同，DEX 新增了关闭和退出选项。详见 [DEPENDENCIES.md](DEPENDENCIES.md#三端开发构建的复核材料)。

#### Android 开发包 `7533281` 的验证记录

[Android 宿主与帧传递](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785259729)和[重链后的 ARM64 独立程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785276148/job/163384889929)通过检查。Android 14 模拟器通过[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785788551)、[页内历史](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785910050)、[刷新与重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785826399)、[顶层导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52786216128)、[嵌入页与 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785895515)、[持久偏好与按范围清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785747356)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785765715)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785807479)、[WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785924160)。[WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52785943659) 使用带临时证书的副本。[覆盖安装](#android-覆盖安装与数据保留)使用临时重签的两个版本，真机仍待验证。

#### 开发包 `c980909` 的验证记录

- Windows 的 GUI 从 71,875,072 字节压至 28,579,840 字节。通过[刷新与重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780647021)、[顶层导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780665304)、[嵌入页与 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780694368)、[持久偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780702446)、[窗口与公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780680931)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780724175)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780769560)、[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780748144)。
- Linux 的静态程序从 90,341,672 字节压至 34,068,600 字节。通过[脚本刷新与重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780836723)、[顶层导航与 HTTPS 子域](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780844250)、[嵌入页与 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780860231)、[持久偏好与旧文件迁移](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780895858)、[公网、模块、附件和 Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780877708)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780852130)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780876332)、[配额与空间不足](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780897299)、[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780832193)。
- Android 的[静态 NDK 程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779576443/job/163366882029)在 ARM64 运行器验证。Android 14 模拟器通过[刷新与重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780405105)、[顶层导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780426465)、[嵌入页与 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780444905)、[持久偏好与按范围清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52781880006)、[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780524434)、[页内历史](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780575009)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780551130)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780601989)、[WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780630674)。[WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780651814) 使用带临时证书的测试副本。真机仍待验证。

#### 开发包 `930f876` 和 `d730c91` 的验证记录

- Windows 的 GUI 从 71,875,072 字节压至 28,579,840 字节。通过[顶层导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52775500750)、[嵌入页与 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52773872301)、[持久偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52773856432)、[窗口与公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774339297)、[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774356252)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774379809)和[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774396441)。
- Linux 的静态程序从 90,333,480 字节压至 34,065,332 字节。通过[顶层导航与 HTTPS 子域](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52775498377)、[嵌入页与 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774828738)、[持久偏好与旧文件迁移](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774803234)、[公网、模块、附件和 Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774848796)、[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774860798)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774899609)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774922731)和[配额与空间不足](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774951259)。
- Android 的[静态 NDK 程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52772325095/job/163342811466)在 ARM64 运行器验证。Android 14 模拟器通过[顶层导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52775503695)、[嵌入页与 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52773334386)、[持久偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52773315626)、[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774429464)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774494941)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774517240)和[WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774454953)。[WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52774468317) 使用带临时证书的测试副本。真机仍待验证。

#### 开发包 `240c1e2` 的验证记录

- Windows 重编 19 个适配对象，UPX 将 GUI 从 71,872,000 字节压至 28,578,304 字节。通过[跨站 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763576361)、[持久偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763600063)、[窗口与公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763619879)、[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763637471)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763694172)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763654565)、[跨窗口更新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763673014)。
- Linux 重编 58 个文件，UPX 将静态程序从 90,333,480 字节压至 34,063,736 字节。通过[跨站 Cookie 和 HTTPS 子域](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763579391)、[持久偏好和 DNS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763594838)、[公网、模块、附件和 Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763618566)、[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763636936)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763670418)、[嵌入分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763651840)。
- Android 重编 68 个文件。[ARM64 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52762328390/job/163308098821)检查静态 NDK 程序。Android 14 模拟器已验证[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763152807)、[持久偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763125578)、[网页存储分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763208454)、[跨站 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763112618)、[WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763172042)、[嵌入页跨标签更新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763227817)、[网页模块](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763248151)、[附件保存](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763265159)。带临时证书的副本另测了 [WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763193789)。真机仍待验证。

#### 开发包 `c78b33f` 的验证记录

- Windows 使用 [19 个源码分片](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52573923329)和[重编的第 15 号分片](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52578536184)重新链接。UPX 将程序从 71,868,928 字节压缩至 28,575,232 字节。已验证[嵌入页跨标签和窗口更新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747767796)、[跨站嵌入页分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747784991)、[网站数据重试保存](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747815646)、[同源标签争用配额](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747834675)、[窗口交互、进程恢复和公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747865960)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747799474)、[持久 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747851327)、[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747934718)、[前台键盘](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747885790)及[页面可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747911310)。
- Linux 基于 `072b619` 重编网页通信、Blob 读取、视图和网站数据等文件。UPX 将静态程序从 90,329,384 字节压缩至 34,061,224 字节。已验证[跨站嵌入页分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747429609)、[并发配额和空间不足](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747460727)、[公开网页、动态应用、附件和 Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747474997)、[网页存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747442648)、[持久 Cookie 和 DNS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747494168)及 [WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747518963)。
- Android 基于 `5a2a6ff` 的全量构建重链，未启用互斥锁跟踪。[ARM64 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52746531765/job/163253395733)检查静态 NDK 程序。Android 14 模拟器通过[嵌入页跨标签更新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747282333)、[跨站嵌入页分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747300366)、[网站数据重试保存](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747336252)、[同源标签争用配额](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747351550)、[后台画面恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747439667)、[浏览、配置、旋转和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747370819)、[逐站存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747314500)、[持久 Cookie](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747451948)、[手动休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747395607)、[后台脚本回收](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747424291)、[Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747481957)、[附件保存](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747468692)、[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747534497)、[WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747500267)。带临时回环证书的副本另测了 [WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747515906)。早前版本的[多页内存与恢复](#android-后台脚本内存)和[冷启动记录](#android-冷启动与显示)可供对照。真机稳定性仍待确认。

### 早期开发包，仅用于追溯

| 平台 | 获取及启动 | 已验证范围 |
| --- | --- | --- |
| Windows x64 | [开发 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52508253270/artifacts/18139805755)，解压运行 `MyMiniBrowser.exe` | Win32 窗口、脚本、HTTP(S)、证书拒绝、配置、WebDAV、UPX |
| Linux x64 | [开发 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52510738891/artifacts/18140059102)，解压后 `chmod +x mmb` 和 `./mmb --version` | 纯静态 ELF、脚本标题与正文、HTTP(S)、证书拒绝、配置、WebDAV、UPX |
| Android arm64 | [开发 ZIP](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52512730515/artifacts/18141711487)，解压得到 `MiniBrowser-dev.apk`，最低 Android 8.0 | Java 与 JNI 构建、系统库依赖、APK 签名和对齐、独立 NDK 页面与网络测试 |

下载 Actions 产物需登录 GitHub，有效期为七天。开发签名每次构建都会变化，无法覆盖另一签名的开发包。需要保留设置时请先导出配置。macOS 暂留宿主目录。

## Windows 原型

从 `cb521b6` 起需要 Windows 10 或更新版本。主窗口管理配置、同步和文件选择器，每个标签启动同一可执行文件的一个子进程。页面只继承本页的匿名映射，启动环境不传入 WebDAV 账号、密码或地址。`windows/channel.hpp` 定义命令、状态和附件缓冲，`windows/renderer.inc` 在子进程创建原生网页控件，处理页面输入、网络和脚本。

[页面启动器](windows/process.inc)用 [CreateRestrictedToken](https://learn.microsoft.com/windows/win32/api/securitybaseapi/nf-securitybaseapi-createrestrictedtoken) 复制宿主令牌，将管理员组设为仅用于拒绝访问，禁用除目录遍历检查豁免之外的特权。[CreateProcessAsUserW](https://learn.microsoft.com/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessasuserw) 启动时把每页放进独立的[作业对象](https://learn.microsoft.com/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information)。每个作业只允许一个活动进程，宿主关闭作业时系统会回收该页。设置失败时拒绝启动该页。

### Windows 页面权限

Windows 对页面使用[低完整性级别](https://learn.microsoft.com/windows/win32/secauthz/mandatory-integrity-control)，默认禁止它改写普通用户文件。文件读取也要通过[受限令牌的两次访问检查](https://learn.microsoft.com/windows/win32/secauthz/restricted-tokens)。[第二次检查](windows/page_access.hpp)只使用 Everyone、内置 Users、受限代码组、当前登录会话及本账户的网站存储标识。只授权给当前用户的私人文件无法凭用户身份通过第二次检查。

书签、WebDAV 元数据和保存附件由主窗口处理。**这仍是部分隔离。** 授权给共享组或当前登录会话的文件仍可能被读取。页面能联网，同一用户的标签共享网站存储，其他低完整性位置也可能允许写入。

首次创建 `%LOCALAPPDATA%\MyMiniBrowser` 或其下的 `LocalStorage` 时，[宿主](windows/page_access.hpp)仅给当前账户、SYSTEM 和本机管理员组完全控制权，阻止父目录的共享读取权限传入。随后只在网站目录内补充页面读写所需的授权。

#### Windows 提示配置或网站数据存在共享授权

启动时，宿主先检查 `%LOCALAPPDATA%\MyMiniBrowser`、`settings.mmb`、`settings.mmb.dav`、`LocalStorage`、两个锁文件、持久 Cookie 和符合命名规则的网页存储文件。无法确认这些位置为本账户私有时，程序会在启动网页前停止。对话框指出要检查的位置。此时浏览器不会替你删除文件或撤销共享授权。

1. 关闭所有浏览器窗口。把整个 `%LOCALAPPDATA%\MyMiniBrowser` 备份到只有自己能访问的位置。配置导出只保留主页、缩放和书签，不能代替网页草稿的备份。
2. 在资源管理器打开提示位置的“属性 → 安全 → 高级”。检查所有者、单独授权的账户、共享组和继承来源。只对新文件生效的读取授权也会影响下次保存。如由单位管理，请让管理员确认授权后再处理。
3. 保留当前账户、SYSTEM、本机管理员和网站数据所需的专用授权。确认其他账户不能读取或修改浏览器数据后重新打开。不要对整棵目录树批量重置权限，也不要让不同账户共用配置。

[检查规则](windows/page_access.hpp)按访问列表中的授权项判断。其他主体仅有目录遍历或读取属性权限时可以继续。存在数据读取、写入、删除或更改权限的授权时，即使另有拒绝项，程序也会保守地停止。允许所有人完全访问的空指针 DACL、无法识别的授权类型和不受信任的所有者同样会被拒绝。检查针对启动时看到的对象，不持续监视之后发生的权限变化。配置和网站数据的所有者须为当前账户、SYSTEM 或本机管理员组。`OWNER RIGHTS` 随实际所有者判断。

#### Windows 网站目录与页面访问

[宿主](core/site_files.cpp)检查 `%LOCALAPPDATA%\MyMiniBrowser\LocalStorage` 的目录、空锁文件和可识别的旧记录，给它们设置[完整性标签](windows/page_integrity.hpp)和网站存储访问权限。目录授权允许列出文件和创建普通文件。新文件继承读写和替换权限，旧记录按类型、链接数和格式标记逐个处理。宿主通过已检查的句柄操作，使用 [SetSecurityInfo](https://learn.microsoft.com/windows/win32/api/aclapi/nf-aclapi-setsecurityinfo) 时用 `MAXIMUM_ALLOWED` 打开目录，避免向已有子项传播。请勿把私人文件放进此目录。

多个窗口共用一个配置目录。宿主检查目录中的文件时，禁止其他进程重命名或删除该目录。另一个窗口同时打开目录可能遇到 [Windows 共享冲突](https://learn.microsoft.com/windows/win32/api/fileapi/nf-fileapi-createfilew)。程序只对该错误重试，准备网站目录时最多等待约 2 秒，常规访问约 200 毫秒。目录持续被占用时，启动会在创建页面前停止。

如果启动时提示无法准备存储，请稍后重试。若仍然失败，请检查目录是否允许更改访问列表和完整性标签，以及目录或锁是否为链接。无法创建受限页面时，程序不会用普通权限重试。

默认使用 Windows 系统根证书。指定 `MMB_CA_FILE` 时，请提供只含公开 X.509 证书的 PEM 文件，原文件和重新编码后的内容均限 16 MiB。[宿主](windows/page_trust.hpp)在启动时读取一次，解析并重新编码证书，去掉注释，通过每页的匿名映射传递。页面不接收文件路径或文件句柄。HTTPS 和 WSS 使用 curl 的 [CURLOPT_CAINFO_BLOB](https://curl.se/libcurl/c/CURLOPT_CAINFO_BLOB.html)，仍检查证书链和主机名。更换证书后请重启浏览器。若文件不可读、为空、格式错误或混入其他类型的 PEM 块，启动会停止。修正文件或取消设置该变量即可恢复。WebDAV 仍由宿主按文件路径读取证书。

低完整性页面无法直接在宿主窗口下创建子控件。[页面进程](windows/renderer.inc)先在自己的隐藏窗口中创建网页控件。[宿主](windows/channel.hpp)核对进程、父窗口、控件类型和样式后，用 [SetParent](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-setparent) 将控件挂到对应的标签下。键盘焦点在页面时，宿主只接受当前前台标签发来的地址栏、新建、关闭和切换四种快捷键请求。焦点在地址栏、标签栏和增删按钮时，快捷键由宿主直接处理。

### Windows 验证记录

首次内置页有单独的恢复规则。[页面进程管理](windows/process.inc)只保留该进程第一次加载的内置 HTML。网页控件挂载后，若等待 6 秒仍未收到非空标题，[主窗口](windows/tabs.inc)回收原进程，等它退出后重开一次，保留缩放和前后台状态。若再次超时，标签显示“页面已退出”。收到标题、访问网址、刷新、前进后退或关闭标签都会取消这次自动恢复。自定义网络主页、表单和已打开的网页不会自动重放。

[中间版本的并行自检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52684213343)曾在控件已挂载后等不到首个脚本标题。[另一次自检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52683745173)超过了 40 秒的外部时限，未能记录停留阶段。内核偶尔未返回标题的原因尚未确定。

[构建 52685002637](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52685002637/job/163047906191)用[独立启动器](tests/windows_process.cpp)创建能挂载控件但不回标题的受限进程。在测试中提前触发时限，验证原进程退出、替换进程加入独立作业、继承 125% 缩放和隐藏状态，以及第二次超时不再重启。压缩后的完整程序通过[双窗口测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52685843511)、[第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52685939445)和[第三轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52685951173)，覆盖临时占用、持续占用、旧权限迁移、并发写入和重启读回。

[旧包并行启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52682559605)时，一个窗口在准备网站目录时遇到 Windows 共享冲突（错误 32），以 16 退出。修复后的[开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52682933042)通过[双窗口回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52683881814)和[复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52684227321)。[独立自检](tests/windows_startup.py)分别验证了同一账户下的首次启动和再次启动。测试另用目录句柄持续占用到超时，确认未启动页面。短暂占用后释放则能正常打开并退出。

[两个独立窗口](tests/windows_ui.py)同时打开一份还原了旧权限的草稿。[测试网站](tests/site_data.py)等双方都读到原稿，再让两个页面分别写入不同的键。退出后重新启动，原稿和两项修改都能读回。测试还核对空键、内嵌空字符、旧分隔符和 UTF-16 码元。[跨窗口测试](#windows-跨窗口更新)还检查了同键更新与冲突。跨账户验证见下文，长期并发编辑仍待验证。

#### Windows 双账户验证

在 [Windows 兼容性工作流](.github/workflows/compatibility.yml) 选择 `platform=windows`、`suite=accounts` 和 `build=52861743807`。[测试脚本](tests/windows_accounts.ps1)在一次性 Windows Server 2022 运行器上创建两个普通本地账户，分别使用独立的数据目录，测试后删除账户和目录。一个父目录允许 Users 读取，另一个允许 Everyone 读取且已有配置目录。

[早期版本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52849571571)的三个新目录均继承了共享读取权限。[`eddf407`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52850415644)保护了新建目录，但[旧目录对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52859769806)中仍在共享配置下打开了页面。[`c4f2c4b` 双账户测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52860567131)分别检查配置目录继承 Everyone、书签对 Users 开放、另一账户读取同步记录、网站目录允许新增文件、已认证用户读取 Cookie、另一账户读取草稿和两个锁文件的共享读取授权。八次均在启动页面前退出。逐次核对目录树、访问列表和文件摘要未变。只有测试程序在临时目录撤销额外授权后才继续启动。

[初版检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52860581220)在移除共享读取授权后仍拒绝打开测试目录。[诊断](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52860929199)显示还有继承的完全控制权限。[隔离父目录的授权](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52861261439)后现象依旧。核对 [Python 的目录创建代码](DEPENDENCIES.md#windows-目录权限和账户验证)后确认，私有临时目录可以显式授权 `OWNER RIGHTS`。新版先核对实际所有者，再接受这类访问项。

[`48dde37` 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52862410462)在上述八种情况之外，保持同步记录的访问列表不变，仅将所有者换为另一账户。九次均拒绝打开网页，且文件、目录和权限均未改变。测试恢复所有者后核对了完整的安全描述符。两个宿主中只有所属账户能读书签和同步记录，两个受限页面都无法读取。两个账户各完成 256 轮有序存储通知和回执，未混入对方的消息。

[回环网站](tests/windows_accounts.py)在第一轮核对了压缩版浏览器的 9 次启动。两个账户分别保存、重开和清空中文草稿及 Cookie 偏好，清空一方后另一方仍能读回自己的数据。每次都验证了请求、回执、标题回调和退出。这一轮指定独立的应用数据目录，以便控制继承权限。独立的[页面启动器测试](tests/windows_accounts.cpp)确认两个普通账户及其受限页面都无法读取对方的 Cookie 文件。受限页面仍能读取明确授权给 Users 或 Everyone 的普通样本文件，写入被拒。

[增加系统用户配置后的复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52863891126)在同一回环地址完成两轮共 18 次正常启动。第二轮由 Windows 加载两个临时账户的用户配置，测试不再指定 `LOCALAPPDATA`。两个账户的注册表配置单元均已加载。程序将草稿和 Cookie 写入各自的 `AppData\Local\MyMiniBrowser\LocalStorage`，文件所有者符合预期，两个账户均无法读取对方的 Cookie。测试结束后已核对临时用户配置、目录和账户均已删除。此测试没有交互式桌面登录，也未覆盖企业组策略。

[旧权限迁移](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52850443094)曾在检查无关文件时失败。[对照检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52851324207)确认同一硬链接文件的访问列表逐字节不变，按第二个路径查询时仅 `INHERITED_ACE` 标志变化。[复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52851617698)核对了文件身份、访问列表、完整性标签和原路径的授权顺序，只有第二个路径的名称查询允许该标志变化。25 次偏好导航均符合预期。

[构建 52679968374](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52679968374/job/163031423960)用[独立启动器](tests/windows_process.cpp)启动两个受限页面，检查它们不能读取临时配置、附件、证书原件、已有无关文件和硬链接。页面能读到宿主传入的两段公开证书，能在网站目录新建、重读、改名和删除文件，不能新建子目录。完整程序在压缩前后均通过 TLS 1.2、TLS 1.3、主机名错误和不受信任证书检查。

[此前的 7ce6871 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52681008739)从用户私人目录启动后，程序文件的原有权限保持不变。检查覆盖不存在、空、超大和畸形的证书文件。首次打开、第二页、故障重开和重启后都核对页面令牌。[阅读偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52680726564)与[本地存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52680737464)回归先移除站点专用授权并还原普通完整性级别。重启后能继续读取数据，无关文件和硬链接的访问列表与标签未变。[WS 和 WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52680749797)也已验证。

[早期构建 52668334343](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52668334343/job/162993211638)的低完整性页面可以直接读取测试证书，不能改写临时配置和附件。窗口自检由[检查程序](ci/win32-shortcut.inc)向宿主控件发送 `Ctrl+T` 和 `Ctrl+W`，保留页的脚本计数从 42 增到 43。前台网页的后续验证见[键盘与焦点](#windows-键盘与焦点)。

[旧包回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52668988360)检查首次启动、第二页、故障重开和重启宿主后的低完整性级别。[阅读偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52669003612)和[本地存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52669014087)测试把浏览器生成的样本调回普通完整性级别，重启后原偏好和网页内容可读，未识别文件和硬链接的标签保持原样。另用两个独立的临时目录验证了非空 Cookie 锁和带硬链接的存储锁。两次都在创建页面前退出，保留了原文件及完整性标签。

[启动器对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52628871572/job/162861848380)中，宿主两次启动对照程序成功，两个受限页面尝试启动同一程序时均返回 1816。关闭第一个作业后，第二个页面继续运行。压缩前后均通过 TLS 1.2、TLS 1.3、错误主机名和不受信任证书检查。[压缩包回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52629744036)还直接核对了首次启动、第二页、故障重开和重启宿主后的四个页面进程的令牌。

页面进程退出后，该标签显示“页面已退出”。点“重新访问”会启动新的进程，重新请求原地址，内置页则重新打开主页。无法恢复该页脚本、表单和导航栈。其他标签保持打开。[普通界面测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613447977)在压缩包中结束第二页进程，验证第一页继续前进、后退，第二页重新请求成功，并核对关闭页面和宿主退出后的清理。[网页通信](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613464801)通过 WS 和 WSS 回归。

`windows/main.cpp` 使用 Win32 控件和 MiniBlink 子窗口。标题显示版本，工具栏依次提供后退、前进、刷新或[停止加载](#windows-停止加载)、主页和前往。按 `Ctrl+L` 聚焦地址栏，输入完整 HTTP 或 HTTPS 网址并回车。省略协议时默认使用 HTTPS。`core/browser.hpp` 负责版本和输入处理。地址栏的协议限制仅对用户输入生效，不能替代网页隔离。

仅在 GitHub Actions 内使用 `MyMiniBrowser.exe --check` 进行窗口自检。自检不访问网络，检查原生子窗口、地址栏、JavaScript 和标题回调。正式发布前还需扩大网站兼容性测试、验证页面权限边界、更新依赖和完成许可复核。点击地址栏右侧的更多菜单，可添加或清空书签、修改主页和缩放、导入导出配置及同步。配置位于 `%LOCALAPPDATA%\MyMiniBrowser\settings.mmb`。启动前通过环境变量 `MMB_DAV_URL` 设置 HTTPS 文件地址，可选 `MMB_DAV_USER` 和 `MMB_DAV_PASSWORD`。同步在后台执行，下载前会提示确认。

### Windows 停止加载

访问 HTTP(S) 页面时，等待主文档响应期间可以点击工具栏中的“停止加载”，在主窗口或网页里也可以按 `Esc`。停止后可继续使用原来的网页，其他标签的连接不受影响。编辑地址时可用工具栏停止。服务器已经收到的内容无法撤回，主文档已响应后继续下载的子资源不在此操作范围内。

[页面进程](windows/renderer.inc)把当前请求编号通过[每个标签的独立通道](windows/channel.hpp)交给主窗口。[主窗口](windows/main.cpp)发出停止指令后，等 [Blink 核对并中止该请求](ci/document_stop.py)再恢复界面。切换标签、更换请求或收到响应时，原按钮取消按压，松手不会触发同一位置的刷新。

[旧包对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52978816151)在回环服务挂起请求后只显示刷新。[首个候选包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52980265252)能关闭第一个连接并保留草稿，后续网页监听的 F2 键名为空，未发出第二个请求。

在 [兼容性工作流](.github/workflows/compatibility.yml) 中用 `platform=windows`、`suite=stop` 运行[桌面测试](tests/windows_stop.py)。它和 Android 的测试共用[延迟响应的 HTTP 服务](tests/pending_document.py)。[新包复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983807225)确认四次中止都断开了目标连接，保留原页草稿和另一标签的请求。按住停止直到服务器返回，再松手，未出现额外请求。随后手动刷新只请求一次。

### Windows 键盘与焦点

在网页中按 `Ctrl+L` 可选中当前网址，输入新地址后按回车访问。等待网页加载时，可以再按 `Ctrl+L` 起草下一个地址。上一页的响应到达时，地址栏保留草稿和焦点。按 `Ctrl+T` 新建标签会聚焦地址栏。按 `Ctrl+Tab` 切换或按 `Ctrl+W` 关闭标签后，可继续编辑切回的网页。

在网页文本框中，用 `Shift+←` 选择前一个字符，或用 `Ctrl+A` 全选后替换。[旧包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52927777344)全选后输入 `z` 得到 `a中cz`。[新版](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930075531)用 Shift 选中最后一个字符后得到 `a中x`，全选替换后只剩 `z`。另一个页面主动取消全选时，输入仍会追加到原文。

[早期键盘测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979894496)发现 15 个非打印键在网页的 `keydown` 和 `keyup` 事件中缺少 `key` 或 `code`。[扫描码对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52982599405)进一步发现，独立方向键被标为数字键盘，数字键盘回车被标为普通回车。现在优先使用窗口收到的扫描码，只有缺失时才按当前键盘布局补齐。网页可以区分 `Enter` 和 `NumpadEnter`。[新包复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52983791966)分别通过 15 个虚拟键和 4 个扫描码的按下及抬起检查，并确认网页取消按键后草稿不变。

[主窗口](windows/main.cpp)在网页加载期间接收快捷键，并把网页控件的焦点变化传给 Blink。[页面进程](windows/renderer.inc)在执行异步请求时检查主窗口是否仍在前台、网页是否可见、焦点是否还在主窗口。[菜单补丁](ci/windows_menu.py)仅移除创建隐藏菜单窗口时的前台请求，仍保留用户右击时的弹出菜单。

在 [compatibility.yml](.github/workflows/compatibility.yml) 中指定 `platform=windows`、`suite=keyboard` 和内核构建号。测试在 GitHub 托管的临时 Windows 运行器上启动压缩后的程序，访问[本地编辑页](tests/windows_keyboard.py)。[界面测试](tests/windows_ui.py)核对网页控件已画出的背景色，每次发送按键前用 [GetGUIThreadInfo](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-getguithreadinfo) 检查前台和焦点。按键由 [SendInput](https://learn.microsoft.com/windows/win32/api/winuser/nf-winuser-sendinput) 合成，右击通过窗口消息触发。中文使用 Unicode 事件，尚未测试实体键盘、拼音组词或候选窗口。

最小化再还原时，网页输入框和地址栏都可接着输入。[旧包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52674433159)在预加载菜单时丢失焦点，[中间版本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52675402971)在还原窗口时将地址栏输入交给了网页。[新版验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52675995058)与[重复验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52676184157)覆盖两页编辑、中文退格、四个快捷键、右键菜单和慢响应期间的地址草稿。关闭浏览器会丢弃未提交的草稿。

## 多标签和附件

Windows 的 `Ctrl+T` 新建标签，`Ctrl+Tab` 切换，`Ctrl+W` 关闭当前标签，最多打开 8 个。Android 点击底栏的标签数量可新建、选择或关闭标签，最多打开 4 个。两端都会保留最后一个标签。运行中的标签各自保留页面、脚本状态和导航记录，所有标签共用主页、书签、缩放和本次进程内的最近访问列表。关闭应用后不恢复标签。

`core/attachment.hpp` 接收浏览内核识别为附件的 HTTP(S) 主文档响应，只接受状态码 200。每个页面进程一次接收一个附件，最多在内存中收取 16 MiB 的文件数据。服务器未提供长度时，超过上限会丢弃数据，网络请求可能继续到响应结束。客户端忽略服务器给出的文件名，不自动打开文件。Windows 询问是否保存，Android 通过系统文件选择器指定位置，Linux 需要显式传入 `--download`。Windows 和 Linux 均不覆盖已存在的文件。

[Android 14 模拟器回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52545201740)通过系统选择器保存附件，逐字节验证了 131,072 字节。切回第一页后，点击计数从 49 继续到 50，关闭第一页后第二页的表单仍能获得焦点。Windows 在压缩前后检查双标签切换、关闭及保留页脚本。[Windows 界面回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52549128249)在临时配置目录启动压缩后的程序，从地址栏请求两次附件，第一次取消保存，第二次在原生窗口输入中文文件名，核对实际保存的 131,072 字节和正常退出。

### Android 取消保存

从安装版本 25 起，选择导出配置或保存附件的位置后，如果约 0.3 秒仍未完成，点网页底部的“取消保存”即可中止。旋转屏幕后仍能取消。顶部的“取消读取”只控制网页上传。保存失败、取消或超时后，可点底部提示关闭它。请到所选位置检查空文件或未写完的文件。

[主进程](android/Browser.java)单独处理外部写入。导出配置时，取得配置快照和写入合计限时 30 秒。附件先用最多 45 秒接收并核对页面数据，再用最多 30 秒打开和写入目标。这些时间均不含在系统选择器里查找目录的时间。一次只能保存一个文件。如果文档服务忽略取消，或系统仍在执行底层写入，可继续浏览，但要等上一次操作返回才能再次保存。保存完成只表示本机写入流程结束，无法确认云端是否已经同步。

[版本 24 对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53002462930)中，文档服务停在打开导出目标的步骤，点“网站数据”后等了 8 秒仍未显示列表。可在 [Android 工作流](.github/workflows/android-ui.yml)选择 `suite=document-write`、`build=53003809479`，用[独立文档服务](ci/documents/TestSinks.java)和[操作脚本](tests/android_document_write.py)验证新版。

[版本 25 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004468213)在导出被阻塞时能打开网站数据，并在取消后更改缩放。另一轮在附件写入停顿时旋转屏幕再取消，写端在停顿后 9,093 毫秒关闭，包含操作时间。未手动取消的一轮在 30,071 毫秒后中断。服务只读开头就报错时，浏览器提示保存失败。随后导出的 21 字节配置含 125% 缩放，16 MiB 附件逐字节一致，六次写授权均已释放。

[扩大到八次写入后](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53006325477)，第七次导出取消后，文档服务仍然等待。此时重复导出未打开第二个选择器，导入配置仍可用。服务等到开始导入才交回原来的写端，实测收到 0 字节。导入文件报错后，第八次导出仍与原先的 21 字节配置一致。全部读写授权均已释放。

[附件传输测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004515185)使用临时故障副本，八种情况均通过。页面保持管道打开和缺少回执时，分别在交付管道后 44,858 和 44,949 毫秒提示失败。期间可上传文件或读取证书，各自的读权限都及时释放。

### Android 保存附件

看到“保存附件”后，核对来源和字节数。点“放弃”可取消，点“选择保存位置”后由系统选择器指定文件。浏览器默认建议文件名 `download.bin`。在文件选择器里旋转屏幕后，原标签会保留刚才的选择。若系统已回收浏览器进程，请重新下载。保存成功后请从所选位置打开文件。

网页进程只向[匿名管道](android/Pages.java)写入附件内容。系统选择器返回的地址和目标文件句柄留在主进程。[保存代码](android/AttachmentTransfer.java)在后台分段接收数据，核对来源标签、用户确认的字节数、管道结束及页面回执。管道传输和等待回执合计限时 45 秒，最多需要 16 MiB 可用缓存空间。检查通过后才向选定位置写入。

取消或中断时，系统文件选择器可能已创建空文件。开始写入后，存储空间不足或文档服务中断仍可能留下部分内容。主进程与页面服务仍共用应用 UID。这项改动限制了附件保存时传递的句柄，未提供完整的进程隔离。

在 [Android 模拟器工作流](.github/workflows/android-ui.yml) 选择 `suite=attachments` 可测试普通 APK。[`46689c8`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52705584307)和[`b8390cb`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52705568626)均验证了放弃附件、取消系统选择器、拒绝超限 1 字节的响应，以及保存后逐字节读回 16,777,216 字节。[日常浏览测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714098826/job/163143280621)另核对了 131,072 字节的附件和保存后的标签切换。

选择器中途旋转时，[`b8390cb`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52707252702) 会在返回浏览器后再次询问是否保存。[`45ed34c`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52708714555) 将确认状态保留在原标签中。同一测试在系统选择器里横屏、点击保存，随后核对完整的 16 MiB 文件，恢复竖屏并加载下一页。主进程和页面进程都没有重启。[`2d3fcb9` 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714147286)也通过了超限拒绝、旋转、16 MiB 读回和继续访问。

`suite=transfer` 使用临时签名的 [Java 测试副本](ci/android-test-copy.sh)，保留对应 APK 的原生库。[旧版对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52704570231)在保存成功时检测到页面收到的句柄并非管道。[`b8390cb` 六项验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52705408852)中每次均为管道。少传、多传、回执失败和页面退出时，系统创建的文件均为空。正常保存和故障后再次保存均逐字节一致。

[`b8390cb` 八项测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52706323584)还检查了传完数据后保持管道打开、关闭管道后不回执两种情况。从页面收到管道到主界面报告失败，分别用了 44,533 和 44,374 毫秒。主进程在交出写端前已开始计时。[`45ed34c` 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52708727891)分别为 45,002 和 44,626 毫秒。[`2d3fcb9` 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52715013561)分别为 44,635 和 44,862 毫秒。三轮中超时文件都为空，下一次正常保存的内容完整。

### 后台标签与动画

从 `f905bd3` 开始，切换标签、最小化 Windows 主窗口或将 Android 应用移到后台时，页面能收到 `visibilitychange` 事件。隐藏页的 `document.hidden` 为真，合成器暂停出帧。返回前台会继续执行画面更新。页面和脚本仍留在原进程，网络请求、存储事件及其他后台工作可能继续。关闭标签会释放页面进程。

Android 从 `12586a6` 起还可以保留标签位置，手动释放后台网页的内存。点底栏标签数量，选择“释放内存”，确认后点“休眠”。这会丢失后台页未保存的表单、脚本状态和前进后退记录。当前页不受影响。休眠标签仍占用一个标签名额，选回时只显示保留的标题和地址。点“重新访问”才会发起新请求。

只有已加载成功、没有待处理附件或文件写入的后台 HTTP(S) 页面可以休眠。检测到[网站数据尚未保存](#网站数据未保存)的标签也会跳过。没有符合条件的标签时不显示“释放内存”。从安装版本 15 起，确认时逐页核对标签和导航记录。弹窗打开后，如果后台页已刷新或跳转，即使网址相同也会跳过该页。其他符合条件的标签仍会休眠。仅切换标签或将应用放到后台不会自动休眠。

[版本 14](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52914132630)在用户确认前重新加载了同一网址，服务器收到新文档的加载回执后，原确认仍使该页休眠。[版本 15](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52914845190)在同一测试中保留了新文档及其进程，切回后能点击并读回输入框内容。此保护依据主进程已收到的导航记录。同一文档内仅修改表单时，仍需在确认前自行保存。

在[两个后台页一起确认](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52915967503)时，其中一页在弹窗期间刷新到相同地址，另一页保持原状。确认后只有未变化的页面显示“已休眠”，对应进程退出。刷新过的页面仍能点击，输入框值未变，服务器没有收到额外的文档请求。

[页面可见性实现](ci/page-visibility.inc)在 Blink 线程更新合成器和文档调度器。Windows 通过 [标签管理](windows/tabs.inc)和主窗口尺寸消息通知页面。Android 的 [Pages](android/Pages.java) 区分 Activity 是否可见、选中的标签和画面是否已连接，避免仅因调整尺寸或失去焦点就隐藏网页。

[回环测试页](tests/visibility.py)用 `requestAnimationFrame` 连续计数，向服务器报告隐藏和恢复事件。[旧版 Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52611738079) 和 [旧版 Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52611750831) 切换标签后等了 12 秒仍未报告隐藏。选择 `suite=visibility` 复测新版，[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613418350) 切换标签和最小化期间的帧计数分别保持在 14 和 26，[Android 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52612759761) 切换标签和返回桌面期间分别保持在 382 和 589。各次隐藏至少两秒，恢复后均能继续运行，原文档只加载一次。两端另通过 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613433577) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52612777019) 的后台网页存储事件回归。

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
| [Windows x64 static network from source](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/windows-network.yml) | 从固定源码构建 curl、OpenSSL、zlib 和 Brotli，使用静态 MSVC 运行库 | 核对原生程序输出的版本、解码器和协议，保留 `net-windows-x64` 里的来源、许可和文件摘要 |
| [MiniBlink 132 static kernel](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/kernel.yml) | 直接静态链接其余内核源码与离线页面验证程序 | 检查导入表、DOM 计算的页面标题及进程退出码 |
| [MiniBlink V8 for ELF](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/elf-v8.yml) | 分别编译 Linux 和 Android 的 V8，生成启动资源，合并为静态库并运行独立消费端 | `members.tsv` 对应源码和对象，`runtime.sha256` 校验库和清单，`SHA256SUMS` 校验生成资源 |
| [Linux and Android source inputs](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/ports.yml) | 编译平台入口、HTML 解析、软件绘制、字体和消息循环，静态链接独立检查程序 | `inventory.json` 记录旧路径，`manifest-*.json` 记录候选源码和平台替换，`port-builds.json` 记录各编译单元的命令、返回码和诊断 |
| [Review source inputs and third-party notices](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/notices.yml) | 校验三端开发构建的源码清单，保留许可文本和原始文件比较结果 | [复核记录](DEPENDENCIES.md)列出固定构建、缺失项及覆盖范围，材料保留 30 天 |

### 内核缓存与重链

在 `main` 上手动运行 [Windows 构建](.github/workflows/kernel.yml) 时，留空所有运行号和分片号。运行 [Linux 或 Android 重链](.github/workflows/relink.yml) 时选择 `target`。两者默认使用 `cache_mode=auto`。只改文档不需要派发构建。平台界面、主程序、配置和 WebDAV 的实现每次按当前提交构建。

| `cache_mode` | 读取链接输入的方式 |
| --- | --- |
| `auto` | 有 Docker Hub 凭据时，优先按 Git 中匹配的校验记录拉取。未命中则查找相同指纹的成功构建，依次尝试私有仓库和 Actions。仍未命中时，从固定基线重编适配代码 |
| `archive` | 只从 Actions 读取已验证的链接输入或归档，适合排除外部仓库的影响 |
| `rebuild` | 忽略之前的链接输入，用固定基线重新编译当前适配代码并生成新缓存 |
| `hub` | 只从私有 OCI 仓库读取包。优先用 Git 中匹配的记录校验，未固定的指纹仍需查询 Actions 记录。找到记录后拉取或校验失败会停止，无匹配记录则从私有基线重编适配代码 |

[构建指纹](ci/engine_cache.py)包括目标平台、工具链信息、基线清单、构建脚本、内核补丁和共享头文件。Windows 还包含按 V8 参数编译的 `windows/v8-memory.cpp`。普通窗口代码、Android 界面、Linux 入口和说明文档不参与指纹。首次构建将原链接输入移开，解包新缓存后再链接，防止漏收对象文件。命中缓存时日志包含 `Reused verified link inputs` 和原构建号。两种路径都要重链、检查程序并测试压缩后的桌面程序。

[平台范围表](ci/engine_cache.py)列出 18 个已核对调用路径的文件。改 Windows 窗口按键代码只会使 Windows 重编，改 `ci/android-editing.inc` 只会使 Android 重编。两端共用的 `ci/key_modifiers.py`、`ci/auxiliary_links.py`、`ci/document_stop.py` 和 `ci/tab-link.inc` 不影响 Linux。`ci/elf_revision.py`、`ci/elf_system.py` 和 `ci/elf-page.cpp` 只影响 Linux 和 Android。新增的 `ci/` 顶层补丁默认影响三端。已有补丁接入其他平台时，要同时更新范围表和[指纹测试](tests/kernel_fingerprint.py)。

链接输入在 Actions 保存 14 天，独立的 SHA-256 校验记录保存 90 天。记录必须来自本仓库 `main` 上成功的对应构建。可以在 [ci/inputs/](ci/inputs/) 为每个平台固定一份已复核的 `link-平台.json`。当平台、构建指纹与基线完全匹配，且对应链接包已上传时，Actions 记录过期后仍能从私有仓库恢复。OCI 标签由构建指纹和 ZIP 摘要的前 32 个十六进制字符组成，同一套输入重新编译也能保留原包。下载前检查清单中的完整摘要，按清单摘要拉取，解包前核对整个 ZIP 的 SHA-256。

基线由 [84 份原始 ZIP](ci/inputs/) 组成，Windows 36 份，Linux 和 Android 各 24 份。[归档工作流](.github/workflows/kernel-inputs.yml) 的 `source=auto` 从现有 Actions 归档或原始运行更新 30 天副本。`source=original` 强制核对原始运行，`source=hub` 可从已发布的私有仓库恢复。没有设置自动续期。若所有副本都已过期，需要按下文从源码构建并更新清单。

更换 MiniBlink 版本、V8 快照、公共 ABI、基础编译选项或依赖时，应全量重建受影响的基线并复核 [输入清单](ci/inputs/)。`rebuild` 只重编基线之上的适配代码。Windows 原有完整构建和单分片修复入口保留，填写 `snapshot_run` 时使用下面的运行号参数。

#### 构建前检查可复用的内核

在 `main` 手动运行[内核指纹与归档检查](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/kernel-readiness.yml)。各平台使用与构建相同的工具链计算指纹。打开运行摘要，可看到只使用 Actions 归档时能否复用链接包、是否需要从基线重编，以及各份文件的到期时间（UTC）。

预检摘要的 `Default auto build` 说明默认读取顺序。没有令牌时，直接看 `Actions-only build` 判断可以复用还是需要重编。若同时启用了自动发布，预检会提示新生成的缓存将无法发布。已配置令牌时，当前指纹匹配 Git 记录会先尝试私有仓库，指纹不匹配则先到 Actions 查找对应的构建记录。

预检和[导入](ci/oci/verified_kit.py)会检查选定构建中的链接包和独立校验记录。只要其中一份的 `workflow_run.id` 缺失或与所选运行号不同，就停止处理这组文件。名称或指纹相同的两个构建仍可能生成内容不同的 ZIP。[预检及真实下载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949375779)在三端各通过了 14 项预检、113 项文件变更和当时的 7 种情况，也核对了新补丁、编译器和三份独立基线的变化。[临时仓库导入](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949361577)还逐项模拟了两份文件的来源对象缺失、运行号缺失和运行号错配，均在下载所选构建的文件前拒绝。测试没有向 Docker Hub 发布。

要实际验证文件改动对缓存的影响，勾选 `verify_downloads`。该选项默认关闭，需要与当前工具链匹配的链接包、独立校验记录和基线都在 Actions 保留期内。[下载测试](tests/kernel_downloads.py)只改运行器里的临时副本，不改远端归档，不使用 Docker Hub，也不编译或发布测试改动。

[版本 25 同期的下载验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53006100139)在三端各通过 15 项预检、125 项文件改动和下表 9 种下载情形。新增的 [Android 文档服务](ci/documents/TestSinks.java)和[界面测试](tests/android_document_write.py)均不影响内核指纹。Windows、Linux 和 Android 分别命中已复核的 `52982905263`、`52979201414` 和 `52979184056`。三端都跳过了已过期的链接包和缺少有效独立记录的包。

[三端下载验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52997902759)在每个平台通过 15 项预检、123 项文件改动和下表 9 种下载情形。预检用模拟的运行状态验证，指纹相同时会跳过运行中、失败或取消的构建。真实下载时，只撤销内核改动后，Windows 从原链接包取回 292 个文件，Linux 和 Android 各取回 226 个，三端均未下载基线。损坏的包都在解压前被拒绝。

指纹按文件内容计算。只修改 `core/browser.hpp` 的时间戳，三端指纹都没变。在临时副本中把附件上限从 16 改为 15 MiB，同时保持文件大小和修改时间不变，三端都放弃了旧链接包。[下载测试](tests/kernel_downloads.py)核对了基线并保留临时改动，未编译该副本。开发包的上限仍是 16 MiB。

| 测试条件 | 预期结果 |
| --- | --- |
| 改应用和其他平台的专用补丁，选择 `auto` | 指纹不变，`hit=true`，直接还原链接包 |
| 再改本平台内核补丁，选择 `auto` | 指纹改变，`hit=false`，还原基线 |
| 同一指纹有多次成功构建，最新一次只剩校验记录，选择 `archive` | 查找仍有完整记录和链接包的较早构建，`hit=true`，使用该次构建自己的摘要 |
| 应用变更，模拟所有匹配的链接包均已过期，独立校验记录仍在 | 跳过过期文件，`hit=false`，还原基线 |
| 链接包仍在，模拟所有对应的 Actions 校验记录都已失效，选择 `archive` | 不下载未经独立校验的链接包，`hit=false`，还原基线 |
| 有可用链接包，选择 `rebuild` | 不查询链接包，`hit=false`，还原基线 |
| 仅撤销本平台内核补丁，保留应用和其他平台改动，选择 `auto` | 指纹回到原值，`hit=true`，重新使用原链接包 |
| 改共享头文件中的一个数字，文件大小和修改时间不变 | 三端指纹均改变，`hit=false`，分别还原各自基线 |
| 在下载后给临时链接包追加字节 | 独立校验记录与包的 SHA-256 不符，解包前报错，目标目录为空 |

前八项都会修改平台入口和 `core/site_files.cpp`。Windows 另改 `windows/` 中的 `page_access.hpp`、`channel.hpp` 和 `renderer.inc`，Android 另改 `host.cpp`、`cookie-channel.inc`、`channel-io.inc`、`storage-channel.inc`、`PageService.java`、`Pages.java`、`UploadSelection.java` 和应用清单。同时改一份无关平台的补丁，Windows 改 Android 证书适配，另外两端改 Windows 键盘适配。第二项和第七项还会分别改 `ci/windows_keyboard.py`、`ci/elf_revision.py` 或 `ci/android_page_trust.py`。第七项先确认指纹已变化，再把内核补丁恢复为原始内容。每次恢复后逐字节核对所有修改，重算指纹并检查实际解包内容。最后一项先通过 Actions 外层 ZIP 的传输校验，再只改内层 `kernel.zip`，以验证两次校验各自发挥作用。

[此前复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52991394883)和[更早的一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52984401460)在三端各通过了当时的 14 项预检、122 项文件改动和 8 种下载情形。

第三项在查询结果前插入一条缺少 ZIP 的模拟记录，较早的记录和链接包从 Actions 真实下载。[修复前](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52903511951)，三个平台都提前进入重编路径。`9c89df4` 让[构建](ci/engine_cache.py)和[预检](ci/oci/readiness.py)共用候选记录。查找范围为同一指纹下各自查询返回的前 100 份记录和链接包。缺失或过期才继续查找其他构建。若同一次构建有重复链接包、链接包的运行号不符或摘要错误，构建立即停止。

[修复后复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52904851363)在每个平台通过了 13 项预检、90 项文件变更检查和当时的 7 种情况。第三项分别恢复了 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52903804314) 的 291 个文件，以及 [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52903818012) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52903829355) 各 226 个文件。均未下载基线。模拟全部链接包过期时，Windows 恢复并核对 36 份基线 ZIP，Linux 和 Android 各 24 份。

[版本 11 的三端缓存验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878452037)在每个平台通过 10 项预检、79 项文件改动检查和当时的六种情况。[新增两项编辑测试后复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52896113384)时，三端各通过 81 项文件改动检查和相同的六种情况。修改共享的 `core/storage_records.hpp` 会使三个指纹改变。单独修改 Android 的两个通信实现时仍可复用链接包，恢复后这些改动逐字节保留。Windows 复用 291 个文件，Linux 和 Android 各复用 226 个。链接包预计在北京时间 2027-01-14 09:17 至 09:18 到期，届时如仍有基线归档可重编适配代码。

[版本 10 的三端缓存验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52873046078)后，[补测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52874453058)在每个平台通过 10 项预检、75 项文件改动检查和当时的六种情况。先用同一指纹实际取回链接包，再仅在测试进程内把对应的 Actions 校验记录标记为失效。`archive` 模式跳过了未获校验的包，未查询 OCI 仓库。Android 单独修改 Cookie 通信代码时保留指纹，修改共享的 `core/cookie_store.inc` 会使三端指纹失效。只改应用时，Windows 取回 291 个文件，Linux 和 Android 各取回 226 个。进入重编路径时，三个平台分别验证了 36、24、24 份基线 ZIP。损坏的链接包都在解压前被拒绝。当时的链接包预计在北京时间 2027-01-14 08:38 至 08:41 到期。[基线归档](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755028733)预计在北京时间 2027-01-29 21:00 左右到期，之后仍需有可用的原始分片或其他已核验的备份才能恢复。

[版本 9 的三端缓存验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52869858260)在每个平台通过 10 项预检、70 项文件改动检查和当时的五种情况。只改应用时，Windows 复用了 291 个文件，Linux 和 Android 各复用 226 个。改动内核补丁、链接包过期和强制重编时，三端都能取回各自的 36、24、24 份基线 ZIP。三次损坏检测都在解包前停止。当时的链接包预计在北京时间 2027-01-14 06:53 至 06:56 到期，届时可从仍保留的基线重编适配代码。

[三端下载与到期测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52864378316)覆盖三个平台共九次恢复。仅改应用时，Windows 复用了 291 个文件，Linux 和 Android 各复用 226 个。改动内核补丁时，以及指纹匹配但链接包已过期时，三端均返回 `hit=false`，分别下载并核验 36、24、24 份基线 ZIP。所有源码改动都保留了下来。此处只模拟链接包过期，校验记录和基线均取自真实 Actions 归档。

[版本 8 对应的三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52858104566)每端通过 10 项预检、63 项文件改动检查，以及新增补丁、更换编译器和三份独立基线的测试。仅改应用时，Windows 复用 291 个链接输入文件，Linux 和 Android 各复用 226 个。再改内核补丁时，分别取回 36、24、24 份基线 ZIP。六次恢复后源码修改均逐字节保留。这里实际下载和解包，未编译临时改动。

[扩展后的三端实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52853554956)在每个平台通过了 10 项预检、60 项文件改动测试和两次真实下载。只改应用代码时复用链接包，同时修改内核补丁时取回全部 84 份基线 ZIP。两种情况下，各端修改的文件在恢复前后都逐字节一致。此次只准备重编输入，没有为测试注释重新编译内核，没有连接 Docker Hub。

[最初的三端下载实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52846630923)的六次选择均符合预期。修改应用入口后直接取回链接输入，未下载基线。单独修改 [ci/file_picker.py](ci/file_picker.py) 后，三端均从[同一批归档](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755028733)恢复基线，没有带入旧版适配对象。

| 平台 | 只改应用入口，`hit=true` | 改内核补丁，`hit=false` |
| --- | --- | --- |
| Windows | `windows/main.cpp`，取回 291 个链接输入文件 | 校验并解包 36 份基线 ZIP |
| Linux | `linux/main.cpp`，取回 226 个链接输入文件 | 校验并解包 24 份基线 ZIP |
| Android | `android/Browser.java`，取回 226 个链接输入文件 | 校验并解包 24 份基线 ZIP |

[三端缓存检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52850842253)在每个平台通过 10 项预检和 57 项文件改动测试。新增的两个宿主实现文件和三份双账户测试都不改变内核指纹。[Windows 实际构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52849929448)在更新目录权限后复用了原链接包，重新编译并验证了应用。

[轻量预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52846044926)在每个平台通过了 10 项检查和 52 项文件改动测试。新增的 Linux 来宾测试不会改变浏览内核指纹。[Linux 实际重链](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52845633173)复用了 `52829545574` 的内核，CLI 从 90,353,960 字节压缩到 34,073,352 字节。

[安装版本 7 的三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52844025813)确认 Windows、Linux 和 Android 都能复用各自的链接包。按作业起止时间计，Android [安装版本 6](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52839759625)耗时 1 分 38 秒，[安装版本 7](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842158146)耗时 1 分 36 秒。两次都是 `cache_mode=archive`，内核编译步骤均跳过。与[从基线重编](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829519679)相比，单次约节省 2 分半钟。未连接 Docker Hub。

[新增文档服务后的三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52840652483)每个平台均通过 10 项检查和 46 项文件修改测试。新增的 6 项包含 Android 标签会话、两份上传测试和独立文档服务的清单、Java 源码、构建脚本。这些修改都保留原指纹。实际[重链安装版本 6](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52839759625)时，应用和 APK 摘要已更新，内核仍取自 `52829519679`。

[三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52836017625)每个平台均通过 10 项检查和 40 项文件编辑测试。三个指纹都匹配已复核的链接包，运行时没有配置令牌，自动发布关闭。[仓库检查测试](tests/kernel_readiness.py)用离线响应验证公开仓库、错误的账号或仓库名、仓库不存在及可见性不明确时不会调用 ORAS。此项不验证 Docker Hub 的在线权限。

[默认模式与故障回退实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52836032827)在三个平台各使用空目录。未配置令牌时，`auto` 直接从 Actions 下载、校验并解包对应的链接包。临时 OCI 仓库正常时，禁用 Actions 归档查询仍可恢复 3 份链接包和 84 份基线 ZIP。模拟仓库拒绝连接时，`auto` 从 Actions 恢复链接包和基线，`hub` 在读取已固定版本失败后停止。日志中的 `connection refused` 来自故意关闭的回环端口。发布作业已跳过。

[预检中的文件变化测试](tests/kernel_fingerprint.py)对运行器上的临时源码副本逐项修改，再用构建时的指纹函数检查结果。修改窗口、应用清单、升级脚本、测试和说明文档都能保留指纹。内核补丁、共享头文件和编译器的变化会使原指纹失效。更换某一平台基线的摘要只影响该平台。预检不会改动 Git 中的校验记录。

系统文件选择器接入后，[三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52832251917)显示当前工具链、指纹和已复核记录一致。链接包预计在北京时间 2027-01-14 04:07 至 04:09 到期。[按固定记录恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52832268771)在禁用 Actions 归档读取时从临时 OCI 仓库还原 3 份链接包和 84 份基线 ZIP。仓库拒绝连接时，`auto` 回退到 Actions，`hub` 停止读取。没有连接 Docker Hub。

[上传修复后的预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824860187)在每个平台检查 34 项文件编辑、一个新增补丁、三份独立基线及编译器变化。三端工具链均匹配 [Git 中的校验记录](ci/inputs/)。当时可用的链接包预计在北京时间 2027-01-14 03:26 至 03:30 到期。随后使用 `pinned` 的[回环仓库检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824874229)在禁止访问 Actions 归档时还原三份链接包和 84 份基线 ZIP，拒绝不匹配的摘要。临时仓库拒绝连接时，`auto` 从 Actions 恢复，`hub` 在查询 Actions 前停止。两次工作流均未连接 Docker Hub。

[三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52818287758)在每个平台检查了 29 项文件编辑、一个新增补丁、三份独立基线及编译器变化。随后使用实际工具链查询 Actions，匹配到 Windows `52812786887`、Linux `52811565340`、Android `52811550993`。它们都能用于当前构建，Git 中的旧记录对应更早的指纹。 [回环仓库实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52818333046)在禁止读取 Actions 归档的恢复阶段，凭核对过的记录还原三份链接包和 84 份基线 ZIP，并拒绝了摘要错误的文件。发布作业已跳过。

- `Current fingerprint` 对应当前代码和工具链可匹配的构建。`Reviewed build` 对应 Git 中选定的构建。同一指纹可能有多次构建，请按运行号区分。
- 首次导入当前版本时，先看 `First Docker Hub import for this checkout`。指纹匹配且已复核的包和记录都在时，可选 `pinned`。如果只剩其他匹配的构建，摘要会给出可供复核的运行号，请先关闭 `publish` 验证。若没有可导入的包，摘要会提示重编或先恢复基线。
- `Inputs for first upload with pinned` 显示 `present` 时，Actions 中仍有选定构建的链接包、校验记录和对应基线。若显示 `incomplete`，可按表中缺失的项目决定需要重新生成链接包还是恢复基线。
- 默认检查只读取 Actions 元数据和小型校验记录。它显示 Docker Hub 令牌是否已配置和自动发布开关状态，不连接 Docker Hub，也不下载内核。实际构建和上传仍会逐包核对摘要。需要确认远端副本时，请用下文的私有仓库只读检查。

[三端预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52805887237)确认提交 `46d910d` 的指纹均匹配已复核的构建。链接包在北京时间 2027-01-13 23:24 至 23:27 之间到期。[实际恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52805903584)也选用了预检列出的[基线归档](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755028733)，预计于北京时间 2027-01-29 21:00 前后到期。多份归档并存时，在查询返回的候选中优先选择到期最晚且来源核验通过的副本。

#### 在 Actions 内验证私有仓库传输

在 `main` 运行 [OCI 验证与发布](.github/workflows/kernel-registry.yml)，保持 `publish` 关闭。只核对基线时留空三个构建号。要验证当前已复核的浏览内核，将 `windows_build`、`linux_build`、`android_build` 都设为 `pinned`。这两种测试都无需配置 Docker Hub 令牌。

指定链接包后，[源码改动测试](tests/kernel_oci_edits.py)在临时副本中调用构建使用的 `prepare`。它禁止从 Actions 下载或回退到原始分片，逐次检查拉取对象、解包结果、`hit` 和修改后的文件内容。可在日志中搜索 `Verified OCI auto routing`、`Verified OCI hub routing` 和 `Verified OCI rebuild routing`。

| 改动与校验记录 | 临时 OCI 仓库的预期结果（默认 `auto`） |
| --- | --- |
| 指纹符合固定记录，但临时标签不存在，也没有可用的 Actions 记录 | 查询清单收到 404，取回基线，`hit=false` |
| 同一标签指向另一个 ZIP，也没有可用的 Actions 记录 | 清单摘要不符，跳过该 ZIP 的下载，取回基线，`hit=false` |
| 只改应用入口，已有匹配的固定记录 | 只拉链接包，跳过记录查询，`hit=true` |
| 只改应用入口，没有固定记录，查询返回匹配记录 | 只拉链接包，`hit=true` |
| 固定记录属于其他指纹，查询返回当前指纹的记录 | 跳过旧标签，只拉当前指纹的链接包，`hit=true` |
| 源码不变，只改变编译器标识，新指纹没有匹配记录 | 跳过旧链接包，只拉基线，`hit=false` |
| 再修改内核补丁，新指纹没有匹配记录 | 只拉该平台的基线，`hit=false`，准备重编 |
| 同一补丁改动，选择 `hub`，新指纹没有匹配记录 | 只取回该平台的私有基线，`hit=false` |
| 同一补丁改动，查询到新指纹的校验记录且对应标签已存在 | 跳过旧标签，只拉取新指纹的链接包，`hit=true` |
| 等长修改共享头文件，保留修改时间 | 只拉各平台的基线，`hit=false`，保留应用和头文件改动 |
| 撤销本平台的内核补丁改动，保留应用和其他平台的改动 | 指纹恢复，只拉原链接包，`hit=true` |
| 指纹匹配固定记录，明确选择 `rebuild` | 跳过链接包和记录查询，只取回基线，`hit=false` |

三个目标都在 Linux 运行器上使用测试工具链标识，模拟 Actions 校验记录查询结果。测试固定记录与当前指纹不符或内核改动已有匹配记录时，两个标签下放置同一份真实 ZIP，并核对实际请求的标签。这样即使文件摘要相同，也能发现拿错构建的情况。测试记录留在临时目录，不编译测试改动。各平台实际工具链的指纹和 Actions 下载另由[内核预检](#构建前检查可复用的内核)核对。

[三端共 36 项验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53073414414)通过。相同的内核补丁改动，在没有匹配记录时，`auto` 和 `hub` 都只取回基线。补入临时记录和对应标签后，`auto` 只取回该指纹的链接包。撤销补丁后又命中原来的包。断开临时仓库后，`auto` 从 Actions 恢复，`hub` 在访问 Actions 前停止。发布作业跳过，未连接 Docker Hub。

[三端共 30 项验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52997920854)通过。新增的 `shared` 检查在相同文件大小和修改时间下识别了共享头文件的内容变更。Windows 只取回 36 份基线 ZIP，Linux 和 Android 各取回 24 份。另行断开临时仓库后，`auto` 从 Actions 恢复。发布作业跳过，未连接 Docker Hub。

[此前的 27 项验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52992181034)通过。每个平台的 `stale-pin` 都只取回当前指纹对应的链接包。`compiler` 只改变编译器标识，Windows 取回 36 份基线 ZIP，Linux 和 Android 各取回 24 份。仓库拒绝连接时，三端都从 Actions 恢复。发布作业跳过，未连接 Docker Hub。

[原有七项复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52991411681)和[三端临时仓库验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52984381117)使用当前三份固定记录，逐一验证了 21 种组合以及仓库拒绝连接后的行为。`auto` 从 Actions 恢复了链接包和基线，`hub` 对有固定记录的链接包直接报告失败。发布作业已跳过，未连接 Docker Hub。

[此前的临时仓库验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52976435758)通过了当时的 21 种组合。撤销内核改动后，三端都只拉回链接包。指纹相同而选择强制重编时，Windows 只下载 36 份基线 ZIP，Linux 和 Android 各下载 24 份。仓库拒绝连接后，`auto` 成功从 Actions 恢复链接包和基线，`hub` 在查询 Actions 前停止。发布作业已跳过。[同期实际下载检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52976451297)在每个平台核对 116 项文件改动和 7 种下载情形，单改 Android 停止加载测试不会改变内核指纹。

[三端验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52968973074)通过了当时的 15 种组合。同一个临时标签先返回 404，再指向摘要不符的 ZIP，最后恢复为正确的链接包。前两次各拉取一次已核验的基线，正确包恢复后立即命中。三端均保留源码修改。仓库断连时，`auto` 从 Actions 恢复，`hub` 停止。发布作业已跳过。[首次验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52968723317)将链接包查询也计入基线下载次数，`ec559df` 修正了测试计数。

[三端实际工具链和下载检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52968734604)每端通过 14 项预检、115 项文件改动及 7 种下载情形。只改应用时，Windows 恢复 292 个链接输入，Linux 和 Android 各恢复 226 个。改动本平台的内核补丁后，Windows 恢复 36 份基线 ZIP，Linux 和 Android 各恢复 24 份。这两项检查验证构建前的选择和解包，[编译和重链耗时另见实测](#内核缓存实测)。

提交 `c3bcf19` 的[临时仓库验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52898143809)通过了当时的 9 种平台与改动组合。补丁变化后，Windows 只取回 36 份基线 ZIP，Linux 和 Android 各取回 24 份。所有源码改动均保留，发布作业已跳过。[同期预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52898155807)在每个平台通过 10 项预检、83 项文件改动检查和 6 项下载测试，三个实际指纹均匹配已复核的版本。

[版本 11 的回环仓库测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878441363)使用三份已复核的校验记录，关闭 Actions 归档查询后，从临时 OCI 仓库恢复了三个链接包和 84 份基线 ZIP。端口拒绝连接时，`auto` 从 Actions 取得链接包和基线，`hub` 在向 Actions 发起请求前停止。测试使用 `publish=false`，未访问 Docker Hub。

[版本 10 的回环仓库测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52873033710)以 `publish=false` 和三个 `pinned` 输入运行。关闭 Actions 归档查询后，临时仓库能按固定摘要恢复三个链接包和 84 份基线 ZIP。模拟连接失败时，`auto` 从 Actions 取回链接包和基线，`hub` 停止读取。没有连接 Docker Hub。

[版本 9 的回环仓库测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52869921568)使用三端的 `pinned` 记录，关闭发布。屏蔽 Actions 归档读取后，从临时仓库恢复了 3 份链接包和 84 份基线 ZIP。模拟仓库拒绝连接时，`auto` 改用 Actions，`hub` 对已固定的包直接停止。Windows 运行器也通过了本地 OCI 布局的写入和读取。未连接 Docker Hub。

[临时 HTTPS 仓库](tests/kernel_tls.py)仅在运行器回环地址监听，使用本次生成的证书和口令。匿名访问应返回 401。ORAS 登录、上传、查询清单及按摘要回读均通过实际 TLS 连接。只有 Docker Hub 特有的管理接口使用离线响应，线上账号权限和仓库可见性仍需单独确认。

- [已复核的三端内核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52847562353)在禁用 Actions 归档读取后，从临时仓库独立恢复了三个链接包和 84 份基线 ZIP。错误摘要、缺少清单项的包被拒绝。故意让回环端口拒绝连接时，`auto` 从 Actions 恢复，`hub` 对已固定的包停止读取。
- [构建号留空](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52847764521)时，三端各验证完整基线，并用其中一个分片检查单层传输。两轮均确认每次登录使用的临时配置已清理，发布作业均跳过。
- 以上三端仓库传输都在 Linux 运行器上执行。Windows 运行器另用本地 OCI 布局核对客户端和文件内容。[再次预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52847548222)确认传输代码的修改保留了原有三端构建指纹。

#### 可选的 Docker Hub 私有仓库

1. 预先创建私有仓库 `foreverzephyr/my-mini-browser-kernel`。在 [Actions Secrets](https://github.com/forever-zephyr/my_mini_browser/settings/secrets/actions) 保存新建的 `DOCKERHUB_TOKEN`，上传需要读写权限，不需要删除权限。`DOCKERHUB_USERNAME` 默认取 `foreverzephyr`。不要将令牌写入代码、日志或工作流输入。
2. 在 `main` 运行 [OCI 验证与发布](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/kernel-registry.yml)。默认只测临时仓库。在 `windows_build`、`linux_build`、`android_build` 分别填入 `pinned` 选择已复核的链接包，填入运行号可验证新包，留空只处理该平台的基线。首次上传时，工作流会向 Actions 重新核对成功构建、记录和 ZIP。选择实际生成缓存的成功运行。即使相同指纹后来重新编译过，导入仍会在选定的运行内核对链接包和独立校验记录。命中缓存的构建不会再次上传链接输入。若文件已过期，可先运行 `cache_mode=rebuild` 获取新记录。
3. 选择 `publish` 后，工作流先在临时仓库验证传输，再检查目标仓库的名称和私有状态，上传三端基线和选定的链接输入，按清单摘要拉回逐层核对。目标缺失或公开时拒绝上传。随后用 `cache_mode=hub` 验证从私有仓库读取。
4. 若需自动保存后续新编译的链接输入，把仓库变量 `DOCKERHUB_PUBLISH` 设为 `true`。手动构建产生了新缓存且平台检查通过后才会执行[发布工作流](.github/workflows/publish-kernel.yml)。`archive` 只限制读取来源，关闭自动上传需移除该变量或将它设为 `false`。缓存不包含临时证书私钥、APK 签名密钥或用户配置。
5. 更新长期保留的版本时，用新运行号执行第 2 步。从成功的验证任务下载 `candidate-receipt-平台`，核对提交、运行号、指纹、基线和 ZIP 摘要，将其中的 JSON 放入 `ci/inputs/` 并提交。再以 `pinned` 验证。工作流不会自行修改 Git 文件，更新记录本身也不会让构建指纹失效。

要单独检查私有仓库能否在 Actions 归档到期后继续使用，可以在 `main` 手动运行[私有仓库只读检查](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/verify-kernel-hub.yml)。工作流只需 Docker Hub 读取权限。它按 Git 中的三份校验记录在空目录恢复链接包，再逐个核对 84 份基线 ZIP。即使链接包命中，也会检查下一次重编要用的基线。缺少记录、令牌或文件都会失败，不会改用 Actions 归档，也不会推送任何内容。每个平台的作业摘要列出原构建号、链接包指纹、ZIP 摘要和基线标识。

[三端恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52799157265)用 Actions 运行器上的临时 OCI 仓库验证了同一套[恢复逻辑](ci/oci/verify_backup.py)。测试先上传已复核的真实文件，随后禁止写入和查询 Actions 归档，成功恢复了三份链接包和 Windows 36 份、Linux 24 份、Android 24 份基线 ZIP。Docker Hub 私有仓库的实际登录、上传和下载仍待验证。

#### 内核缓存实测

[Android 安装版本 25](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53003809479)只改动应用侧保存逻辑和安装版本，`cache_mode=archive` 复用[构建 52979184056](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979184056)的链接包。重链接、打包和平台检查共 1 分 32 秒，较同一内核从基线重编少用 3 分 47 秒。发布步骤跳过。与版本 24 的 APK 相比，清单与 DEX 摘要改变，ARM64 库的摘要相同。

[Android 安装版本 24](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995063581)修改了配置读取、网页上传和应用清单，`cache_mode=archive` 命中[原内核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979184056)，跳过内核编译和发布。重新链接、打包及平台检查共 1 分 35 秒，比原内核从基线重编时少用 3 分 44 秒。两次均从首个作业启动计至最后一个实际作业结束，未测 Docker Hub 传输。

在 `1c8416f` 上重新构建三端。构建日志的 `Reused verified link inputs` 分别指向下表左列的原构建号。两轮均使用 `cache_mode=archive`，从首个实际作业开始计至最后一个实际作业结束，包含排队间隔、重新链接、打包及平台检查。运行器负载会影响这些时间。

| 平台 | 从固定基线重编适配代码 | 复用并重链 | 本次少用 |
| --- | ---: | ---: | ---: |
| Windows x64 | [5 分 28 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52982905263) | [2 分 16 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52984435051) | 3 分 12 秒 |
| Linux x64 | [10 分 08 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979201414) | [4 分 30 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52984992403) | 5 分 38 秒 |
| Android arm64 | [5 分 19 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979184056) | [1 分 32 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52985006508) | 3 分 47 秒 |

本轮链接包预计在北京时间 2027-01-14 22:15 至 22:41 到期。[下载验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52984401460)和[临时 OCI 验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52984381117)均已通过。开发包下载仍指向完成回归的版本，复用测试不替换开发包。

将停止加载适配移到两端共用的模块时，缓存指纹实现也发生了变化，[首次预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52979215084)显示三端都需要从基线重编。随后只改 Windows 的按键适配，[第二次预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52980840995)显示仅 Windows 需要重编，Linux 和 Android 分别可复用运行 `52979201414` 和 `52979184056`。每端核对 119 项文件改动，单独修改 `ci/document_stop.py` 只会影响 Windows 和 Android。

Android 版本 23 的[首次构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52971480818)从基线重编 Android 网络适配，用时 3 分 46 秒。修正工具栏手势后，[再次构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974083279)复用了相同内核，用时 1 分 48 秒，少用 1 分 58 秒。两次均用 `cache_mode=archive`，从首个作业开始计至最后一个作业结束。[三端实际下载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974098577)核对每端 115 项文件改动及 7 种下载情形。[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974112997)恢复了三个链接包和 84 份基线 ZIP，未向 Docker Hub 发布。

Android 安装版本 22 改动了 [Blink 编辑适配](ci/android-editing.inc)。`f8ea0e9` 的[基线重编](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52960935673)用时 5 分 10 秒，`11de2ca` 的[跨提交复用](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52962935004)明确命中构建 `52960935673` 的链接包，用时 1 分 38 秒，少用 3 分 32 秒。两次均使用 `cache_mode=archive`，从首个作业开始计至末个作业完成。链接包预计在北京时间 2027-01-14 20:06 到期。

[三端真实下载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52962953351)验证了各平台的文件变更、基线和工具链对复用的影响。[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52962963384)按 Git 中的独立记录恢复了三个链接包以及 Windows 36 份、Linux 24 份、Android 24 份基线。模拟仓库拒绝连接后，三端都从 Actions 取回链接包和基线。未向 Docker Hub 发布。

##### 安装版本 21 同期的复用对照

安装版本 21 这批构建中，只有 Android 的内核指纹发生变化。在 `909c614` [从基线重编](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52954603823)用时 3 分 47 秒，在 `0029c85` [复用原链接包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52956439545)用时 1 分 33 秒，本次少用 2 分 14 秒。两轮均使用 `cache_mode=archive`，从首个实际作业开始计至最后一个实际作业结束，包含作业间等待。新版 Android 链接包预计在北京时间 2027-01-14 19:18 到期。

[三端下载验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52956458731)各通过 14 项预检、113 项文件改动及 7 种下载情形。Windows 和 Linux 仍匹配原来的链接包。[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52956471905)按固定记录回读了三端链接包和 84 份基线 ZIP。仓库拒绝连接后，`auto` 从 Actions 恢复了链接包和基线。没有向 Docker Hub 发布。

##### 安装版本 20 同期的复用对照

`1a330a7` 更新了内核适配和链接包清单，三端从固定基线重编。到 `c60149b`，改动只涉及测试、说明和复核记录，三端均从 Actions 读回各自的原链接包，跳过适配代码编译，重新链接并通过平台检查。两轮都使用 `cache_mode=archive`。用时从首个实际作业开始计至最后一个实际作业结束，包含作业间等待，仅代表本次运行。

| 平台 | 从基线重编适配代码 | 复用原链接包 | 本次节省 |
| --- | ---: | ---: | ---: |
| Windows x64 | [7 分 18 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52947487096) | [2 分 11 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52950666518) | 5 分 7 秒 |
| Linux x64 | [6 分 35 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52947505913) | [5 分 1 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52950680245) | 1 分 34 秒 |
| Android arm64 | [4 分 31 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52947468986) | [1 分 26 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52950650801) | 3 分 5 秒 |

[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949361577)按 Git 中的固定记录回读了三份链接包和 84 份基线 ZIP，也验证了仓库不可达时 `auto` 回退到 Actions。发布作业已跳过。三份 Actions 链接包预计在北京时间 2027-01-14 18:27 至 18:31 到期。

##### 安装版本 19 同期的复用对照

`31c33f5` 更新了 Windows 与 Android 共用的按键转换模块，以及 Android 与 Linux 共用的 ELF 适配脚本。三端指纹都发生了变化，只有 Android 启用了新的派发方式。随后 `aab2c64` 只改测试，三端都从 Actions 复用了原构建的链接包，并重新链接应用。两轮均使用 `cache_mode=archive`。下表从首个实际作业开始计至最后一个实际作业结束，含作业间等待，仅代表本次运行。

| 平台 | 从基线重编适配代码 | 只改测试后复用 | 本次节省 |
| --- | ---: | ---: | ---: |
| Windows x64 | [5 分 59 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52940306496) | [2 分 31 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941495726) | 3 分 28 秒 |
| Linux x64 | [7 分 50 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52940295068) | [3 分 39 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941475459) | 4 分 11 秒 |
| Android arm64 | [5 分 10 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52940281147) | [1 分 38 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941465037) | 3 分 32 秒 |

[按运行号导入](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941437365)和[按固定记录回读](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52942117255)均通过三份链接包和 84 份基线 ZIP 的核验，两轮都使用临时 OCI 仓库并跳过 Docker Hub 发布。链接包预计在北京时间 2027-01-14 17:36 至 17:38 到期。

##### 安装版本 18 同期的复用对照

当时由 `8accfe4` 生成三份链接包。随后 `04936bd` 只改模拟器键盘和输入测试，三端都从 Actions 命中前一次的链接包，重新链接并验证了当前应用。两次构建都用 `cache_mode=archive`。从首个实际作业开始计至最后一个实际作业结束，包含作业间等待。下表是单次结果，运行器和网络速度会有波动。

| 平台 | 从基线重编适配代码 | 只改测试后复用 | 本次节省 |
| --- | ---: | ---: | ---: |
| Windows x64 | [5 分 51 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52934468656) | [2 分 18 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935541768) | 3 分 33 秒 |
| Linux x64 | [7 分 36 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52934444977) | [3 分 37 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935528343) | 3 分 59 秒 |
| Android arm64 | [4 分 40 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52934429723) | [1 分 45 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935514504) | 2 分 55 秒 |

[按运行号导入](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935488709)和[按固定记录回读](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52936314922)都核对了 3 个链接包和 84 份基线 ZIP，在运行器内的临时 OCI 仓库测试恢复和断连回退。两轮均跳过 Docker Hub 发布。链接包预计在北京时间 2027-01-14 16:54 至 16:56 到期。

##### 上一轮复用对照

`617a2ce` 修改了指纹算法，三端均从原有基线重编。随后 `0a94294` 只改了 Windows 的测试代码和公网待办测试。三份构建日志都记录了 `Reused verified link inputs` 和对应的原构建号，应用重新链接并通过平台检查。两轮均选 `cache_mode=archive`。下表是各一次实测，从首个实际作业开始至最后一个实际作业结束，包含中间等待。

| 平台 | 指纹改变后重编 | 只改测试后复用 | 本次节省 |
| --- | ---: | ---: | ---: |
| Windows x64 | [6 分 50 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52929068644) | [2 分 5 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930248935) | 4 分 45 秒 |
| Linux x64 | [7 分 13 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52929098479) | [4 分 7 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930280096) | 3 分 6 秒 |
| Android arm64 | [4 分 36 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52929084591) | [1 分 36 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930266949) | 3 分钟 |

[真实下载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930736258)和[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930748700)都在临时源码副本中验证了跨平台改动。Linux 和 Android 同时改应用与 Windows 键盘补丁仍命中，Windows 改应用与 Android 证书补丁也命中。再修改各端自己的内核输入时，只取回基线。临时仓库断开后，三端均从 Actions 恢复。未向 Docker Hub 发布。三个链接包预计在北京时间 2027-01-14 16:14 至 16:17 到期。

[最初的 Windows 复用构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52927403035)已经命中缓存，随后在窗口自检中超时。现在[自检](windows/main.cpp)会等原标签从隐藏恢复并绘制两帧，再点击页面，确认计数从 42 变成 43。两轮新构建和[独立可见性测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52930130015)都通过了。

#### 先前的内核缓存记录

`7eb5af5` 修改了 [core/site_updates.hpp](core/site_updates.hpp)，三端指纹均改变，Actions 从原有基线重编适配代码。[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919851488)按运行号校验三份链接包后，将原构建的提交、运行号、指纹和内层 ZIP 摘要固定到 [ci/inputs/](ci/inputs/)。[按固定记录回读](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52920500263)恢复了三份链接包和 84 份基线 ZIP。临时仓库断开后，`auto` 从 Actions 恢复，`hub` 停止。没有向 Docker Hub 发布。

[真实下载验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52920511410)每端检查 93 项文件修改、14 项预检和 7 种下载情况。只改宿主时复用，内核输入改变或指定重编时恢复基线，最新包缺失时可使用较早的同指纹包。过期或缺少独立校验记录的包会跳过，下载内容损坏时在解压前终止。三份链接包预计在北京时间 2027-01-14 14:53 至 14:55 到期。

`b43e438` 与上述开发包相比只改了测试和复核记录。再次运行常规构建，三端日志均显示从 `7eb5af5` 恢复已验证的链接包，跳过内核编译，重新链接应用并通过平台检查。两轮均选择 `cache_mode=archive`，发布作业均跳过。下表为各一次观测，从首个实际作业开始至最后一个实际作业结束，含中间等待。

| 平台 | 共享头文件改变后重编 | 复用链接包后重链 | 本次减少 |
| --- | ---: | ---: | ---: |
| Windows x64 | [6 分 1 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52918701122) | [2 分 25 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52921382128) | 3 分 36 秒 |
| Linux x64 | [8 分 5 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52918727402) | [4 分 22 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52921407256) | 3 分 43 秒 |
| Android arm64 | [4 分 23 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52918711265) | [1 分 24 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52921394980) | 2 分 59 秒 |

[Android 安装版本 15](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52914555480)只改动应用界面、标签管理、安装清单和测试。`cache_mode=archive` 从[版本 14](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52910973104)恢复了已校验的链接包，跳过内核编译，再链接并测试新应用。两版的 ARM64 库摘要相同，DEX 和安装清单已改变。Docker Hub 客户端安装和发布均跳过。

`4605f7a` 修改了共享头文件 [core/site_updates.hpp](core/site_updates.hpp)，三端指纹随之改变，均从固定基线重编。[按运行号核对](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911850572)后更新了 [ci/inputs/](ci/inputs/) 中的三份校验记录。[真实下载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52912224431)和[按固定记录回读](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52912214215)均通过，临时 OCI 仓库断开时 `auto` 从 Actions 恢复，`hub` 停止。链接包预计于北京时间 2027-01-14 13:50 至 13:54 到期。这一轮没有向 Docker Hub 发布。

提交 `b5b6e56` 加强了预检和导入时的来源校验。三个正常构建都复用了 `38a02eb` 的链接包，跳过内核编译，重新链接应用并通过平台检查。两组使用 `cache_mode=archive`，均跳过发布。下表每项测量一次，计时从首个实际作业开始到最后一个实际作业结束，含作业间等待。

| 平台 | 从基线重编适配代码 | 复用内核后重链 | 本次减少 |
| --- | ---: | ---: | ---: |
| Windows x64 | [6 分 58 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52906593122) | [2 分 25 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52909380693) | 4 分 33 秒 |
| Linux x64 | [6 分 57 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52906609855) | [4 分 52 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52909392913) | 2 分 5 秒 |
| Android arm64 | [4 分 8 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52906622235) | [1 分 54 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52909412682) | 2 分 14 秒 |

`38a02eb` 修改了网页存储补丁和共享头文件，三端从基线重编。用[临时仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907576285)验证链接包，并将与原构建日志一致的三份校验记录提交到 [ci/inputs/](ci/inputs/)。[下载复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907923020)在三端分别通过 90 项文件变更、13 项预检和 7 种下载情况。链接包预计在北京时间 2027-01-14 13:14 至 13:18 到期。[按固定记录回读](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907908959)验证了三份链接包和 84 份基线 ZIP。断开临时仓库后，`auto` 从 Actions 恢复，`hub` 停止。两次仓库验证都跳过了 Docker Hub 发布。

`9c89df4` 修改了参与指纹计算的缓存脚本，三端从[同一批基线归档](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755028733)重编。随后 `cff5a5a` 只改测试与验证工作流，三端均命中对应的链接包并跳过内核编译。每项各计一次，从首个实际作业开始计至最后一个实际作业结束，含作业间等待。均使用 `cache_mode=archive`。

| 平台 | 从基线重编 | 命中缓存后重链 | 本次减少 |
| --- | ---: | ---: | ---: |
| Windows x64 | [6 分 57 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52903804314) | [2 分 8 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52904906742) | 4 分 49 秒 |
| Linux x64 | [7 分 45 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52903818012) | [4 分 11 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52904917118) | 3 分 34 秒 |
| Android arm64 | [4 分 20 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52903829355) | [1 分 42 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52904926727) | 2 分 38 秒 |

[按运行号验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52904839835)后，逐项比对原构建日志并固定三份校验记录。[预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52905233984)确认三端工具链与记录匹配，链接包预计在北京时间 2027-01-14 12:51 至 12:54 到期。[按固定记录复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52905221529)从临时仓库回读三个链接包和 84 份基线 ZIP，断连时 `auto` 改用 Actions，`hub` 停止。所有发布作业均跳过，未测 Docker Hub 实际传输。

`9403ab0` 修改了 [core/site_updates.hpp](core/site_updates.hpp) 和 [ci/site-data.inc](ci/site-data.inc)，三端都从固定基线重编。[按运行号复核](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900998208)后，将新链接包的指纹、基线与摘要保存在 [ci/inputs/](ci/inputs/)。[按固定记录回读](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901397142)验证了临时仓库里的三个链接包和 84 份基线，断连后 `auto` 从 Actions 恢复。两次都跳过了 Docker Hub 发布。

[各平台真实工具链验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901407657)各通过 87 项文件变化检查、10 项预检和 6 项下载测试。修改 Windows 窗口代码或测试用例仍可复用链接包，修改共享通知头文件会使三端指纹改变。Windows 复用 291 个文件，Linux 和 Android 各复用 226 个。这批链接包预计在北京时间 2027-01-14 12:20 到期。

提交 `4d542c8` 的三次构建均从 Actions 复用了 `9403ab0` 对应的链接包，跳过内核编译，重新链接应用并通过平台检查。下表按首个实际作业开始至最后一个实际作业结束计算，每项各计一次，含作业间等待。均使用 `cache_mode=archive`，发布作业已跳过。

| 平台 | 从基线重编 | 命中缓存后重链 | 本次减少 |
| --- | ---: | ---: | ---: |
| Windows x64 | [4 分 50 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899854370) | [2 分 26 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52902544604) | 2 分 24 秒 |
| Linux x64 | [8 分 33 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899824246) | [4 分 28 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52902554124) | 4 分 5 秒 |
| Android arm64 | [5 分 15 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899842745) | [1 分 50 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52902565702) | 3 分 25 秒 |

`38a91f6` 修改了共享网页存储格式的实现和内核补丁，三个平台都从固定基线重编适配代码。[临时仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877933244)复核的链接包分别为 Windows 277,513,310 字节、Linux 168,187,432 字节、Android 185,898,689 字节。随后 `adf79b5` 只包含测试、升级输入和校验记录方面的变化。三次重链均从 Actions 取回对应构建的链接包，跳过内核编译，重新构建应用并通过平台检查。

| 平台 | 从基线重编 | 命中缓存后重链 | 本次减少 |
| --- | ---: | ---: | ---: |
| Windows x64 | [5 分 13 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52876887692) | [1 分 47 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878485236) | 3 分 26 秒 |
| Linux x64 | [7 分 34 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52876877423) | [3 分 51 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878474416) | 3 分 43 秒 |
| Android arm64 | [4 分 15 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52876864717) | [1 分 32 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878464080) | 2 分 43 秒 |

以上均为 `cache_mode=archive` 的单次记录，从首个作业开始计至最后一个实际作业结束，含平台检查和作业间等待。未计初次排队，也未测 Docker Hub 传输时间。

`d5e25a1` 修改共享 Cookie 接口和构建脚本，三个平台都从固定基线重编适配代码。[临时仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872647235)复核的新链接包分别为 277,512,681、168,186,159 和 185,898,596 字节。后续提交 `7890a3f` 只改变了测试、升级验证和校验记录，三端都使用原构建的链接包，跳过内核编译，重新链接应用并通过平台检查。

| 平台 | 从基线重编 | 命中缓存后重链 | 本次减少 |
| --- | ---: | ---: | ---: |
| Windows x64 | [7 分 06 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52871510361) | [2 分 23 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52873213131) | 4 分 43 秒 |
| Linux x64 | [7 分 34 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52871498553) | [4 分 36 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52873200235) | 2 分 58 秒 |
| Android arm64 | [4 分 30 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52871488113) | [1 分 31 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52873187574) | 2 分 59 秒 |

以上六次均使用 `cache_mode=archive`，从第一个作业启动计到最后一个实际作业结束，包含中间等待和测试。每种情况只记录一次，未测 Docker Hub 的传输时间。

`9136c3a` 增加 Android 证书补丁并修改共享构建脚本。当时的指纹纳入 `ci/` 顶层的内核补丁，即使只在一个目标上应用，其他两端也会保守地重编适配代码。三个目标都保留了原始源码基线。[临时 HTTPS 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857790203)验证了 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52856507291)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52856522376) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52856266118) 的新链接包，分别为 277,512,670、168,186,159 和 185,898,596 字节。禁用对 Actions 归档的访问后均能从临时仓库恢复。

[Android 首次构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52856266118)重编 70 个文件。后续 `71061d1` 只改测试和复核脚本，[再次构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857352667)命中 `52856266118` 的链接包，跳过内核编译，重新链接 APK 并通过 ARM64 静态程序验证。两次均使用 `cache_mode=archive`，未连接 Docker Hub。 从首个作业启动到最后一个作业结束，分别耗时 4 分 54 秒和 1 分 45 秒。这两次运行相差 3 分 9 秒，未计排队时间。

[按 Git 校验记录复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52858117174)时，三个 `*_build` 均填 `pinned`，`publish=false`。三个平台均按原构建号找到了匹配的链接包，完成临时仓库传输和内容检查。临时端口拒绝连接时，`auto` 从 Actions 恢复链接输入及原始基线，`hub` 在访问 Actions 前停止。

系统文件选择器改动了 Blink 适配和共享头文件。[预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829619239)在每个平台核对 40 项文件编辑、一个新增补丁、三份独立基线及编译器变化。提交 `2fb2c0a` 未命中旧指纹，三端从固定基线重编。[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52830929162)校验了 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829531789)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829545574)、[Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829519679) 的链接包，分别为 277,512,669、168,186,159、185,897,962 字节。Windows 包含 21 个直接链接的适配对象。当时的三份校验记录对应这批构建。

Android 的宿主和测试变更后，[重新链接](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52831550478)复用了 `52829519679` 的链接包，生成了摘要不同的 APK。随后 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833965380) 和 [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833977854) 也复用了各自的链接包。这组计时统一使用 `cache_mode=archive`，三端都跳过内核编译，按当前提交重新链接应用并运行平台检查。以下每项各计一次，从首个作业开始计至最后一个实际作业结束，未连接 Docker Hub。

| 平台 | 从固定基线重编 | 命中缓存后重链 | 节省时间 | 重链后的单独回归 |
| --- | ---: | ---: | ---: | --- |
| Windows x64 | [6 分 13 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829531789) | [2 分 22 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833965380) | 3 分 51 秒 | [系统文件选择](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52834433300) |
| Linux x64 | [7 分 12 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829545574) | [4 分 25 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833977854) | 2 分 47 秒 | [网页上传](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52834795995) |
| Android arm64 | [4 分 7 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829519679) | [1 分 32 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52831550478) | 2 分 35 秒 | [系统文件选择](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52832772959) |

上传适配 `e427c86` 改动了 [ci/form_upload.py](ci/form_upload.py) 和 [ci/view_defaults.py](ci/view_defaults.py)。三端使用 `cache_mode=archive`，从固定基线重编适配代码。[回环 OCI 验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824089574)按构建号导入 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822783069)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822751974)、[Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822767160) 的链接包，分别为 277,458,311、168,186,159、185,887,335 字节。禁用恢复流程对 Actions 归档的访问后，三个包都能从临时仓库恢复。错误摘要被拒绝，发布作业跳过。[Git 中的校验记录](ci/inputs/)已更新至这批构建。

提交 `c6ac229` 只更新说明、复核脚本、校验记录和测试。三端再次使用 `cache_mode=archive`，均从上一提交的链接包重新链接应用，跳过内核重编。下面各计一次，从首个作业开始到最后一个实际作业结束，包含平台检查。数据只反映当次 Actions 运行。

| 平台 | 从基线重编 | 跨提交复用 | 节省时间 |
| --- | ---: | ---: | ---: |
| Windows x64 | [6 分 47 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822783069) | [2 分 13 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824905168) | 4 分 34 秒 |
| Linux x64 | [6 分 47 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822751974) | [4 分 19 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824876276) | 2 分 28 秒 |
| Android arm64 | [4 分 14 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822767160) | [1 分 38 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824890993) | 2 分 36 秒 |

对复用后的 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52825788513)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52825803409) 和 [Android 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52825817995) 再跑[网页文件上传](#网页文件上传)。三端均通过单独上传空文件、连续 308 和 307 跳转及原始字节检查。两个图形界面都在确认后才重发，命令行仍只保留第一次回执。

2026-12-31 在 `main` 用 `cache_mode=auto` 验证。修改[历史记录复制逻辑](ci/view_defaults.py)后，三端的指纹都变了。Actions 从[固定基线](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755028733)重编适配代码。随后 Windows 在同一提交复用，Linux 和 Android 从 `d1f02c6` 到 `57cf808` 只改预检、文档和测试，也复用了各自的链接包。每次都重新链接应用并检查[单次表单提交和回执渲染](tests/navigation.py)。Windows 和 Linux 在压缩前后各检查一次，Android 使用 ARM64 运行器的独立页面程序。

| 平台 | 从基线重编 | 复用 Actions 链接包 | 本次节省 |
| --- | ---: | ---: | ---: |
| Windows x64 | [6 分 18 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52812786887) | [1 分 55 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813954744) | 4 分 23 秒 |
| Linux x64 | [7 分 55 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52811565340) | [4 分 28 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813074359) | 3 分 27 秒 |
| Android arm64 | [4 分 30 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52811550993) | [1 分 25 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813062677) | 3 分 05 秒 |

每项仅测一次，从首个作业启动算到最后一个实际作业结束，含重链和平台检查。[预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813928091)将本批构建与 Git 中固定的旧记录区分开。[临时 OCI 仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813942227)在禁用 Actions 归档读取后恢复本批三个链接包及 84 份基线 ZIP。[故障回退检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813166415)另用已固定的包验证仓库不可达时的行为。这轮只验证缓存逻辑，未更新固定记录，未连接 Docker Hub。

较早的导航保护只修改了应用层。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52801556850) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52801754437) 使用 `cache_mode=auto`，分别从运行 `52779595049` 和 `52779576443` 复用 Actions 链接包，重新构建应用并执行平台检查。计时从第一个实际作业开始到最后一个实际作业结束，分别为 2 分 14 秒和 1 分 21 秒。

`341cbe6` 修改了 Windows 窗口和 Android 界面。用 `cache_mode=auto` 构建时，[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52790494298) 从运行 `52779595049` 复用链接包，用时 2 分 10 秒。[Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52790516844) 从运行 `52779576443` 复用链接包，用时 1 分 49 秒。两次均使用 Actions 归档，重新编译应用并执行平台检查。计时包含作业间隔，不含首次排队。

提交 `74ec597` 固定了开发包 `c980909` 的三份链接包记录。[临时 OCI 仓库验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52781651093)先核对构建来源，再上传 84 份基线文件和三份链接包。禁用恢复代码对 Actions 归档的读取后，三端均能凭 Git 中的记录拉回原包并解压。链接包大小分别为 Windows 277,446,853 字节、Linux 168,167,996 字节和 Android 185,866,760 字节。 这三份链接包的 Actions 副本预计在北京时间 2027-01-13 23:24 至 23:26 到期。Git 中的校验记录只保存元数据。

关闭 `publish` 并选择 `pinned` 时，还会执行[仓库不可达测试](tests/kernel_fallback.py)。[三端实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52783900502)让 ORAS 连接一个拒绝请求的回环端口。对于已固定的链接包和基线，`hub` 均在查询 Actions 前停止。`auto` 则从空目录开始，分别从 Actions 下载并验证匹配的链接包和基线归档，合计三份链接包及 84 份原始 ZIP。日志中这一步的 `connection refused` 是预期现象。

下面的重链使用 Actions 归档。每种情况各测一次，从第一个作业开始计时，到最后一个实际作业结束，包括应用重链和平台检查。未向 Docker Hub 上传，也未测量它的传输速度。

| 平台与校验记录 | 从固定基线重编适配代码 | 跨提交复用链接包 | 节省时间 |
| --- | --- | --- | ---: |
| [Windows x64](https://github.com/forever-zephyr/my_mini_browser/blob/74ec597/ci/inputs/link-windows.json) | [5 分 32 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779595049) | [1 分 54 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52781719050) | 3 分 38 秒 |
| [Linux x64](https://github.com/forever-zephyr/my_mini_browser/blob/74ec597/ci/inputs/link-linux.json) | [6 分 37 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779547955) | [4 分 20 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52781677189) | 2 分 17 秒 |
| [Android arm64](https://github.com/forever-zephyr/my_mini_browser/blob/74ec597/ci/inputs/link-android.json) | [3 分 55 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52779576443) | [1 分 38 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52781700841) | 2 分 17 秒 |

复用后再次运行[刷新和重开测试](tests/cookie_history.py)。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52782428759) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52782432572) 各通过 19 次请求，[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52782508569) 通过 9 次。Windows 的检查程序和 GUI 均从缓存中的第 20 个适配对象 `boundary-19.obj` 链接了跟踪重定向与提交响应的两个函数。

#### 早期内核缓存记录

提交 `d8e9db3` 固定了前一批三端开发包的链接包记录。[按指定运行导入并恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52775275201)验证了 Windows 的 277,412,317 字节、Linux 的 168,168,282 字节和 Android 的 185,865,497 字节。每个平台先向临时 OCI 仓库写入基线和实际链接包，再在恢复代码无法访问 Actions 归档时按 Git 记录拉回链接包，核对摘要和文件清单。此运行未向 Docker Hub 上传。

下表比较该批次生成链接包和在提交 `462416a` 上复用的两次手动构建。计时从首个实际作业开始，到最后一个实际作业结束，均含应用重链和平台检查。每种情况各测一次，不含排队时间。命中缓存的构建使用 GitHub Actions 归档，未测 Docker Hub 的传输速度。

| 平台 | 从固定基线重编适配代码 | 跨提交复用链接包 | 节省时间 |
| --- | --- | --- | ---: |
| Windows x64 | [7 分 58 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52772343696) | [2 分 29 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52775767411) | 5 分 29 秒 |
| Linux x64 | [6 分 05 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52773604327) | [4 分 08 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52775718304) | 1 分 57 秒 |
| Android arm64 | [5 分 09 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52772325095) | [1 分 38 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52775742105) | 3 分 31 秒 |

上一轮从提交 `0e558ec` 生成链接包。[校验记录](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52769699531)在提交 `0505a46` 上经临时仓库复核。故意改动 SHA-256 最后一位时，标签不变，验证仍在解包前拒绝该包。`auto` 随后尝试 Actions，`hub` 直接报告失败。下表保留上一轮的计时数据。

| 平台 | 从固定基线重编适配代码 | 跨提交复用链接包 | 链接包字节数 |
| --- | --- | --- | ---: |
| Windows x64 | [6 分 54 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52767722647) | [2 分 11 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52769762559) | 277,407,907 |
| Linux x64 | [9 分 14 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52767704867) | [3 分 50 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52769725252) | 168,162,023 |
| Android arm64 | [4 分 50 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52767753644) | [1 分 43 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52769741527) | 185,859,568 |

开发包 `240c1e2` 新增了两个适配对象。[三端回环仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52764677492)已用这次生成的实际链接输入验证推送和拉取。[Windows 跨提交重链](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52764705118)从 `52762350212` 复用 19 个适配对象，检查程序和 GUI 的链接映射均包含新增的 Cookie 读取及 WebSocket 握手代码。

2026-12-30，提交 `5873cf1` 在 GitHub Actions 上先恢复固定基线并编译适配代码，再由同一平台的另一次构建按指纹复用。下表各测一次，计时从第一个实际作业开始到最后一个实际作业结束，包含应用重链和平台检查，未计入单独派发的应用回归。

| 平台 | 生成缓存的运行号与用时 | 命中缓存的运行号与用时 | 省去的工作 |
| --- | --- | --- | --- |
| Windows x64 | [52755578427](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755578427) · 6 分 29 秒 | [52756781749](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52756781749) · 2 分 09 秒 | 获取上游源码及编译 17 个适配对象、管道检查和 V8 内存对象 |
| Linux x64 | [52755618708](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755618708) · 7 分 55 秒 | [52757072275](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52757072275) · 4 分 11 秒 | 解开源码树并编译 56 个文件 |
| Android arm64 | [52755599095](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755599095) · 3 分 22 秒 | [52756310730](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52756310730) · 1 分 26 秒 | 解开源码树并编译 66 个文件 |

三端均通过强制重编验证（[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52754656134)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52754702532)、[Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52754675767)）。[基线归档](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52755028733)预计于北京时间 2027-01-29 21:00 前后过期。[回环仓库](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52757449239)已验证 84 份基线 ZIP 和表中三份实际链接归档的推送、按摘要拉取和逐文件比对，并拒绝错误平台、重复、过期和摘要不匹配的输入。Windows 客户端另在独立的 OCI 目录读写清单。以上时间来自 Actions 归档，Docker Hub 私有仓库的登录和推拉尚待验证。

命中后生成的程序继续接受应用测试。Windows 通过[窗口、进程恢复和公网访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52757346320)及[嵌入页跨标签更新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52757366019)。Linux 通过[网页、附件、模块和 Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52757928655)及[存储分区](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52757944960)。Android 14 模拟器通过[浏览、配置、生命周期和输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52756642547)及[嵌入页跨标签更新](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52756664475)。[Windows 跨提交验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52757924284)在只修改归档工具和测试的 `7aec492` 上继续复用 `5873cf1` 的链接输入。

### 在 GitHub Actions 从头构建 Windows x64

1. 在 `main` 运行 `Source dependencies` 和 `ICU source data`，分别记下运行页面 URL 末尾的数字。前者提供从源码编译的 YY-Thunks，后者提供 ICU 数据。`full` 是默认完整配置。`compact` 保留英文、中文和香港繁体数字规则依赖的粤语，去掉音译和字符名称数据，其他语言可能回退到默认格式。
2. 运行 `V8 snapshot from MiniBlink 132`，填写 `icu_run`，留空 `parts_run`。12 组编译完成后，生成器构建 V8 启动数据。验证程序在独立目录运行，目录中没有外置的 ICU 文件和快照。
3. 运行 `Windows x64 static network from source`。网络构建成功后运行 `MiniBlink 132 static kernel`，依次填写 `snapshot_run`、`icu_run`、`deps_run` 和 `network_run`，全量构建时留空 `kernel_run`。V8 和内核必须使用同一份 ICU 数据。此前使用内置网络库的分片不能混入新构建。运行产物到期后请重新构建。
4. 核对 `link` 日志。离线测试通过 `mbLoadHtmlWithBaseUrl` 载入 HTML，脚本读出 DOM 中的 7 并乘以 6。程序必须收到 `Blink-42` 标题并正常退出。此测试不访问外部网站，也不能说明线上浏览安全。
5. GUI 单独编译并自检。超过 20 MiB 时使用校验过 SHA-256 的 UPX 5.3.1 压缩，并在新目录中再次运行 GUI。UPX 只作为构建工具。只有两次运行和压缩完整性检查都通过时才上传短期构建产物。

如需单独修复某个内核分片，可用 `kernel_run` 指定原运行、`repair` 指定 0 到 19 之间的分片号。留空 `repaired_run` 重新编译该分片，填写该字段则从指定的内核工作流取已修复的分片。更改公共头文件、依赖版本或全局宏后应更新缓存版本，重新运行所有分片。链接阶段会检查视图所在分片的默认权限修订标记，并核对全部 20 个分片的网络输入摘要。复用分片时请使用原来的 `network_run`。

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
- Windows 的旧构建使用 132 随附的 curl 8.5.0-DEV 和 OpenSSL 3.0.13+quic。新的 `ci/kernel.py` 排除这两套旧实现，`ci/windows_kernel_network.py` 替换 curl 头文件，并让 OpenSSL 管理摘要与加解密上下文。Blink 保留其 C++ 兼容头。网页与 WebDAV 使用同一组网络静态库。默认请求 Windows 系统根证书，显式指定 `MMB_CA_FILE` 时读取该文件。证书链与主机名检查保持开启。
- 132 的 V8 快照、嵌入机器码和 ICU 数据藏在 C++ 或汇编文件中。引擎验证排除这些文件。V8 构建仍使用仓库中可审阅的 Torque 生成 C++ 和头文件。ICU 采用标准 71.1 资源集，体积及内容与上游裁剪版有差异。
- 目标是从源码构建应用依赖。系统编译器、操作系统 SDK 和 Windows 系统 API 仍然需要。Windows GUI 和 Android 应用仍要调用对应平台的系统库。

后续能力和验收条件见 [features.md](features.md)。

## 网页存储

网站可以用 `localStorage` 保存草稿、主题等数据。刷新或重开同一网站时可以读回。`sessionStorage` 只在当前标签的页面会话内保留，刷新后仍在。新建标签、重启应用或在 Android 手动休眠后重新访问，都会开始新的会话。两者都不属于书签配置，导出或 WebDAV 同步不会复制它们。网页数据保存在本机，未加密。开发包仍只适合访问可信的测试页面。

| 平台 | 网页数据位置 | 使用注意 |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\MyMiniBrowser\LocalStorage` | 从 `35b598b` 开始按当前用户存放。旧版程序目录下的 `LocalStorage` 不会自动导入或删除 |
| Linux | `--config` 指定的配置文件同级 `LocalStorage/` | 要分开存放两套网站数据，请使用不同的配置目录。每次调用的标签会话独立 |
| Android | 应用私有文件目录 | 卸载会丢失网站数据，导出书签无法备份网页草稿。开发签名按次变化 |

### 网站数据未保存

**看到“网站数据未保存”时，请保留当前标签，先复制重要内容。** 检查设备剩余空间和目录权限，关闭可能占用网站数据文件的其他程序。恢复写入条件后，Windows 打开“书签与设置”并选择“重试保存网站数据”，Android 打开“菜单”并点“重试保存”。无需刷新或再次编辑网页。

从菜单重试时只处理当前标签进程里仍待写入的 `localStorage` 修改，包括嵌入页面的修改。重试后仍有数据未写入时，标题会显示“网站数据未保存，重试失败”，仍有效的存储区会保留待写内容，供再次尝试。全部补写完成后，未保存提示和重试入口消失。重试无法恢复已经关闭的页面，也不能补回脚本因超出配额而未能写入的内容。

关闭当前标签时，Windows 和 Android 会检查该页有没有未写入的修改。退出浏览器时还会检查后台标签，并显示受影响的标签数。点“取消”可继续编辑，点“重试保存”会保留页面，向受影响的标签分别发出保存请求。待各页提示消失后再关闭。选择“仍然关闭”或“仍然退出”可能丢失修改。如果确认期间另一个标签也出现写入失败，浏览器会保留页面，请重新确认。

**刷新、前进后退、回主页或打开另一个网址前，也会检查当前标签。** 地址栏、书签和最近访问共用这项检查。Android 的系统返回键在执行网页后退时同样生效。选择“重试保存”后会留在原页，即使保存成功也不会自动跳转。确认已保存后，再执行一次原来的操作。直接选“仍然刷新”等继续按钮可能丢失草稿。

打开提示后，如果页面切换了历史记录，原来的决定就不再生效。浏览器会保留当前页面，等你重新操作。只有页面进程已报告且还能重试的 `localStorage` 修改才会触发确认。“曾有网站数据未保存”是历史提示。普通表单、网页里的链接和脚本发起的跳转不受这项保护。系统回收进程或断电仍可能丢失内容。

在 Windows 桌面兼容性或 Android 模拟器工作流选择 `suite=navguard` 可复测。[旧 Windows 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52800943100)和[旧 Android 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52800945492)在出现未保存提示后点击刷新，都直接向[测试网页](tests/storage_limits.py)发出了第二次文档请求。[新版 Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802004254) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52802057391)在取消、页面变更使旧确认失效和原页重试时都没有重新请求文档。明确选择“仍然后退”后，页内历史回到上一项。解除写入限制后从原页重试，重启后读到了新草稿。

[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52803160710) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52803162575)还验证了一个容易忽略的情况。刷新确认框打开时，网页脚本先后退再前进，回到相同网址和同一条历史记录。此时点击“仍然刷新”，浏览器会忽略这次已经过期的确认，没有发出新的文档请求。

在桌面兼容性工作流中选择 Windows，或使用 Android 模拟器工作流，两者均选择 `suite=closeguard`，可用[回环网页](tests/storage_limits.py)复测。[旧 Windows 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52789972386)和[旧 Android 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52789954865)在显示未保存提示后仍可直接关闭标签。[新版 Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52792838335) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52791039343) 验证了取消、写入条件未恢复时重试、后台页阻止退出，以及确认期间新增待保存标签。恢复写入后一并重试，重启时读回两页各自的修改。再次阻止写入并明确放弃，重开仍能读到此前保存的内容。

- Windows 在窗口和标签标题中显示提示。Android 在页面标题和标签列表中显示，并将有待保存数据的页面排除在“释放内存”之外。每个页面进程分别统计失败的存储区，所有待写入更改都提交成功后，当前未保存提示才会消失。
- [存储区](ci/site-data.inc)在销毁时会再尝试提交。若仍失败，数据可能丢失，仍在运行的本标签进程会显示“曾有网站数据未保存”。关闭标签、强制退出或系统结束进程后无法依靠该提示恢复内容。
- Linux 在网页进程结束前检查保存状态。若仍有失败，在标准错误输出一条带时间戳的 `[mmb] Warning: website data not saved`。已提取的标题或正文仍写入标准输出。导航和提取成功时退出码仍为 0。需要确认持久化的脚本应另行检查警告并重新读回。

网页主动写入超出配额时，Blink 会立即抛出 `QuotaExceededError`，被拒绝的修改不会覆盖已有值。每个存储区的配额为 10 MiB，键和值的每个 UTF-16 码元计 2 字节，文件头和长度字段单独占用磁盘空间。配额内的写入可以先在内存中读到，稍后替换文件时仍可能因空间不足或锁冲突失败。提示只针对 `localStorage` 文件提交，不涵盖普通表单、Cookie 或远程服务器的保存结果。

在桌面兼容性和 Android 模拟器工作流中选择 `suite=limits`，用[回环网页](tests/storage_limits.py)测试配额边界、重启读回和失败后恢复。[旧 Linux 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52730399984)在写满时只输出内核日志，[旧 Windows 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52730413963)和[旧 Android 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52730430039)在提交失败期间均没有界面提示。

`55548b6` 的三个开发包都通过了相同的配额测试。填满 10 MiB 后，增加一个 UTF-16 码元的写入被拒绝，等长替换成功。重开页面进程后，脚本逐字核对原值，缩小一项后又能使用释放的空间。

| 平台 | 如何使文件提交失败 | 实测结果 |
| --- | --- | --- |
| [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52737003476) | 在隔离的 64 MiB 临时文件系统内只留 3 MiB，写入超过 6 MiB 的文件 | 普通模式和重定向的 `-d -color` 各报告一次纯文本警告。旧文件逐字节不变，没有残留临时文件。释放空间后重新写入，新进程读回完整内容 |
| [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52738029839) | 测试进程持有文件锁，直到浏览器放弃本次提交 | 窗口提示未保存，旧文件保留。释放锁后在原页写入另一项，提示消失。重启后读到两次修改 |
| [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52736583434) | 在一次性模拟器上暂时取消测试应用锁文件的写权限，再恢复原权限 | 普通 APK 的标题和标签列表均有提示。此时唯一的后台页无法休眠，重试成功后恢复“释放内存”选项。退出重开后读到两次修改 |

[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52738029839) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52736583434)还验证了同一标签内两个存储区同时写入失败的情况。主页面和嵌入页使用同一回环地址的不同端口，各自向同名键写入不同值。主页面先补写成功时，提示仍在。嵌入页也补写成功后，提示消失。重启后两边都读到了各自的两次修改。这个场景只涉及同站的两个来源，跨站分区仍待验证。

[Linux 并发测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52737003476)让两个 CLI 进程读到相同的旧值，再各用不同的键占满剩余配额。两边脚本都能立即读到自己的新值。只有一个进程成功保存，另一个报告一次警告。新进程读回原值和成功保存的键，确认总量恰好达到配额。缩小原值并重新写入另一项后，再次启动能读到两项修改。

[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52738029839) 和 [Android 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52736583434)还在主页面和嵌入页停止编辑后测试了菜单重试。在文件仍不可写时重试，界面提示失败。恢复写入条件后，再次操作同一个菜单，提示消失，页面进程保持不变。重启后两页各自读回了新旧内容。

在 Windows 桌面兼容性和 Android 模拟器工作流中选择 `suite=contention`，用[三个同源标签](tests/storage_contention.py)验证并发写入。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52737096234) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52736561750)都通过了测试。两个标签同时写入不同键，各自尝试用完最后六个 UTF-16 码元。第三个标签读到其中一项，只有未能保存的标签显示警告。已保存的标签释放空间后，另一标签收到更新并自动补写，无需再次编辑。两页收到对方的存储事件，重启后两项修改均可读回。

Windows 桌面兼容性工作流另可选择 `suite=diskfull`。[Windows 实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52795658358)在 128 MiB 的[一次性 NTFS 虚拟盘](tests/windows_diskfull.ps1)上只留 4,034,560 字节，尝试用 6,291,476 字节的新文件替换旧稿。首次保存和从退出对话框重试都失败，旧文件逐字节不变，目录没有残留临时文件。释放空间后原页面补写成功，重新启动再读回全部内容。

[挂载时的设备权限](https://learn.microsoft.com/windows-server/administration/windows-commands/attach-vdisk)与 NTFS 文件权限分别生效。测试卷只向系统、管理员和当前登录会话开放。测试在预留空间前先用[浏览器页面启动器](tests/windows_volume.cpp)在普通目录和挂载目录分别验证锁定、写入、改名和删除。测试不会更改浏览器的权限。

Android 模拟器工作流也可选择 `suite=diskfull`。[Android 14 实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52798093298)使用上表的普通开发 APK。首次保存和在退出对话框中重试前分别剩余 4,128,768 和 4,194,304 字节。写入 6,291,476 字节均失败，30 字节旧稿的 SHA-256 保持不变，没有残留临时文件。释放空间后，原页面重试成功。重启应用后，[测试网页](tests/storage_limits.py)读回了完整内容，磁盘文件的长度和摘要也与预期一致。

[测试工具](tests/android_reserve.c)只在 Actions 的一次性 Android 14 模拟器中使用。系统可能在打开对话框时回收缓存，因此[测试](tests/android_diskfull.py)在点击重试前复查一次可用空间。预留空间由已取消目录链接的临时文件占用，关闭、断开连接或达到 75 秒上限时释放。真机空间不足、断电及长时间并发编辑仍待验证。

### 网站阅读偏好

如果网站用第一方 Cookie 记住字号或主题，网页脚本和 HTTP 响应需要能够更新同一条记录。旧版在脚本写入时总会给主机名补一个点，记录的范围与服务器写入的不同。切换主题时，同一个请求会同时带上旧值和新值。清除两项偏好后，服务器仍收到三项。

从 `ac91564` 起，[适配代码](ci/cookie-adapter.inc)使用内核已有的 `CanonicalCookie` 解析属性，保留只适用于当前主机的标记及路径。根据 [RFC 6265](https://www.rfc-editor.org/rfc/rfc6265#section-5.2.2)，`Max-Age=0` 应立即过期。传给 [curl](https://github.com/curl/curl/blob/e84766b621302deca6061aa5687a24e73bfaabbe/lib/cookie.c) 时使用已经过去的非零时间，避免零被当成会话期记录。

[回环阅读页](tests/preferences.py)使用虚构偏好，在脚本与真实 HTTP 请求两端检查。前三次操作为打开、选择字号、切换主题，随后依次清除主题和字号。服务器接收的偏好数量从旧版的 `0、2、3、4、3` 变为 `0、2、2、1、0`。

| 平台 | 旧包复现 | 修正后同一用例 |
| --- | --- | --- |
| Windows | [2b6c6dc](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52656147171) | [ac91564](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52657841251) |
| Linux | [2b6c6dc](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52656137479) | [ac91564](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52657497370) |
| Android 14 模拟器 | [1ef2ec6](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52656158743) | [ac91564](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52657374618) |

在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52657949994)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52657940242) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52657958735) 上，`suite=preferences` 还验证了连续翻页。书籍页选择字号并打开章节，章节能读到字号和主题。恢复默认后，下一章不再携带这两项设置。三端各核对了九次请求，覆盖默认路径、含等号的值以及 `Max-Age` 与 `Expires` 同时出现时的优先级。

### 跨站嵌入和 Cookie

打开一个网站时，浏览器可以用它的普通 Cookie 恢复字号和主题。另一个网站把它嵌进页面时，嵌入页不能读取或改写这些偏好。A 嵌入 B、B 再嵌入 A 时，内层 A 也要受到限制。判断同站时会比较协议和可注册域名，端口不同仍可能同站。Fetch 的 `same-origin` 还要求端口等来源信息一致，`omit` 不读取或保存这些记录，`include` 仍要遵守站点限制。

[适配脚本](ci/cookie_adapter.py)让子框架导航继承父文档的站点上下文，使用 Blink 对整条祖先链的判断。网页脚本、Cookie Store 访问和 WebSocket 握手按同样的站点规则检查。[HTTP 传输](ci/cookie-transfer.inc)为每个任务设置独立的临时 Cookie 库，逐次核对实际目标，再从本机记录中复制符合条件的条目。子资源经过跨站重定向后，即使再回到初始站点，这一次请求也不恢复 Cookie。新的独立访问重新判断。

这会影响依赖第三方 Cookie 的嵌入式登录和个性化组件。当前不保存带有 `Partitioned` 的记录，以免把它们当作普通 Cookie 跨站使用。[网页存储分区](#跨站嵌入页存储分区)独立生效。顶层导航的发送规则见下节。

[回归页面](tests/cookie_context.py)在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763576361)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763579391) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52763112618)各核对 35 次请求。两个回环站点各写入一项可见偏好和一项 `HttpOnly` 偏好，脚本只能看见前者。同站握手带两项，跨站握手不带。网页和子资源的跨站写入未改变重启后读回的值。同站跨端口使用 `include` 时携带两项，使用 `same-origin` 时均不携带。Linux 另用隔离 DNS 和临时证书访问六次，验证 HTTPS 主站与子域共享安全偏好，从 HTTP 页面嵌入 HTTPS 时不共享，并检查带 `Partitioned` 的脚本和响应写入均未进入普通记录。

### 顶层导航和 SameSite

地址栏直接打开网站时，可以带上该站点符合域名、路径和协议要求的偏好。从网页点击链接或提交表单时，浏览器会比较发起页和目标站点的协议与可注册域名。即使网页不发送 `Referer`，也能作出判断。

| 记录的 SameSite 属性 | 同站访问 | 跨站 GET 链接 | 跨站 POST 表单 |
| --- | --- | --- | --- |
| `Strict` | 发送 | 不发送 | 不发送 |
| `Lax` 或未指定 | 发送 | 发送 | 不发送 |
| `None; Secure` | 仅 HTTPS | 仅 HTTPS | 仅 HTTPS |

未指定属性时按 Lax 处理，不为刚写入的记录提供短时 POST 例外。缺少 `Secure` 的 `None` 写入会被拒绝。表格仅适用于顶层导航，跨站嵌入页仍不能使用普通 Cookie。重定向时逐跳检查实际请求方法。跨站 POST 经 303 转为 GET 后可发送 Lax，307 保留 POST 时不可发送。一次重定向途中跨站又回到原站，Strict 要等下一次独立的同站访问才能发送。

[本机文件](core/cookie_store.inc)使用 `MMBC2` 保存每条记录的策略。旧的 `MMBC1` 没有这项信息，正常同步时保留仍有效的偏好并按 Strict 迁移。单独清理旧文件中的一个范围时保留其余记录的原格式。文件没有加密，不建议用开发包处理敏感信息。

[导航测试](tests/cookie_navigation.py)使用虚构的阅读偏好，逐次核对方法、表单内容、服务器收到的记录以及页面脚本能读取的内容。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780665304)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780844250) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780426465) 各验证 25 次请求，包括只改策略、保持值和到期时刻不变，再重启检查。Linux 另用隔离 DNS 和临时证书验证 25 次跨协议和 HTTPS 子域请求。

### 刷新、前进后退与重新访问

从其他网站点链接进入阅读页后，Windows 和 Android 的刷新按钮会保留这次访问的跨站判定。连续刷新，或先经其他网站跳转再回到原站，测试页的刷新请求也只带那一项 Lax 偏好。页面自己调用 `location.reload()` 时按当前文档判断。在地址栏重新输入同一地址，会开始一次独立访问。

[阅读页测试](tests/cookie_history.py)设置两项持久偏好和一项会话偏好。旧版 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52778773626) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52778787116) 在首次刷新、重复刷新和跳转后刷新时都多发了两项 Strict 偏好。修复后的 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780647021) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780405105) 各通过 19 次请求，包含前进、后退和手动重新访问。Windows 页面进程退出、Android 后台标签休眠后，再打开只读到两项持久偏好。

[Linux CLI](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52780836723) 没有刷新按钮。三个独立进程共验证 9 次请求，覆盖跨站链接、302 往返后的脚本刷新和重新打开。

### 网页文件上传

网页可以用 `File` 或 `Blob` 组合二进制数据，通过 Fetch 单独发送文件，也可以把文件和文字放进同一份 `FormData` 或 HTML 表单。这里验证的是网页在内存里生成的文件。从设备选取文件的操作见[系统文件选择](#从系统选择文件上传)。

[旧版的调试记录](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52821808458)显示，多文件控件查询计数文本时触发了上游未实现分支。[先发送表单的复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52822092261)还发现，空文件在传输中被当作正文结束，后续字段没有送达。现在[控件提示](ci/view_defaults.py)覆盖单选、多选必填提示和多文件计数，[上传流](ci/form_upload.py)会保留空文件的表单头，跳过空数据块，按需从头重发。

[上传测试](tests/uploads.py)使用真实 HTTP 服务。先核对一份带切片、零字节和 `0xff` 的 65,539 字节文件，再解析包含中文备注、二进制文件、空文本文件和末尾字段的 66,072 字节表单。脚本给多文件控件赋值前也会检查单选、多选的必填提示。表单提交遇到 307 后，服务端逐字节比较跳转前后的正文，并核对包含分隔符的完整 `Content-Type`。

首轮在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824002617) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52823569162)上，取消回执页请求的刷新后，服务端共收到 5 次请求。再次刷新并明确选择“重新提交”后，服务端才收到第 6 次请求，正文与首次提交一致。[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52823972762) 保留首次回执 `Uploaded-1`，只收到 5 次请求。

扩展后的 `suite=uploads` 还单独发送一个空文件，让 Fetch 的表单依次经过 308 和 307，再逐字节核对两次跳转后的正文。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52825552022) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52825581681)各核对 11 次请求。测试离开回执页后按两次后退，第一次取消，仍停在当前页。第二次确认后，服务端才收到与首次提交相同的正文。[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52825566237) 只收到 8 次请求，标准输出保留 `Uploaded-1`。

### 从系统选择文件上传

Windows 在系统对话框标题中显示请求文件的网站，Android 先显示该网站，点“选择文件”后进入系统文档界面。只有顶层 HTTP(S) 网页可以提出请求。请核对网站，仅选择允许它读取的文件。选择完成后网页即可读取内容，部分网站会立即上传。一次最多选择 16 个普通文件，合计上限 16 MiB，暂不支持目录。

[Windows 宿主](windows/upload.inc)和 [Android 宿主](android/UploadSelection.java)读取所选内容，把文件名和字节装入[有长度限制的数据包](core/picked_files.hpp)。[页面进程](ci/file-picker.inc)按请求编号核对原文档、文件控件和选择模式，再构造内存文件。传递中不包含系统路径或 Android 文档 URI。Linux 命令行不弹出选择器。

取消或超限会保留控件上次选中的文件。要更换文件，请重新选择，提交前请再核对文件名。此版本不会按页面的 `accept` 提示筛选文件，不会调用相机，也不会把原文件的修改时间传给网页。

Windows 在系统选择器关闭后由后台线程读取文件。约 0.3 秒后仍未读完，标题栏会显示“正在读取文件”，点标签栏旁的“取消读取”可放弃本次选择。切换标签、最小化、导航或关闭页面也会取消读取。超过 30 秒仍未完成会提示超时。正在使用的设备可能延迟响应取消请求，看到“上次文件读取尚未结束”时请稍后重试。网页收到文件后就可以自行发送，“取消读取”无法撤回已交给网页的文件。

Android 从安装版本 6 起在系统选择器返回后单独读取文件。约 0.3 秒后仍在读取时，可点网页上方的“取消读取”。旋转屏幕保留当前操作，切换标签、应用完全转入后台、导航或关闭原页面会放弃读取。超过 30 秒仍未完成会提示超时。此时间从开始读取算起，不含在选择器里找文件的时间。若文档服务没有立即响应取消，请等上一次读取结束再重试。

[版本 6 的慢速文档测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52841151738)发现，用户在打开文件时取消，网页会保留原选择，但 Android 14 的系统文档服务未收到取消信号。这个问题只影响尚未完成的打开操作，服务返回前会占用唯一的上传读取线程。

安装版本 7 直接向原文档服务发起[带取消信号的只读请求](android/UploadSelection.java)。[模拟器复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842452944)确认文档服务在打开期间收到了取消。管道停顿时可以打开“菜单 → 网站数据”，手动取消后能再次选择。另一轮停顿期间先横屏再回竖屏，服务记录到读取端在 30.175 秒后关闭。切换标签、回到桌面和导航到新页面也会关闭读取端。测试只覆盖支持取消的文档服务，其他服务可能在取消后继续工作。

安装版本 9 只向上传读取服务转交读权限，只向附件保存操作转交写权限。[授权管理](android/Browser.java)在等待服务接手超过 10 秒时放弃交接，服务收到请求 90 秒后也会尝试释放授权。上传仍按 30 秒超时处理。系统可能延迟调度，已经打开的流还要由读取方关闭。网页已收到的副本无法撤回。页面服务与主窗口仍共用 Android UID，临时授权生效时没有按页面隔离。

复现时，在 [Android 模拟器工作流](.github/workflows/android-ui.yml) 选 `suite=documents`，使用构建 `53003809479`，关闭 `public_sites`。[测试程序](tests/android_documents.py)通过系统选择器打开[单独安装的文档服务](ci/documents/TestDocuments.java)生成的文件。文档提供方检查本次授权从生效到释放，测试程序还核对浏览器的系统授权列表。已知长度的短文件和主动报告错误的管道都应被拒绝，原控件保留此前的文件。服务器只收到未提供长度的 16 MiB 文件和新页面重选的 65,539 字节，均逐字节相符。

增加用于配置导入的第七份样本后，[首次测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52998265861)停在文件选择器，首屏只显示六个文件。[复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52999516090)用相同的版本 24 开发包，脚本确认目录后滚动找到 `slow.bin`。两次上传内容正确，十次读取授权均已释放。等待超时的管道在 29,898 毫秒后关闭。

[Windows 运行记录](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52837880208)使用[文件锁测试](tests/upload_reads.py)锁住第三个 256 KiB 数据块中的一个字节。解锁后服务器逐字节核对了 16,777,216 字节。保持锁时，取消、切换标签和等待超时都保留原文件。读取期间切换文档后，服务端只收到新页面重新选择的 65,539 字节。最后保持文件锁并正常退出。该验证使用运行器上的 NTFS 文件，尚未覆盖网络共享和失去响应的设备驱动。

[Windows 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52838292513)和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52838104592)共用[同一个测试服务](tests/upload_reads.py)。Android 在系统选择器中旋转至横屏，选取 16 MiB 的文件，恢复竖屏后重新选择 65,539 字节的文件。服务器逐字节核对了两次上传。

在 [Windows 兼容性工作流](.github/workflows/compatibility.yml) 选择 `platform=windows`，或在 [Android 模拟器工作流](.github/workflows/android-ui.yml) 关闭 `public_sites`。两者都选择 `suite=picker` 并填写对应平台的开发包构建号。Windows 请使用 `52837428129` 或更新的构建，早期版本没有取消读取按钮。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52834433300) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52834345798)各用系统选择器完成 8 次交互。[回环服务器](tests/file_picker.py)逐字节核对 6 次表单正文，包括 65,539 字节的 `读本.bin`、取消和超限后继续使用原文件，以及同时选取零字节文件。测试还核对了事件顺序和网页可见的文件名。

没有用户手势时，脚本不能打开选择器。选择期间若网页替换文件控件或跳转到新文档，原选择失效，两种情况下都要重新选择。两端均验证新控件和新文档能正常上传。[数据格式边界测试](tests/picked_files.cpp)还在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52834433300) 和 [ARM64](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52831526792) 验证了恰好 16 个文件、合计 16 MiB 的数据可读，拒绝截断、名称异常和超出限制的数据。

### 重新提交表单

刷新订单回执、通过前进或后退回到表单结果时，浏览器可能需要重新发送原来的 POST。Windows 和 Android 会在原生对话框中显示目标网站。选择“取消”会保留当前页面，选择“重新提交”可能再次下单或发布。若只想查看结果，请先取消，再从网站的订单列表或记录页查看。

[页面进程](ci/form-navigation.inc)把请求正文保留在内存中，界面只接收请求编号和网站来源。离开原页面、更换待确认请求或移除对应框架后，先前的确认失效。本项目处理 301、302、303 时会把 POST 转成 GET，刷新结果页无需重提。307 和 308 保留 POST 正文，刷新时仍需确认。此处理适用于顶层页面的历史导航和刷新，也适用于嵌入框架回执页的刷新；无法阻止网站自行发起新的提交或脚本请求。

[回环测试](tests/form_history.py)逐次核对请求方法、表单正文、偏好和页面地址。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52814756496) 与 [Android 模拟器的首轮修复验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52812397760)覆盖取消、重提、前进后退、重定向及跨站表单。[Linux CLI](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52813014126) 在回执脚本请求刷新时只提交一次，标准输出仍为第一次的页面标题，标准错误提示 `Form resubmission skipped in non-interactive mode`。

扩展后的 `suite=formhistory` 在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817624441) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817857270)各核对 42 次页面请求。测试让订单回执在确认框打开后跳转。新文档执行脚本并报告加载完成后，测试再点击原来的“重新提交”。服务器只收到一次对原地址的 POST，新页面的首次访问和刷新均为 GET。[Linux CLI](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817873805) 也通过五种重定向检查，只有保留 POST 的 307 和 308 在脚本刷新时提示已跳过重提。

`suite=frameforms` 使用[同一回环测试](tests/frame_forms.py)让同站和跨站子框架自动提交含中文字段的 POST，再由父页面请求刷新回执。Windows 和 Android 取消时仍显示第一次回执且服务器不收到第二次 POST；明确重提时服务器收到正文完全相同的第二次 POST；确认框打开后移除框架，再点击旧确认不会产生请求。[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53096934751)、[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53097616230)和 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53099073007)均已通过。Linux 没有交互确认界面，因此保留第一次回执并记录跳过重提。

[Windows 首轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817234075)和 [Android 首轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52817218049)在等待新页面时超时。测试页原来使用一次跨越刷新的 Fetch 等待通知，后来改为定时检查。新旧测试使用相同的程序，均要求收到新页面的回执后才能点击旧确认框。

### 保存和清除持久 Cookie

网站可以给主题、字号等偏好指定有效期。当前版本只把仍然有效的持久 Cookie 保存到本机。没有有效期的会话 Cookie 只属于当前页面进程，关闭标签或进程结束后即丢失。多个进程在读取、发送或更新 Cookie 时同步持久记录。打开网页后已经显示的内容不会自动刷新。

**只清除一组记录**时，先看列表中的范围和有效条数。列表不显示 Cookie 的名称、路径和值。以下三组可以分别删除，即使它们的 Cookie 同名。

| 列表中的范围 | 选中后清除的记录 |
| --- | --- |
| `example.org` | 仅限主机 `example.org` 的记录 |
| `.example.org` | 设置为适用于 `example.org` 及其子域的记录 |
| `news.example.org` | 仅限主机 `news.example.org` 的记录 |

选择一组会清除该组所有路径的持久 Cookie。比如只清除 `news.example.org`，访问它时仍可能用到 `.example.org` 的记录。不要把“含子域”理解成递归删除各个子域自己的记录。Cookie 范围不按端口拆分。

- Windows 使用 `%LOCALAPPDATA%\MyMiniBrowser\LocalStorage`。打开“书签与设置 → 网站数据 → 查看持久 Cookie”，选中一行，点“清除所选…”并确认。
- Android 使用应用私有文件目录。打开“菜单 → 网站数据 → 持久 Cookie”，点一行后确认。
- Linux 使用配置文件同级的 `LocalStorage`。不同配置文件若在同一目录，网站数据也会共用。先列出范围，再复制第一列的完整文本，包括可能存在的前导点。不存在的范围会报错，不能传网址或通配符。每次只能执行一个网站数据操作，可搭配配置路径和诊断选项。

```sh
./mmb --config ./settings.mmb --cookie-scopes
./mmb --config ./settings.mmb --clear-cookie-scope news.example.org
```

**清除所有网站的持久 Cookie** 会影响当前配置目录内的全部范围。Windows 点“清除全部持久 Cookie…”，Android 在持久 Cookie 列表点“全部清除…”，两端都需再次确认。以下 Linux 命令会立即清除。

```sh
./mmb --config ./settings.mmb --clear-persistent-cookies
```

清理后可能需要重新登录。两种操作都会保留页面进程中的会话 Cookie、网页本地存储、书签和主页。打开的网站可以再次写入数据。下方逐站清理功能只处理 `localStorage`。

[共享存储实现](core/cookie_store.inc)在 `.mmb-cookies.lock` 保护下读取最新文件，按主机范围、路径和名称合并各页面的改动，再原子替换 `persistent.cookies`。Android 由[主进程统一写入](#android-安装版本-10-的持久-cookie)。文件使用明文，最大 256 KiB。目录不可用、锁超时、格式异常或内容超限时，修改可能只保留在内存中。旧版程序目录的 `cookies.dat` 不自动导入或删除。Cookie 不进入配置导出和 WebDAV 同步。尚未验证第三方分区和登录流程，请只使用可信测试网页。

[跨进程回归](tests/preference_profile.py)用临时目录和回环网站检查主题和字号。测试同时检查网页脚本和服务器收到的请求，也覆盖只靠 HTTP 响应保存或删除设置的无脚本页面。

从 `46689c8` 起，Windows、Linux 和 Android 14 模拟器已用 `127.0.0.1` 与 `localhost` 保存同名偏好。清除前者后，后者能继续改写并在重启后读回。[Linux 父域与子域验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52698979810)另在隔离网络内运行 DNS 和两个 HTTP 端口。9 次访问分别核对请求和页面脚本，清除 `.mmb.test` 后，子域自己的记录仍然存在。[文件和参数检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52697074707)覆盖格式错误、锁冲突、链接、过期记录和清理范围不存在的情况。

| 平台 | `ac91564` 的表现 | 持久化与清理验证 |
| --- | --- | --- |
| Windows | [重启可读，缺少用户清理入口](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52660884802) | [25 次访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52702427248)覆盖新标签、重启、取消和确认两种清理。按范围清理后，保留的文件仍有低完整性标签和页面读写授权 |
| Linux | [重启后两项偏好均丢失](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52660873703) | [31 次访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52698979810)覆盖两个配置目录、并发写入不同键、会话覆盖、自然到期、全部清除、两主机分别清理和同名无关文件 |
| Android 14 模拟器 | [新标签收不到已保存的两项偏好](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52660896159) | [普通 APK 的 25 次访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714948845)覆盖新标签、重启、取消和确认两种清理。删除所选组后，临时偏好仍在，另一组可以更新并在重启后读回 |

### 查看或清除一个网站的本地存储

Windows 打开“书签与设置 → 网站数据”，选中一行后点“清除所选”。Android 打开“菜单 → 网站数据”，点要清理的网站。两端都会显示完整来源，确认后才会删除。列表只显示来源和文件字节数，不显示键名或草稿内容。

Linux 先用第一条命令查看列表。每行是来源、制表符和字节数。第二条命令会直接删除指定来源的数据，请把示例来源替换为列表中的完整值，不要加路径或末尾斜杠。

```sh
./mmb --config ./settings.mmb --site-data
./mmb --config ./settings.mmb --clear-site-data https://example.org
```

这两条命令不会启动网页进程、联网或修改书签配置。可搭配配置路径、诊断和颜色选项。清理命令遇到来源不存在、目录不可用或写入锁被占用时返回失败。可重新列出数据再决定是否重试。

**清除范围仅限该来源的 `localStorage`。** 协议、主机和有效端口共同决定来源。例如 `http://localhost:8080` 和 `http://localhost:8081` 分开列出。同一来源不同分区的文件合并统计、一起删除。已持久化的草稿可能因此丢失。书签、主页、缩放、`sessionStorage` 以及 Cookie、缓存等其他数据不在清理范围内。已打开的网站仍可以再次写入。

[共享文件管理](core/site_files.cpp)从旧文件名和带分区标记的新文件名中识别 HTTP(S) 来源，核对当前格式的文件头或旧格式的结束标记，不解码全部内容。请勿在 `LocalStorage` 中混放其他文件。清理使用与页面写入相同的 `.mmb-data.lock`，跳过目录、链接和未识别的文件。Windows 和 Android 清理后通知页面检查各自的文件，已删除文件对应的存储区会清空本地缓存。Windows 还会通知同一登录会话中使用同一配置目录的其他窗口。独立 CLI 进程、仍有待写内容的页面和并发重新写入的页面没有实时清空保证。多个分区文件逐个删除，遇到 I/O 错误时可能只完成一部分。

[Linux 实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622227259)用两个 HTTP 端口和两个配置目录写入草稿，删除其中一份。随后各自重开网页，只有指定来源和目录读到空存储，另一端口、另一目录和书签均保留。[压缩前后回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52621727370)还核对了锁冲突、同一来源的多个文件、旧格式、符号链接及无关文件。

[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52625153234)和 [Android 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622380493)先取消清理再确认。两个打开的同源标签都收到了清空事件，各自的 `sessionStorage` 标记仍在。退出重开后目标来源为空，另一端口的草稿仍可读。Windows 还验证了名称符合存储规则的目录和无关文件原样保留。

### 跨站嵌入页存储分区

同一个记事组件在网站甲和网站乙中打开时，各自保留独立的草稿。直接访问组件的网址又有一份独立数据。浏览器按组件的来源、顶层网站以及中间是否经过跨站页面选择 `localStorage` 和 `sessionStorage` 的存储区。只有前者可以在重启后读回。

| 打开方式 | 同一组件读取的数据 |
| --- | --- |
| 独立打开，或由同站页面直接嵌入 | 原有第一方数据 |
| 由两个不同网站分别嵌入 | 各自网站的分区，首次使用时为空 |
| 顶层网站只换端口，或从父域换成同协议的子域 | 同一分区，组件本身的来源必须保持不变 |
| 顶层网站从 HTTP 切换到 HTTPS | 不同分区 |
| 网站甲嵌入另一个网站乙，乙再嵌入甲 | 内层甲与直接访问的甲分开保存 |

升级后保留原有第一方文件，旧数据不复制到新分区。旧版写入的数据无法按当时的嵌入网站拆分。如需移除，请在“网站数据”中[按组件来源清除](#查看或清除一个网站的本地存储)。这会一起删除该来源的第一方数据和全部嵌入分区。普通网页执行 `localStorage.clear()` 只清空当前存储区。

开发包 `55548b6` 在 [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52740590686)、[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52740604173) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52740618150) 上均曾让跨站嵌入页读到独立访问时保存的值。修复后，[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52742988723)、[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52743406408) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52742008688) 的 [`suite=partitions`](tests/storage_partitions.py) 各核对了 39 次文档请求，覆盖重访、重启、逐站清理和另一来源的数据保留。两端界面还验证了正在显示的跨站嵌入页收到清空事件，标签会话值仍在。Linux 另用隔离 DNS 和临时证书核对了 8 次 HTTP 与 HTTPS 访问。

这组验证只覆盖常规网页存储。Cookie、缓存和 Storage Access API 授权后的行为仍待验证。

### 嵌入页跨标签更新

在 Windows 或 Android 的两个标签中打开同一网站。若两个页面嵌入同一来源的记事组件，其中一页保存草稿后，另一页的组件可以收到 `storage` 事件，无需刷新。Windows 上使用同一配置目录的不同窗口也能收到更新。直接打开组件或从另一网站嵌入时，草稿和事件分别隔离。`sessionStorage` 始终留在原标签。

旧包在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52745750090) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52745771788) 上都打开了四个页面，写入页却一直等不到另一页的回写。用新版开发包运行 [`suite=embeds`](tests/storage_embeds.py)，[Windows 同窗口和跨窗口](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747767796)以及 [Android 模拟器四标签](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52747282333)三组各完成 14 次文档请求。每组的两个嵌入页在收到事件后才继续下一步，共交替修改六次，覆盖新增、改写、删除和清空。测试逐次核对事件网址、存储区、新旧值和各自的会话标记，检查另外两页没有收到事件，再重启并从四个地址读回各自的数据。

[页面进程](core/site_updates.hpp)最多同时登记 64 个嵌入分区，另为顶层页面保留一个通知位置。其余分区按申请顺序等候。等待中的组件可以继续保存草稿。名额空出后，页面先登记分区，再补发最近一次写入的网址和期间是否清空过数据。其他标签据此重读自己的分区。通信中不传递草稿内容。多个文档共用一个分区时，最后一个文档离开才会释放登记。

相邻修改可能合并。名额一直占满时，其他页面可能仍须刷新。没有文档继续使用的等待分区最多保留 64 份末次通知，超过时先移除队列中最靠前的无人使用项。宿主另保留最近 64 个分区的变化，读取页登记过晚时可能错过更新。Linux CLI 每次访问单独运行，不提供跨进程实时事件。

在两个页面同时加载来自 40 个端口的[记事组件](tests/storage_burst.py)。写入页等所有组件就绪后一起保存，每个读取组件核对事件来源、键、新旧值、缓存和自身会话，再写回独立回执。重开后须读到 40 份草稿和对应的 40 份回执，原会话必须为空。两端工作流均选择 `suite=storage-burst`。

- [旧版 Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899361813)加载了两页全部组件，50 秒内仅收到 32 份回执。旧队列最多保存 32 条待发通知。[新版](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900546458)在同一窗口和不同窗口都收齐 40 份，并分别重开读回。
- Android 14 模拟器的[版本 11](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899370664)和[版本 12](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900578003)都通过此项，各核对 123 次文档请求。旧版在这次模拟器测试中没有复现丢失。
- [独立队列检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52899854370)在读取暂停期间填满 64 个分区，逆序再次写入，核对每个分区的最新网址、清空标记、顶层更新和登记释放顺序。

[72 个来源的测试](tests/storage_burst.py)让两个标签各加载 64 个组件，再加载 8 个。后 8 个先保存草稿。两页各自收齐前 64 份回应后才移除 8 个旧组件，保留等待中的组件和顶层页面。旧包在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52918024974) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52918034734) 都停在 64 份回执。等待期间已经写入的草稿没有留下待发通知。

`7eb5af5` 的 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919588339) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919406253) 都在原页面收到 72 份回执。重启后逐个检查 72 份草稿和 72 份回执，原会话均已结束。[Windows 跨窗口复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52921143271)在同一配置目录下打开两个独立窗口，也收齐并重开读回了 72 份回执。Windows 还分别验证了先访问另外 40 个来源、预先读过这 72 个分区再离开并回访的情况。以下为早期版本的对照结果。

连续导航曾耗尽实时通知名额。先访问 40 个来源，再加载 72 个新来源时，[旧版 Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52905892868) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52905618526) 都只完成 32 项，其中 24 项收到实时回执，另外 8 项只写入草稿。前一页的 40 个分区仍占用名额。现在最后一个使用该分区的文档销毁时会释放名额，回访命中缓存时会重新登记并核对磁盘内容。

[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907488849) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907228853) 都在前 64 个组件就绪后再加载其余 8 个。两端的前 64 个组件均收到实时回执，重开后读回 72 份草稿和 64 份回执，原会话为空。额外 8 个组件只验证持久化。Windows 还验证了先访问 72 个来源、离开访问另外 40 个来源、再回到原来 72 个来源的情况。

同一页移除部分组件时，`38a02eb` 曾丢失三个回执。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52910617807) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52910633213) 都停在 61 份。此时页面仍存活，原先申请失败的分区没有机会重新登记。同一分区的旧组件退出时，还可能取消新组件的登记。

[同页轮换测试](tests/storage_burst.py)保留 61 个读取组件，撤下三个占位组件。另有一个等待组件在登记前退出，两个文档共享的分区只保留新文档。[新版 Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911792822) 和 [Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911556978) 均收齐 64 份实时回执，重启后读回 64 份草稿和回执，原会话为空。写入从轮换完成后开始。这个结果不保证等待期间的每次修改都能补发。

[双线程检查](tests/storage_topics.cpp)在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52919588339) 和 [ARM64 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52918666909) 各完成 64 批共 4,096 个分区的登记、最终写入和释放。第 2 至第 64 批的写入均在取得名额前发生，登记后没有再次写入。每批还取消一个未写入的等待文档。另让一个活跃分区与 65 个写完即离开的分区排队，确认只淘汰第一个已离开分区的通知。ARM64 使用静态 NDK 测试程序。

### 网页存储的实现与历史验证

[旧版 Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52603760662) 立即退出时读不回草稿，等待 2.2 秒后保存成功，但清空后重开又出现旧值。[旧版 Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52603774087) 刷新有数据，随即打开的新标签没有。[旧版 Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52603790606) 也能复现清空后重开的错误。

[ci/site_data.py](ci/site_data.py) 在运行器的固定 MiniBlink 源码中接入 [ci/site-data.inc](ci/site-data.inc)。Blink 在脚本的微任务检查点提交一批更改，不再依赖原来的 1.5 秒计时器。每次提交在文件锁内重新读取网站数据，只合并实际改动的键，用同目录临时文件替换原文件。清空且无后续写入时删除数据文件。仍沿用内核的 10 MiB 单存储区限额。可读旧格式时，第一次成功写入才转换为带长度的 UTF-16 格式。旧版程序无法读取新格式。

Windows 和 Android 在文件提交成功后通过 [core/site_updates.hpp](core/site_updates.hpp) 传递写入页网址和清空标志。跨站嵌入页另用分区文件名的摘要登记和接收通知。宿主不传递文件路径或存储的键值。接收页在 Blink 线程核对分区和来源，重读自己的文件并按差异分发 [`storage` 事件](https://html.spec.whatwg.org/multipage/webstorage.html#the-storage-interface)。短时间内连续修改可能合并，无法保证收到每个中间值。[配额及写入失败](#网站数据未保存)另有专项验证。多页长时间并发编辑仍待验证。

### Windows 跨窗口更新

[开发包 `38a91f6`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52876887692)的[常规测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52878013784)通过了 40 次交替编辑。[首次长测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52895055665)中两个窗口都打开了测试页，但 75 秒内未观察到首个 128 次进度点。原用例没有在停顿时读取计数文件，无法确定最后写入的位置。[新增诊断](tests/windows_storage.py)保留原期限，只在超时后读取本次测试的计数文件并记录窗口标题和进程资源，避免监测程序占用正在替换的文件。[第一次复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52895589027)和[第二次复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52895994085)均完成 4,096 次交替写入，分别用时约 362 秒和 348 秒。两次第三个窗口都读回了最后的值。两页同时修改同一键后读数一致，重启后仍保留。首次停顿原因尚未确认。

同一次 Windows 登录中，打开两个使用同一配置目录的窗口。若它们访问相同协议、主机和端口的网站，一个窗口提交的 `localStorage` 更改可触发另一个窗口的 `storage` 事件。页面可以通过事件更新显示。`sessionStorage` 仍只属于原来的标签。两个窗口若同时写同一个键，以最后一次成功提交的内容为准。

[双账户测试](#windows-双账户验证)中的浏览器以 `--check-http` 启动，此模式关闭跨窗口通知。[独立检查程序](tests/windows_accounts.cpp)让两个登录会话使用相同的目录标识，各自启动两个进程运行正式的通知代码。每个会话都收到了本会话的 256 轮有序通知和回执，清空标记也一致。完整窗口的交互由下方同一账户的测试覆盖。

[常规测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52852718425)让两个窗口交替写入 40 次。[持续写入测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52852705531)把次数增加到 4,096，用时约 339 秒。两者均使用开发包 `52849929448`。每一方收到对方的 `storage` 事件后才写下一次，逐次核对来源网址、键、新旧值、当前读数和标签自己的会话标记。第三个新窗口读回了最后一次提交，会话存储为空。随后两页同时修改同一键，两个窗口和重启后的读数一致。

在[桌面兼容性工作流](.github/workflows/compatibility.yml)选择 `platform=windows`、`suite=storage-long` 和上述构建号即可复现。[采样程序](tests/windows_storage.py)只查看两个窗口宿主及其当时可见的页面进程。下表为该轮的首尾采样，使用 Windows 进程私有内存计数。另有后台标签未计入，不代表整机占用或全天运行的内存趋势。

| 进程 | 初始私有内存 / KiB | 结束私有内存 / KiB | 初始与结束句柄数 |
| --- | ---: | ---: | ---: |
| 窗口 A | 73,428 | 73,424 | 196 → 195 |
| 页面 A | 90,012 | 91,244 | 334 → 331 |
| 窗口 B | 73,392 | 73,356 | 196 → 195 |
| 页面 B | 90,012 | 91,544 | 334 → 331 |
| 合计 | 326,844 | 329,568 | 1,060 → 1,052 |

[宿主间共享内存](windows/storage_updates.hpp)保留最近 32 条通知，按来源或嵌入分区合并更新，包含写入页网址、是否清空的标记和适用的分区摘要，不传递网站数据的键和值。来源网址可能含查询参数。脚本写入和清空时，接收窗口只通知对应的同源页面或已登记该分区的页面。用户清理时另发不含网址的提示，让各页检查文件是否仍在。窗口落后时先处理仍有完整网址的记录，再让 Blink 逐个核对已加载的存储区，跳过未保存的本地修改。原通知已被覆盖时，补读事件只报告该存储区的来源根网址。系统不支持目录标识或共享内存初始化失败时，同窗口通知仍有效，其他窗口可能要重新加载页面。详见[系统接口与权限](DEPENDENCIES.md#windows-跨窗口存储通知)。

[日志溢出测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52900546458)先由浏览器写出 40 个分区文件。下一次打开时先让页面读到空值，再移回这些文件。[测试程序](tests/windows_journal.cpp)在一次持锁期间发布 40 个无关来源，由独立读者确认日志溢出。原页面未重载即收到 40 份更新，事件均使用各自的来源根网址。重启后草稿和回执完整。

[旧包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52700831515)在另一窗口成功写入后等待 25 秒，原页面仍未收到更新。新包在[首轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52702363647)、[第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52702632275)和[第三轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52702644734)中，无需刷新就能观察到写入、删除、脚本清空和通过“网站数据”清空的结果。关闭第一个窗口后，新开的窗口也能参与更新。每轮先交替写同一个键 40 次，逐次核对来源网址、新旧值和各页会话标记，再让两页读到相同值后分别写入 `a` 和 `b`。三轮最终值依次为 `a`、`b`、`a`，每轮两个窗口和重启后的读数均一致。

### 持续编辑和并发写入

用[桌面工作流](.github/workflows/compatibility.yml)选择 Windows，或用 [Android 模拟器工作流](.github/workflows/android-ui.yml)选择普通开发 APK。传入[开发包](#010-dev-开发包)的运行号，选择以下用例。

| 用例 | 工作负载 | 核对内容 |
| --- | --- | --- |
| `storage-long` | 两个 Windows 窗口或两个 Android 标签交替更新同一页码 4,096 次 | 每次都核对事件网址、键、新旧值、当前读数和会话归属。另一页收到事件后才写下一次 |
| `storage-parallel` | Android 的四个同源标签分别编辑自己的中文笔记，共 128 轮 | 每轮等四页都核对完另外三页的修改后，再放行下一轮。每次都要保留其余三份笔记 |

[Android 双页测试](tests/android_storage.py)通过模拟器的重命名事件记录实际文件替换次数，包含初始页码 0。后台页一直参与，采样时核对三个进程的身份、内存和打开的文件描述符数量。第三页先在原进程组内读回结果。随后测试强制停止应用，再启动新进程读回。读回页的会话存储均应为空。 为避免长测的输出堵塞管道，[观察程序](tests/android_cookie_store.py)在测试期间持续读取进程号。修改后重跑了[逐站清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52896004372)和[持久偏好及四页休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52896015064)，分别记录到主进程的 6 次网页存储替换和 5 次 Cookie 替换。

[四页测试](tests/android_parallel_storage.py)让四个页面打开同一地址，服务器只控制每轮开始的时机。更新必须经浏览器的 `storage` 事件送达，页面通过脚本逐项核对。测试最后强制停止应用，在全新会话验证四份笔记。两组测试都在写入完成后才停止应用，不覆盖写到一半时断电的情形。

[Android 版本 11 的双页实测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52895579351)用时约 223 秒，观察到同一主进程的 4,097 次替换。第三页和冷启动都读回 4,096，且没有带入原会话。主进程和两个页面进程合计打开的文件描述符从 303 个变为 304 个。首个采样在第二个页面进程已启动、还未打开测试地址时取得。[首次尝试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52895042409)未启用模拟器文件观察所需的权限，在访问网页前停止。补上测试准备后使用相同的普通 APK 复测。

[四个标签同写](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52895924264)用时约 14 秒。主进程写入 512 次，网页逐次核对 1,536 次来自其他页面的更新。强制停止应用再启动后，读到了四份第 128 稿笔记。以下是两组测试的合计 PSS，单位为 KiB，包含按比例计入的换出量。

| Android 14 模拟器 | 开始 | 结束 |
| --- | ---: | ---: |
| 主进程和两页 | 496,509 | 563,884 |
| 主进程和四页 | 998,630 | 1,065,217 |

双页计时包含向第二个标签输入网址和采样。四页计时从四个页面准备好开始。模拟器使用 ARM64 转译。两组的初始状态和工作量不同，这些单次读数无法说明真机的内存上限或长时间趋势。

### 复现三端网页存储测试

三端开发包使用同一份[回环测试页](tests/site_data.py)。当前版本的结果见[开发包验证表](#当前开发包的验证)。以下是早期的验证记录。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52852718425)通过跨标签和跨窗口读写、旧权限迁移及重启检查。[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52852953037)验证了立即退出、延时退出、配置隔离和并发修改。[Android 安装版本 7](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52852966998)在带 ARM64 转译的 Android 14 模拟器上验证了刷新、双向更新、删除、清空、重启和按端口保留数据。真机行为仍待确认。

可在桌面兼容性或 Android 模拟器工作流中选择 `suite=storage`，传入上方对应平台的构建号。[回环测试页](tests/site_data.py) 在 [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608038876) 验证立即退出、不同配置目录、旧数据迁移、两个进程并发更新、空键和 UTF-16 读回。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608465992) 和 [Android 普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608062701) 验证刷新、两页双向写入、跨页删除、退出后读回和清空后重开。两个页面保持打开时，脚本直接核对事件来源网址、键、新旧值和接收页当前内容。

补充回归在 [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52609363468)、[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52609379318) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52609393335) 验证了同一主机的不同端口互相读不到草稿。两端图形界面还检查了跨标签清空。第二页执行 `localStorage.clear()` 后，第一页收到的事件中 `key`、`oldValue` 和 `newValue` 均为 `null`，当时读到的存储长度为零。退出并重新打开后仍为空。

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

### 网页缩放

三端共用配置文件中的 `zoom`。例如设置为 125% 后，网页在同一窗口内能显示的宽度和高度应各为原来的 80%。旧版将同一个倍率同时用于网页布局和视觉视口，125% 实际放大到约 156%。[运行器上的源码改动](ci/view_defaults.py)只保留布局倍率，沿用内核在导航时恢复缩放的路径。

[回归测试](tests/viewport.py)用网页的 `window.visualViewport` 读取宽高，允许整数取整带来最多两个 CSS 像素的误差。下表是同一窗口下的实测值。

| 环境 | 原始 100% | 125% | 75% | 恢复 100% |
| --- | --- | --- | --- | --- |
| [Windows 读取配置后启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641871275/job/162905411355) | 1028 × 631 | 822 × 505 | 1371 × 841 | 1028 × 631 |
| [Linux CLI 压缩前后](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52640988125/job/162903283356) | 1280 × 800 | 1024 × 640 | 1707 × 1067 | 1280 × 800 |
| [Android 14 模拟器菜单](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641331309/job/162903613472) | 574 × 959 | 459 × 767 | 765 × 1279 | 574 × 959 |

Windows 和 Linux 还验证了 50% 和 300% 两个边界。Android 菜单决定布局倍率，另可[用双指临时放大当前页](#双指缩放与平移)。

[一次 Windows 启动测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52662530670)在 300% 时读到 300 × 217，正好对应旧版写死的 900 × 650 初始尺寸。从 `0109750` 起，宿主先按可用区域创建标签，页面进程再按标签的实际客户区创建网页控件。[复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52663610181)额外用 Win32 `GetClientRect` 核对每次启动的首个视口报告。1028 × 631 的客户区在 300% 时显示 343 × 210 个 CSS 像素，在 50% 时显示 2056 × 1262。

### 同步兼容性

两个独立的 Linux 配置目录已在 [Apache mod_dav_fs 验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52533841947)中通过 HTTPS 和 Basic 认证完成创建、拉取、更新、拒绝过期写入和重新拉取。Apache 在文件刚修改时可能暂时返回弱 ETag。客户端等待 1.1 秒后只重读一次，只有文件内容完全相同且取得强 ETag 时才保存可用于覆盖的版本。持续返回弱 ETag 时无法安全覆盖。自建 HTTPS 测试还覆盖了证书拒绝和读取期间内容变化。

## Linux CLI 开发入口

从 `80625d3` 起，访问网页时 `linux/worker.hpp` 使用 `/proc/self/exe` 启动同一静态程序的页面进程，需要可用的 procfs。`--page-worker` 仅供内部使用。浏览参数通过匿名 Unix 套接字传递，下载路径和 WebDAV 环境变量留在主进程。`--timeout` 从启动页面进程起计时，包含初始化和 `--wait-ms`，不包括此前的配置同步。页面进程异常退出、超时或结果不完整时，命令返回 2，不输出该页正文或保存附件。`-d` 可查看页面进程号。

[静态 CLI 构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52607456025)在压缩前后各测试一次 HTTP 传输途中终止或暂停页面进程，检查超时回收、错误日志、没有残缺文件和下次加载成功。另已通过[公开页面、动态应用、附件和 Apache 同步](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608193819)及 [WS 和 WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608208291)。

### 页面进程的文件访问

[linux/page_files.hpp](linux/page_files.hpp) 在启动引擎线程前设置 `no_new_privs` 并检测 [Landlock ABI](https://docs.kernel.org/userspace-api/landlock.html)。ABI 3 起默认启用文件限制。内核未提供该接口或版本较低时，默认向标准错误输出警告并继续。传入 `--require-landlock` 可在这种情况下拒绝加载。创建或应用规则出错时都停止加载。此开关只控制页面进程，独立的配置和同步操作仍在主进程执行。

页面可读指定的字体、证书、时区、解析器配置和少数系统状态文件。可读写范围限于配置文件同级的 `LocalStorage/` 目录，内核创建的共享文件也在这里打开并随即解除目录关联。请为浏览器使用独立配置目录，不要将用户文档放入网页存储，也不要把包含私有文件的目录指定为 `MMB_FONT_DIR` 或 `SSL_CERT_DIR`。文件规则不能覆盖所有元数据操作或已打开的描述符。

[临时目录检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52595582627/job/162747945620)在 ABI 8 上验证实际打开、写入、改名、截断及删除。允许网页存储读写、字体和证书读取，拒绝读取相邻配置及修改输出文件。整包回归还检查了拒绝以符号链接作为可写目录、异常回收后再次访问，以及主进程最终保存附件。

### 限制页面的 TCP 连接

默认允许页面连接任意 TCP 目标端口。使用 `--allow-tcp-port` 可以只允许指定端口，重复该选项可以增加端口。主文档、重定向和脚本发起的 TCP 连接都受限制。未列出的端口可能导致页面加载失败或缺少部分内容。若只允许连接特定 IP，可再指定 [`--allow-ip`](#限制页面目标-ip)。需要禁用页面 UDP 时，可同时使用下方的 `--tcp-only`。主进程的 WebDAV 同步使用自己的连接。

```sh
./mmb --allow-tcp-port 443 --title https://example.org/
./mmb --allow-tcp-port 80 --allow-tcp-port 443 -d https://example.org/
```

[Linux 内核接口](https://github.com/torvalds/linux/blob/v6.12/include/uapi/linux/landlock.h)按运行时 ABI 启用以下规则。

| Landlock ABI | 页面进程的限制 |
| --- | --- |
| 3 起 | 限制文件操作。`--require-landlock` 要求至少支持 ABI 3 |
| 4 起 | 禁止显式绑定本地 TCP 端口。指定 `--allow-tcp-port` 时只允许连接列出的目标端口，低于 ABI 4 时拒绝加载 |
| 6 起 | 禁止向隔离域外的进程发送信号或连接域外的抽象 Unix 套接字。与宿主预先建立的匿名通信通道仍然可用 |

[构建回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52627987630)在 ABI 8 上核对了绑定、跨进程通信和文件权限。压缩前后均用两个 HTTP 端口验证了直接导航、重定向和 Fetch。只允许第一个端口时，第二个服务没有收到请求。加入第二个端口后，脚本读到预期响应，重定向后的页面返回正确标题。

[公开网页](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52628522976/job/162860686091)在只允许 443 时读到了 example.org 和 IANA 的标题。[同步回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52628522976/job/162860686161)在同一次调用中从 Apache 拉取新配置，并让页面只连接另一个端口。下载的配置与服务器文件逐字节一致。

### Linux 内核兼容性实测

需要限制页面读写时，请使用 `--require-landlock`。只想让页面连接指定端口时，使用 `--allow-tcp-port`。两者都会检查运行时能力。**仅凭内核版本号无法确定权限范围。** 例如本次 Debian 12 的 6.1 内核[实际提供 ABI 2](https://sources.debian.org/src/linux/6.1.176-1/security/landlock/syscalls.c/)，默认显示警告，不能保证网页进程无法读取同一用户的配置。

[七组回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52846057211)使用同一份[压缩版 `mmb`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52829545574/artifacts/18273573823)。下表中的“拒绝”表示页面加载前退出，返回码为 2，测试服务没有收到请求。

| 启动的 x64 Linux 内核 | Landlock 查询结果 | 默认文件限制 | `--require-landlock` | `--allow-tcp-port` |
| --- | --- | --- | --- | --- |
| Ubuntu 5.4.0-26-generic | 无系统调用，`ENOSYS` | 警告，未启用 | 拒绝 | 拒绝 |
| Ubuntu 5.15.0-25-generic | ABI 1 | 警告，未启用 | 拒绝 | 拒绝 |
| Debian 6.1.0-50-amd64 | ABI 2 | 警告，未启用 | 拒绝 | 拒绝 |
| Ubuntu 6.5.0-9-generic | ABI 3 | 启用 | 允许 | 拒绝 |
| Ubuntu 6.8.0-31-generic | ABI 4 | 启用 | 允许 | 仅指定端口 |
| Debian 6.12.117+deb13-amd64 | ABI 6 | 启用 | 允许 | 仅指定端口 |
| Ubuntu 6.8.0-31-generic，启动时关闭 Landlock | `EOPNOTSUPP` | 警告，未启用 | 拒绝 | 拒绝 |

在 `main` 手动运行 [Linux CLI on older kernels](.github/workflows/linux-kernels.yml) 可重复检查。工作流核对开发包及程序的摘要，在无磁盘、只有回环网络的虚拟机中以普通用户执行[页面规则](tests/page_files.cpp)和[整包测试](tests/linux_guest/check.py)。七组均验证了脚本页面、草稿写入、重开和清空。独立的 `--tcp-only` 在这七组中都可用，`--allow-ip` 排除回环地址后服务端无新增请求。ABI 3 起另测旧格式迁移和并发写入，ABI 4 起实际阻止访问第二个端口，ABI 6 还核对信号和抽象 Unix 套接字的隔离。

上表的七组测试共用精简环境，统一指定内核的安全模块。下文另列两套完整系统的实测结果。[内核包及来源](DEPENDENCIES.md#linux-兼容性测试环境)可能随软件源更新。复测需要上表对应的开发包仍可下载。[原生运行器回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52845633173)另外验证了 ABI 8，压缩前后均通过 CLI 检查。

### Linux 发行版重启实测

[Ubuntu 24.04 LTS 和 Debian 13](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52988934305) 均用普通用户运行[下载表里的 Linux x64 程序](#010-dev-开发包)。两次启动共用一个 ext4 系统盘，核对启动标识确实变化。系统使用发行版自己的内核、initramfs、systemd、证书和字体，未指定 `lsm=`。Ubuntu 6.8.0-31 实测 Landlock ABI 4，Debian 6.12.117 实测 ABI 6。

- 首次启动时，访问测试 HTTPS 页面收到证书错误，服务器收到对应域名的握手，没有收到 HTTP 请求。把测试 CA 加入来宾系统后，保存主页、书签和 125% 缩放，再打开主页，网页写入中文草稿和两种 Cookie。
- 第二次启动时，从默认配置目录读取保存的设置并打开主页。网页读回草稿和持久偏好，原会话的 `sessionStorage` 和会话 Cookie 均未保留。限定到对应 IP 和端口时访问成功。只允许其他端口时，服务器没有收到新握手。移除测试 CA 后再次访问，证书校验失败。
- 两套系统还通过了 CLI 版本、帮助、诊断与颜色、脚本和图片、附件及 Apache WebDAV 读写检查。前两次启动只有回环网络，未覆盖公网 DNS 或桌面环境。

[第三次启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52989665368)增加了一条只连接虚拟机和运行器的虚拟网线，两端均无默认路由。[运行器上的 CLI](tests/linux_distribution/peer.py)先在临时 Apache WebDAV 上创建配置。[虚拟机中的 CLI](tests/linux_distribution/dav.py)先拒绝不受信任的服务，指定 CA 后能拉取，去掉参数又会拒绝。将 CA 装入来宾系统后，虚拟机添加中文书签、把缩放改为 135% 并推送成功。

运行器随后用旧版本推送，服务返回 412。测试逐字节确认本地和远端各自的文件都没被覆盖，再拉取并确认两份文件完全一致。两套发行版都通过了这项验证。公网 WebDAV 部署仍需单独验收。

可在 `main` 手动运行 [Linux CLI across full distribution boots](.github/workflows/linux-distributions.yml)。[测试入口](tests/linux_distribution/boot.sh)核对开发包后创建临时系统，[普通用户检查](tests/linux_distribution/check.py)执行网页和文件操作。[依赖记录](DEPENDENCIES.md#linux-兼容性测试环境)列出软件源与测试工具。

### 页面仅用 TCP

[七组内核复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52987794364)和[两套完整系统](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52988934305)都核对了 UDP 的适用范围。[独立测试程序](tests/page_files.cpp)在调用与页面进程相同的文件和端口限制代码后，仍能通过新建的 IPv4 套接字发出回环 UDP 数据。即使启用 `--allow-tcp-port`，它也只限制 TCP。加入 `--tcp-only` 的过滤器后，当前线程和新线程都无法新建 IPv4 或 IPv6 数据报套接字，仍能使用 TCP 和本地套接字对。

Linux x64 的 `--tcp-only` 默认关闭。打开后，[页面进程](linux/main.cpp)在启动 MiniBlink 线程前装入 [seccomp 过滤器](linux/page_sockets.hpp)，只允许新建 IPv4 或 IPv6 的 TCP 网络套接字。内部通信仍可使用匿名 Unix 套接字对。内核不支持或运行环境拒绝安装过滤器时，本次访问报错退出，不继续加载网页。单独使用时不限定目标端口。

```sh
./mmb --tcp-only -d --title https://example.org/
./mmb --tcp-only --allow-tcp-port 53 --allow-tcp-port 443 --title https://example.org/
```

第二条命令还要求 Landlock ABI 4 或更新版本。页面进程通过 `RES_OPTIONS=use-vc` 要求 glibc 使用 TCP 查询 DNS。本地解析服务如何转发查询由系统决定。若使用系统 DNS 并限制端口，需明确放行 TCP 53。解析器不支持 TCP 或解析端口未放行时，域名可能无法访问，浏览器不会改用 UDP。只访问数字 IP 或由本地 hosts 文件解析的地址时，可省略 53。

该选项只约束页面进程新建的套接字，不限制目标 IP 地址，不撤销已打开的文件描述符，也不限制主进程的 WebDAV 同步。允许 53 意味着页面可连接任意主机的 TCP 53 端口。此功能不能提供完整的页面隔离。

[组件测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52691105564/job/163067851608)在限制前发送 UDP 数据报，启用后核对页面线程拒绝 IPv4 和 IPv6 数据报、TCP 数据可读、本地套接字对可用。[整包测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52691346900/job/163069095669)在 UPX 压缩前后重复核对直接访问、重定向和 Fetch。独立回环网络中，默认查询使用 UDP。开启 `--tcp-only` 但只允许网页端口时，DNS 和 HTTP 服务均未收到请求。增加 TCP 53 后只收到 TCP 查询，网页返回脚本标题 `DNS-42`。

[公开网页与附件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52692315153)验证了只允许 TCP 53、443 时的 example.org 和 IANA 标题，以及另一次只允许附件服务端口的 131,072 字节下载。[异常检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52691903789/job/163070416041)验证过滤器安装被拒绝时，普通访问成功，指定 `--tcp-only` 时服务端未收到新请求。[Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52691903789/job/163070415750)验证宿主仍可从其他端口拉取配置。[WS 和 WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52691913087)均在默认模式和仅允许服务端口的 TCP 模式完成了文本、二进制及关闭帧交换。

### 限制页面目标 IP

Linux 的 `--allow-ip` 默认不启用。指定后，网页的 HTTP(S) 和 WebSocket 连接只能使用列出的 IPv4、IPv6 或 CIDR 网段。重复选项可增加允许范围，最多 64 条不同规则。以下示例假设本机 8080 端口已有测试服务。

```sh
./mmb --allow-ip 127.0.0.1 --allow-ip ::1 --title http://localhost:8080/
./mmb --allow-ip 127.0.0.0/8 --tcp-only --allow-tcp-port 8080 -d http://127.0.0.1:8080/
```

- 单个地址精确匹配。IPv6 规则不加方括号，网址中的 IPv6 仍要加，例如 `http://[::1]:8080/`。IPv4 映射地址按 IPv4 处理，`::ffff:127.0.0.1` 和 `127.0.0.1` 视为同一个地址。`::/0` 不包含 IPv4。
- 网段需写网络地址，如 `192.0.2.0/24` 或 `2001:db8::/32`。`192.0.2.9/24` 的主机位非零，命令会拒绝执行。规则不接受主机名、端口和接口名。
- [地址规则](linux/ip_rules.hpp)由主进程解析并传给本次访问的页面进程。[连接回调](linux/page_ip.hpp)在 curl 完成解析、创建套接字之前逐个判断候选地址。主文档、跳转、子资源和 WebSocket 共享规则。主文档失败时命令返回 2，子请求失败时主页面仍可能正常输出。用 `-d` 查看规则数量及被拒绝的连接尝试次数。
- 地址和端口限制可同时使用，连接需要两者都允许。地址规则不限制系统 DNS 查询、宿主 WebDAV 和绕开网页加载器的其他系统调用。访问同一个 IP 的不同域名仍可能被允许。需要限制页面协议和目标端口时，请同时使用 `--tcp-only` 和 `--allow-tcp-port`，并按需放行 DNS 端口。

[整包验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52694444761/job/163079266687)在 UPX 压缩前后用同一端口上的两个 IPv4 地址核对直接访问、重定向和 Fetch。禁止的服务没有接收到 TCP 连接。另测了 IPv6 回环、IPv4 映射地址、非整字节前缀及独立 DNS 的单地址和多地址应答。第一次[构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52694164073)在处理上游 TLS 示例注释时停止，修正后的脚本只匹配生效的语句。

[WS/WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52695092950)从获准页面连接另一 IP 的同端口服务。只放行页面地址时，WebSocket 服务收到零次连接。放行第二个地址后，双方完成中文和二进制交换并正常关闭。[附件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52695079474/job/163080867652)被拒绝时没有生成文件，放行后读回 131,072 字节。[WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52695079474/job/163080867177)在页面只允许 `127.0.0.2` 时仍能从 `127.0.0.1` 拉取配置。

### 命令示例

`linux/command.cpp` 解析参数，读取本地配置并执行同步。默认路径是 `$XDG_CONFIG_HOME/my-mini-browser/settings.mmb`，未定义时使用 `$HOME/.config/my-mini-browser/settings.mmb`。`linux/main.cpp` 用离屏 MiniBlink 获取主文档的正文或标题，页面输出到 stdout，带时间戳的日志输出到 stderr。解压开发包后先执行 `chmod +x mmb`。正文模式优先读取 innerText，布局尚未就绪时遍历可见文本节点。

```sh
mmb --version
mmb --verison
mmb -h
mmb example.org
mmb --timeout 20 --wait-ms 1500 --title example.org
mmb --require-landlock -d --title https://example.org/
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

`ports.yml` 的完整编译接收 `kernel`、`v8` 和 `network`，生成 20 个静态分片和源码清单。`relink.yml` 分别锁定 [Linux `072b619`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52573145078) 和 [Android `5a2a6ff`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52573164485) 的全量构建，两端都使用 [52572701087](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52572701087) 的网络头文件和静态库。工作流核验来源、提交和成功状态，按归档目录移除受影响的旧对象，再编译失败或修改的文件。修改公共头、ABI、工具链或依赖后必须重新全量编译。原始分片到期后可从[已验证的归档](#内核缓存与重链)恢复同一基准。Linux 在页面检查通过后验证命令行及回环 HTTP，超过 20 MiB 时压缩后重测。

Android 的 `trace_mutex` 默认关闭。仅在临时模拟器上排查关闭页面时启用。诊断包记录最近销毁过的互斥锁地址，重新初始化时清除记录。若尝试再次锁定同一地址，先打印原生调用栈，再执行系统原有检查。地址也可能被复用，需要结合系统错误和同次构建的符号判断。

### 真实导航验证

[Windows 构建 52503116664](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52503116664) 已在压缩前后通过本机 HTTP 服务加载页面，执行网页脚本并从标题确认结果。该历史构建仍含上游调试接口，请勿用于外部网页。后续源码移除了网页和 Worker 的 `mbConsoleLog` 调试入口，导航测试会在发现该入口时失败。Linux 参数与配置验证已通过 [52503101307](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52503101307)，完整页面验证见下文。

Android 的独立应用不提供 Chrome 的 Java 服务。首轮完整编译 [52502659391](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52502659391) 有 59 个文件未通过。后续完整构建使用与 Linux 一致的 Chromium 离屏接口和 epoll，NDK 仍面向 Android API 26、ARM64、Bionic 及 Android V8。测试运行器可用 `MMB_FONT_DIR` 指定字体，设备默认读取 `/system/fonts`。独立平台探针继续检查上游的 Android 专用接口。

### 网页兼容性验证

#### 公网待办应用

打开 [Playwright 的 TodoMVC 演示](https://demo.playwright.dev/todomvc/)，输入待办事项后按回车。退出浏览器再重开，新增一条，勾选第一条。双击第二条的文字可改名，回车保存。再次退出、打开同一网址并勾选第二条。测试使用临时配置，不需要账号。

[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941201480)通过鼠标双击和 `Ctrl+A` 替换任务标题。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941124315)在双击后检查编辑框边框，按 `Ctrl+A` 后检查标题选中区域，再一次输入完整的新标题。[测试程序](tests/todomvc.py)在每次操作后检查这一个来源的 `react-todos`，验证改名和勾选保留原任务标识。最后一次勾选还要求新开的页面把两条记录重新写入磁盘。

Android 有[一次改名](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935164449)只保存了预期 5 个字符中的 4 个。[同一 APK 重试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52936100830)成功。增加编辑框和选区绘制检查后，[首次验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52936637557)和[第二次验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52936664862)都通过了两次重启和逐次读回。[独立输入页](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52936650697)连续替换四个词，逐步核对了网页全文和输入法光标。旧测试未记录按键与文字的到达顺序，无法确定当时少写字符的具体原因。

`suite=todoburst` 只等待行内编辑框出现，接着通过[系统按键](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941082258)连续发出全选、`river` 和回车。版本 19 的[第二次运行](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941172108)也完整保存了标题和原任务标识。版本 18 的[第一次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52940498831)和[第二次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52940509383)也都成功，因此另用[逐事件测试](#按键和文字的先后顺序)判断是否存在错序。

Android 安装版本 22 用 `suite=todoclip` [首次访问](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52964693224)时，内核已经就绪并收到网页标题，编辑框还未显示，页面进程的 `ioThread` 收到 `SIGSEGV`。Android 报告空指针访问，故障地址为 0，仅有一帧匿名代码，无法定位到函数。尚未执行剪贴板操作。这与[内核就绪前的退出](#android-冷启动与显示)发生在不同阶段，未确认有共同原因。现在[画面检查](tests/todomvc.py)还会核对页面进程是否存活。

[同一 APK 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52965590231)在第二条任务中选中 `river`，按 Ctrl+X 后确认编辑框为空，输入并选中 `stone`，按 Ctrl+V 和回车保存。[连续按键对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52965607788)直接输入 `river`。两次都检查了两条任务、改名、勾选和两次重启，标题、标识与完成状态均符合预期。另一次[本地站点模块加载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52965625903)完成 40 轮请求。这些结果无法排除间歇性退出。

[Linux CLI](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941454633)在自己的临时配置里写入两条合成任务，实际加载演示站点的全部、未完成和已完成视图，逐一检查脚本生成的正文。用 `--clear-site-data https://demo.playwright.dev` 清理后重开列表为空。CLI 没有模拟触摸或键盘输入。

在 [Windows 或 Linux 工作流](.github/workflows/compatibility.yml) 或 [Android 工作流](.github/workflows/android-ui.yml) 选择 `suite=todomvc` 和对应构建号。Android 还可选择 `suite=todoburst` 或 `suite=todoclip`，保持 `public_sites=false`。本项会访问公网，页面内容和布局由演示站点维护。

#### Android 网页双击

在网页上连续轻点同一处两次，可触发页面自己的双击操作，例如编辑待办标题。放大和缩小仍用双指。第一次点按立即生效。第二次按下需在系统双击时限内，且位置在单次触摸的移动容差内。换页、失焦或取消手势都会清除配对。连续三次点按按一对双击和一次单击处理。

[版本 16 对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52925087562)在两次按下相隔 220 毫秒时只产生一次点击。[版本 17](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926424580)收到两组按下、抬起和点击，第二组计数为 2，随后只收到一次 `dblclick`。间隔 460 毫秒或相距 270 个屏幕像素时收到两次独立单击。第二次触摸被取消或变为拖动时只收到第一次单击。[滚动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926458956)、[双指缩放](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926471527)和[输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52926486701)也已复测。运行 [Android 验证](.github/workflows/android-ui.yml) 时选择 `suite=doubletap`。测试输入包只安装在一次性模拟器中。

三端的 `tests/navigation.py` 分别启动仅支持 TLS 1.2 或 TLS 1.3 的服务，核对实际协商版本，再检查 gzip、deflate、Brotli 内容以及未知证书和主机名不符时的拒绝行为。后两种情况下，服务端都不应收到 HTTP 请求。Linux 的 `-d` 会额外输出网络错误码。

[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52572708523) 和 [Linux、Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52572701087) 的静态网络库独立测试均报告 `libcurl/8.24.0-DEV OpenSSL/3.5.10 zlib/1.4 brotli/1.2.1`，协议仅有 `http https ws wss`。`-DEV` 来自 curl 发布标签指向的源码头文件。网络解码器使用 `mmb_net_` 前缀，避免与内核其他版本混用。具体修订和许可见 [DEPENDENCIES.md](DEPENDENCIES.md)。[Linux 与 ARM64 独立程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52573181179) 已用这组库完成 HTTPS WebDAV 条件读写。Android NDK 程序在 ARM64 Linux 运行器执行。

#### WebSocket 二进制消息

网页可以在同一连接上交替发送文本、内存 Blob、ArrayBuffer 和指定偏移的视图。地址栏仍仅接受 HTTP(S)。[网页通信回归](tests/realtime.py)先交换中文和 256 字节的逆序回复，再发组合切片、65,536 字节的 Blob、三种空消息和文本。回环服务逐帧核对来源、类型、长度、顺序和原始字节。页面核对 `bufferedAmount` 的累计值和归零，最后在发送中文 Blob 后立即关闭，双方均核对关闭码 1000 和原因 `done`。

[旧 Linux 包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52718214892)在首条 Blob 前结束了连接。[只接入读取器的版本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52720409766)能发送普通 Blob，但 259 字节的组合消息在第 4 个字节发出了 255，正确值是 254。现在[异步读取器](ci/websocket-blob.inc)把 Blob 留在队首，完整读完再发送，后续文本和关闭帧依次排队。[切片处理](ci/blob_slices.py)保留子 Blob 引用，逐层换算起点和长度。实现需要在内存中容纳整条消息，单条 Blob 的上限为 100 MiB 减去 14 字节帧头。已测试到 64 KiB，未验证接近上限的消息、磁盘文件或长时间断线重连。

选择 `suite=websocket` 可在 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52721112959) 和 [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52720884237) 测 WS 与 WSS。Linux 还验证了目标 IP 限制和仅 TCP 模式。Android 14 模拟器使用[普通开发包测 WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52720512417)，另选 `suite=wss` 用[临时证书副本测 WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52720527187)。

[Linux 全量包的诊断](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52578245769/job/162688047657)显示，浏览器发出正常关闭帧后，接收线程仍在 `SocketStreamHandle::readData` 里访问连接的锁。上游 POSIX 兼容层的等待函数会直接返回。`ci/websocket_transport.py` 在运行器源码副本中保存实际的 pthread 句柄，等待线程结束再释放连接。通道将消息交给传输队列后，按原始负载字节数向 Blink 确认，关闭帧不计入应用消息。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52583908196) 和 [Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52583922699) 的 WS 和 WSS 均通过。另见 [Windows 常规回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52583572717)和 [Linux 公网、WebDAV、动态应用与附件](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52579673583)。Android 模拟器上的普通 APK 已通过 [WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52583936795) 和[公网 HTTPS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52579777730)，[临时测试副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52579792236)验证了 Apache WebDAV 创建、更新、冲突拒绝和重启恢复。

[Android 多标签复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52579804981)在同一进程内连续开关 12 个动态页面，首个标签的点击计数保持连续。四轮关闭后进程 PSS 从 313,805 增至 329,361 KiB。[首次浏览作业](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52579763309/job/162693335105)有一次停在 `Loading basket`，测试服务已返回两份模块，未收到 JSON 请求。同一 APK 的[独立导航](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52581434802)和[完整浏览复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52581419083)均通过，停顿原因仍未确认。

在 [compatibility.yml](.github/workflows/compatibility.yml) 中选择平台，将对应构建的成功运行号填入 `build`。Linux 构建需提供 `linux-x64-development` 和 `cli-symbols`，Windows 构建需提供 `windows-x64-development`。Android 使用 [android-ui.yml](.github/workflows/android-ui.yml)，填写 APK 的构建号。勾选 `public_sites` 只访问下列两个公开页面。默认的 `suite=all` 在七台临时模拟器上分别运行浏览、配置恢复、生命周期、中文输入、选区、连续按键顺序和网页剪贴板测试。可选 `browsing`、`profile`、`lifecycle`、`ime`、`selection`、`keyorder` 或 `clipboard` 单独复测。公网待办测试 `todomvc` 和 `todoburst` 需单独选择。`history` 可单独检查浏览测试中的单页应用导航。动态页面压力测试 `stability` 和 WebDAV 界面测试 `dav` 需单独选择。

[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52559778193) 在新的配置目录下验证了 example.org 和 IANA 示例域名说明页的标题与正文，另有作业验证 Apache WebDAV 和附件边界。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52559605812) 核对主文档地址、窗口可见性、版本和标题。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52565333275) 通过地址栏访问相同站点，核对显示地址和标题。

[购物清单测试](tests/webapp.py)在运行器上启动独立 HTTP 服务。页面加载两级 JavaScript 模块，用 Fetch 读取中文 JSON，回读 Canvas 像素，通过 `history.pushState` 切换路径，再用 POST 提交首件商品的名称与清单总价。服务端核对商品“书”、金额 42 和一次提交，页面收到回执后显示标题 `Basket-42`。上述 Windows、Linux 运行和 [Android 浏览作业](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52565308339/job/162642895356)均已通过，Linux 还核对可见正文“合计 42 元”。这是受控应用测试，未覆盖外部购物网站或支付。

自 `5a2a6ff` 起，购物清单页还会调用 WebCrypto，用不可导出的临时密钥分别验证 AES-CBC 和 AES-CTR 的加解密往返。页面计算提交正文的 SHA-256，服务器用收到的原始字节独立核对。密钥仅在网页内使用。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52583572717)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52577445947/job/162685280281) 和 [Android 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52577636988/job/162685948770) 已通过这一步。此前的测试记录不含这一步。

### 网页链接打开新标签

在 Windows 和 Android 的前台网页中，点击指定 `target="_blank"` 的普通 HTTP(S) 链接，会在新标签中打开目标。关闭新标签后可以回到原来的页面。窗口最多保留 8 个标签，Android 最多 4 个，达到上限时请先关闭一个标签。

[内核适配](ci/auxiliary_links.py)只接收顶层页面的真实链接点击，检查目标、请求方法和用户激活状态。[Windows 宿主](windows/tabs.inc)和 [Android 宿主](android/Pages.java)检查原标签仍在前台，再为目标启动独立的页面进程。新页没有 `window.opener`，不会复制原页的 `sessionStorage`。同站和跨站的判断沿用 Blink 的站点规则，跨站首个 GET 和工具栏刷新均受 [SameSite](#顶层导航和-samesite) 限制。

目前不支持命名窗口、弹窗脚本、子框架或表单请求新窗口。新标签不转交来源页的 Referer，也不提供 `rel="opener"` 的窗口引用，依赖这些行为的网站可能无法完成跳转。Linux CLI 仍只访问原来的页面。

在 [Windows 工作流](.github/workflows/compatibility.yml)或 [Android 模拟器工作流](.github/workflows/android-ui.yml)选择 `suite=links`。[测试页](tests/tab_links.py)通过两个回环站点核对地址、查询串、片段、Cookie、新旧页面进程、关闭后的草稿和页面取消点击。旧版 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52946643078) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52946629259) 均确认收到了点击，服务器只收到准备页和原页请求。

新版 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52948581515) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52948197239) 各收到 5 次请求。同站新页带有 Strict 和 Lax 两项偏好，跨站新页和刷新只带 Lax。两次关闭后原进程仍在，草稿可以读回。脚本调用 `window.open()` 和 `click()` 均未产生额外访问。

[Windows 追加对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949345641)和 [Android 追加对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949326979)各核对 8 次请求。点击子框架里的链接和提交指定新窗口的表单时，原页分别报告了点击与提交，服务器没有收到这两次目标请求。最后直接访问跨站目标，服务器同时收到 Strict 和 Lax，确认 Strict 偏好仍在。

### 单页应用的前进和后退

旧版 [Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52555719137) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52555744553) 在同一网页内后退和前进时能恢复地址与标题，却还会请求 `/app` 和 `/basket/42`。[Linux 脚本测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52557859965)另发现后退后 `history.forward()` 无效。运行器通过 [ci/view_defaults.py](ci/view_defaults.py) 修改固定的 132 源码副本，让同一文档内的导航在发起网络请求前直接提交，导航控制器再把当前位置和条目数同步给 Blink。跨文档访问继续使用原有加载流程。

每个标签最多保留 Blink 规定的 50 条会话历史。它与菜单里跨标签的 32 条最近访问各自维护。测试连续添加 55 个路径，退回 49 步核对第 6 个路径及其脚本状态，再开新分支，历史长度应为 2。测试还核对每次打开应用只请求一份主文档、两份模块、一份数据和一次提交。[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52559605812)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52559778193) 和 [Android](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52559707481/job/162623385584) 的脚本导航均已通过。Windows 和 Android 另用原生按钮完成后退与前进。

[首次解码复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52533841947)在 IANA 页面加载远程字体时发现缺少本地替代字体。目录字体管理器现在把通用字体族映射到平台已安装的字体。Linux 与 Android 离屏检查会测量文字的布局宽高，Linux 还会模拟外部字体下载失败。[公网复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52536895435)在 Linux 上分别验证了 example.org 和 IANA 示例域名说明页的标题及正文。这两个网页只覆盖公开文档浏览，不代表登录、媒体播放或复杂应用可用。

### 桌面和移动端的访问状态

`core/navigation.hpp` 区分已打开的页面和正在访问的地址。手动输入网址后，等待主文档提交期间隐藏前一页面。网络失败时可以重新访问，或按后退回到原页面。重试仍执行证书校验。菜单中的“最近访问”按时间倒序显示本次进程内最多 32 个不同的 HTTP(S) 地址，退出后不保留，不写入导出文件或 WebDAV。清空列表不改变页面的前进和后退记录。

[Windows 52537497675](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52537497675) 在 UPX 处理前后均已验证标题、HTTP(S)、三种压缩响应、证书拒绝、旧页面隐藏及重试地址，压缩后为 27,967,488 字节。该运行复用了源码编译分片，重新编译应用和内核接口后链接。

### 脚本模块与数据管道

[原内核检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52597110017)在生产端已经写完并关闭的情况下没能读出第一批数据。[ci/pipe_wait.py](ci/pipe_wait.py) 在运行器的固定源码副本中修改 Mojo 数据管道。同步等待可读时，在写入和关闭使用的同一把锁下检查剩余数据，读空后才报告结束。消息管道和异步回调仍沿用原路径。

[Windows](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52612351387)、[Linux](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52607456025) 和 [Android NDK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52612339117) 独立检查均验证了先写完再读、等待期间写入两种顺序。Windows 另用链接映射确认检查程序与 GUI 使用了本次编译的实现。Android 在[旧版多页测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52594583235)中取得两个模块后停在 `Loading basket`。调整管道前后的单页测试都能通过，无法确认这次停顿的根因。

`suite=modules` 在同一个 Android 标签中连续加载 40 份文档。`suite=streaming` 将两个模块分别分两次写入 HTTP 响应，中间间隔 120 毫秒。每次都要向真实回环服务器发出 JSON 请求和 POST，出现错误或停顿时记录页面及服务端进度。修正管道后的 `8de7d69` 通过了[普通传输](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52598025858)和[分段传输](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52598009045)，每组均收到 40 次正确回执。

## Android ARM64 开发端

### Android 覆盖安装与数据保留

本项目的开发包名为 `org.minibrowser.mmb.dev`。要保留应用数据，前后两个版本应使用[同一把签名密钥](https://developer.android.com/studio/publish/app-signing)并提高 `versionCode`。下载表中的 `MiniBrowser-dev.apk` 使用构建时临时生成的证书。即使两个版本都显示 `0.1.0-dev`，签名也可能不同。遇到签名冲突时请保留旧安装，先导出配置，并在各网站单独保存重要草稿。配置导出不包含网站数据。

[Android 验证工作流](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/android-ui.yml)在 `main` 上选择 `suite=upgrade`、`build=53003809479`，关闭 `public_sites` 和 `sign_update`。默认 `upgrade_from=previous` 从[版本 24](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995063581) 升级，`upgrade_from=legacy` 从使用旧版 Cookie 格式的[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52762328390) 升级。目标均为[版本 25](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53003809479)。每次只用同一把临时密钥重签本次测试的两个副本。所选旧包和新版都需要在 Actions 保留期内。版本 1 和 24 的下载分别预计在北京时间 2027-01-06 21:47 和 2027-01-07 23:59 到期。替换测试版本时，在[升级脚本](ci/upgrade/apk.py)更新复核过的安装版本号、运行号、完整提交和 APK 摘要，并同步[开发包记录](ci/notices.py)。

如需制作固定签名的开发包，在仓库中配置单行 Base64 密钥库 `KEY_JKS`、`ANDROID_STORE_PASSWORD` 和 `ANDROID_KEY_PASSWORD` 三项 Actions Secret，另用变量 `ALIAS` 指定别名，也兼容同名 Secret。仅在明确选择 `sign_update` 且升级测试通过后，独立运行器才会重新下载已复核的新版，核对 SHA-256 后签名。产物 `android-arm64-update` 只包含 `MiniBrowser-update.apk`，保存 7 天。该仓库公开，登录 GitHub 的用户可下载 Actions 产物。首次改用固定签名无法覆盖另一签名的旧包，后续版本须沿用同一密钥。没有创建 GitHub Release。

从[版本 24](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53006063585)和[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53006079378)分别升级到版本 25，每轮核对 8 次请求。两轮的应用 UID 与首次安装时间均未变，重启后保留主页、书签、125% 缩放、持久偏好和编辑后的草稿，旧网页会话结束。跨站返回时，版本 24 路径带回两项偏好，版本 1 路径只带回升级后新增的一项。导出内容正确，写授权已释放。系统拒绝了签名不同的原包和降级安装。两轮均跳过固定签名步骤。

Android 14 模拟器从[版本 23](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52997066278)和[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52997087220)分别升级到版本 24。每轮 8 次请求均符合预期。跨站返回时，版本 23 保留两项 Lax 偏好，版本 1 只发送升级后新增的一项。两轮的应用 UID 和首次安装时间均未变，重启后保留主页、书签、125% 缩放和编辑后的草稿，结束旧网页会话。导出文件逐字节匹配，写授权已释放。系统拒绝了签名不同的原包和降级安装。两轮均未启用长期签名。

Android 14 模拟器分别从[版本 22](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52975883969)和[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52975901379)覆盖安装版本 23。每轮用同一把临时密钥重签两个测试副本，核对 8 次实际请求。升级前后应用 UID 和首次安装时间相同，主页、书签、125% 缩放、持久偏好和编辑后的草稿保留，网页会话结束。导出配置后没有遗留文档授权。签名不同的原包和降级安装均被系统拒绝。两次均未启用长期签名。

Android 14 模拟器分别从[版本 21](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52962888697)和[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52962905183)升级到版本 22。前后两个测试副本使用同一张临时证书，每轮核对 8 次请求，应用 UID 和首次安装时间不变。重启后保留主页、书签、125% 缩放、持久偏好和编辑后的草稿，页面会话结束。系统拒绝了签名不一致的更新和降级安装。没有制作长期签名包。

Android 14 模拟器分别从[版本 20](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52956392569) 和[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52956404781) 升到版本 21。两次均以临时证书重签测试副本，系统拒绝了不同签名的原包和降级安装。每轮检查 8 次请求，覆盖安装前后应用 UID 和首次安装时间一致，重启后保留主页、125% 缩放、书签、持久偏好及编辑后的草稿，原网页会话结束。没有生成长期签名包。

Android 14 模拟器分别从[版本 19](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52950638890) 和[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949796362) 升到版本 20。每轮用同一张临时证书签署两个测试副本，核对 8 次请求。应用 UID 和首次安装时间保持不变，重启后仍有主页、125% 缩放、书签、持久偏好和编辑后的中文草稿，原网页会话结束。两轮都拒绝了不同签名的更新和降级安装，导出配置后没有遗留文档授权。

[首次从版本 19 升级](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52949780487)在安装前遇到模拟器 ADB 服务重启时断连。[测试脚本](tests/android_install.py)遇到连接关闭或设备离线这两类已知错误时，等同一台临时模拟器重连，再检查实际 UID。仅当仍为 shell 用户且再次确认是可调试的模拟器时，才重试一次 ADB 服务切换。脚本不会因此重试安装。断连和重试上限由模拟测试覆盖，后续实际升级在第一次检查时已就绪。

Android 14 模拟器已通过[版本 18 升到 19](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52942573294)和[版本 1 升到 19](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52942588911)。每轮用一张临时证书签署两个测试副本，核对 8 次请求。升级前后应用 UID 和首次安装时间一致。重启后主页、125% 缩放、书签、持久偏好和改过的中文草稿均保留，原网页会话结束。系统拒绝了不同签名的安装和降级安装。导出配置后没有遗留文档授权。两轮都未生成长期签名包。

Android 14 模拟器分别从[版本 17](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52937105571) 和[版本 1](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52937122271) 升级到版本 18。每轮用同一张临时证书签署两个测试副本，各核对 8 次请求，应用 UID 和首次安装时间都没变。升级后重启仍保留主页、125% 缩放、书签、持久偏好和编辑后的中文草稿，原网页会话结束，导出配置后没有遗留文档授权。两轮都拒绝不同签名的安装和降级安装，均未生成长期签名包。

Android 14 模拟器已通过[版本 16 升到 17](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52927576651)和[版本 1 升到 17](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52927588621)。每次使用一张临时证书，核对 8 次请求，升级前后 UID 和首次安装时间一致。重启后保留主页、缩放、书签、持久偏好和中文草稿，原网页会话结束。系统拒绝不同签名的安装和降级安装。两轮均未生成长期签名包。

Android 14 模拟器已通过[版本 14 升到 15](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52915025405)和[版本 1 升到 15](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52915035817)。每轮使用一张临时证书，核对 8 次请求、应用 UID 和首次安装时间。重启后主页、缩放、书签、持久偏好和中文草稿都保留，原网页会话已结束，导出配置后无残留授权。系统拒绝了不同签名的安装和降级安装。

Android 14 模拟器已通过[版本 13 升到 14](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911796035)和[版本 1 升到 14](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52911806071)。两轮各核对 8 次请求，应用 UID 和首次安装时间保持不变，重启后保留主页、缩放、书签、持久偏好和编辑过的中文草稿，旧会话已清除。不同签名和降级安装均被系统拒绝。测试只使用临时证书。

Android 14 模拟器已通过[版本 12 升到 13](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907382018)和[版本 1 升到 13](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52907394196)。两轮各核对 8 次请求，保留安装身份、主页、缩放、书签、持久偏好和编辑后的中文草稿，清除旧会话。系统拒绝不同签名及降级安装。测试副本使用临时证书，未生成长期签名包。

Android 14 模拟器已通过[版本 11 升到 12](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901156912)和[版本 1 升到 12](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52901172514)。两轮升级均保留安装身份、主页、缩放、书签、持久偏好和中文草稿。重开后仍能读回编辑结果，旧会话未保留。不同签名和降级安装均被系统拒绝。两轮均用临时证书，未签署长期更新包。

Android 14 模拟器已验证[版本 10 升到 11](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877705170)和[版本 1 升到 11](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52877715480)。两轮各核对 8 次请求。升级后可以继续编辑原有的中文草稿，重启后改动、主页、125% 缩放、书签和持久偏好仍在。原会话 Cookie 已清除。跨站返回时，版本 10 的 Lax 偏好仍生效，版本 1 的旧偏好按 Strict 处理。两轮都保留 UID 和首次安装时间，拒绝不同签名和降级，清理旧证书与临时文件，导出后未遗留文档授权。

Android 14 模拟器已验证[版本 1 升到 10](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872705609)和[版本 9 升到 10](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52872692101)。两轮各核对 8 次请求。重启后主页、125% 缩放、书签、持久偏好及编辑过的中文草稿都能读回，会话 Cookie 已清除。跨站返回时，首版偏好按 Strict 迁移，只发送新增字号，版本 9 的 Lax 偏好仍随请求发送。两轮均保留 UID 和首次安装时间，清理遗留证书及临时文件，导出后没有遗留文档授权。系统拒绝不同签名和降级安装。每轮都只使用临时证书。

Android 14 模拟器通过了[版本 1 升到 9](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867954156)和[版本 8 升到 9](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52867944331)。两轮各核对 8 次请求，主页、125% 缩放、书签、持久偏好和改过的中文草稿均保留，页面会话清除。版本 1 遗留的证书文件和两轮模拟中断留下的临时文件均已清理。导出配置后系统授权列表为空。两轮都保留应用 UID 和首次安装时间，拒绝不同签名及降级安装。仅使用临时测试证书。

Android 14 模拟器通过了[版本 1 升到 8](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857208707)和[版本 7 升到 8](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857197200)。每次[测试](tests/android_upgrade.py)都先确认旧版生成了 `roots.pem`，另创建空的 `roots.tmp` 模拟导出中断。覆盖安装后、首次启动前两个文件都在。启动新版和再次重启后均未发现旧文件。两轮各核对 8 次请求，确认主页、125% 缩放、书签、持久偏好和编辑后的中文草稿保留，网页会话清除。两次安装的 UID 和首次安装时间保持一致。系统拒绝不同签名和版本降级，未制作长期签名包。

Android 14 模拟器已完成[版本 1 升到 7](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842653517)和[版本 6 升到 7](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52842640862)。每轮核对 8 次请求和导出的配置文件，覆盖签名冲突、同签名升级和拒绝降级。安装身份不变，重启后主页、书签、缩放、中文草稿及持久偏好均保留，页面会话清除。两轮只用临时证书，未制作固定签名包。

Android 14 模拟器通过了[版本 1 升到 6](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52840286066)和[版本 5 升到 6](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52840271120)。每轮分别核对 [8 次请求](tests/android_upgrade.py)。不同签名和降级安装均被拒绝。同一临时证书覆盖安装后，应用 UID 和首次安装时间不变。重启后主页、125% 缩放、书签、修改后的中文草稿和持久偏好都能读回，网页会话没有保留。跨站返回时，版本 1 只发新增的字号，版本 5 同时发送字号和颜色。两轮均关闭长期签名，未上传重签副本。

Android 14 模拟器通过了[版本 1 升到 5](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833899798)和[版本 4 升到 5](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52833888446)。每轮用[阅读页](tests/android_upgrade.py)核对 8 次请求。系统拒绝签名不一致的新版和降级安装。同一临时证书覆盖安装后，应用 UID 和首次安装时间不变。重开仍保留主页、125% 缩放、书签、修改后的中文草稿和持久偏好，页面会话已清除。跨站返回时，版本 1 的旧颜色偏好按 Strict 迁移，只发送新增字号。版本 4 保留 Lax，同时发送颜色和字号。两轮均关闭长期签名，未上传重签副本。

Android 14 模拟器通过了[版本 1 升到 4](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824909364)和[版本 3 升到 4](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52824893445)。两条路径各核对 8 次请求。系统拒绝不同签名的新版和低版本覆盖，沿用同一临时证书时成功升级，保留应用 UID、首次安装时间、主页、缩放、书签、中文草稿和持久偏好。版本 1 的旧颜色偏好按 Strict 迁移，跨站返回时只携带新增的字号。版本 3 保留 Lax，跨站返回同时携带颜色和字号。没有用长期密钥签名，未上传重签副本。

上一批 Android 14 模拟器检查分别通过了[版本 1 升到 3](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815607826)和[版本 2 升到 3](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815594106)。两次均由[回环阅读页](tests/android_upgrade.py)核对 8 次请求。不同签名的新版被拒绝后，旧版仍能读到原稿。使用相同临时证书覆盖安装后，应用 UID 和首次安装时间不变，主页、书签、125% 缩放和中文草稿均保留，页面会话数据已清除。降级被拒绝后，重启仍能读到编辑后的草稿。导出配置逐字节匹配预期，未使用长期签名密钥或上传重签的测试 APK。

两条路径的区别在于跨站返回阅读页时发送了哪些偏好。版本 1 的 `MMBC1` 没有记录 SameSite，原来的颜色偏好按 Strict 迁移，跨站 GET 只携带升级后新增的 Lax 字号。版本 2 的 `MMBC2` 保留了颜色的 Lax 策略，跨站 GET 同时携带颜色和字号。两次均未发送 Strict 的排版偏好，该项只随同站请求发送，网页脚本也读不到这个 HttpOnly 值。

### Android 网页的系统证书

安装版本 8 起，主进程启动时从 `AndroidCAStore` 读取 `system:` 证书，合计最多 4 MiB。网页 HTTPS、加密 WebSocket 和默认 WebDAV 同步使用这份内存副本。更改系统信任设置后，完全停止应用再启动，才能重新读取证书。无法取得系统证书时，应用会提示启动失败。

[主进程](android/Browser.java)在发送描述符前移除可写映射，把共享内存限制为只读。每个[页面服务](android/PageService.java)收到单独的描述符，在初始化内核前[只读映射证书](android/host.cpp)。旧版的 `roots.pem` 和 `roots.tmp` 不再参与验证。启动时会尝试清除这两个普通文件。页面服务仍有同一应用的文件和网络权限。

### Android 配置和证书读取

从安装版本 24 起，导入配置或选择 WebDAV CA 后，如果文件迟迟没有读完，可以点“取消读取”。取消导入会保留原配置。取消证书读取会回到同步表单，仍使用系统证书。关闭表单、旋转导致窗口重建或应用完全转入后台时，也会取消正在进行的读取。30 秒超时从选择器交回文件时算起，不含在选择器中查找文件的时间。

[读取器](android/UploadSelection.java)限制配置为 256 KiB、证书为 64 KiB，并在提供方声明了长度时核对实际字节数。提供方报告传输错误时，即使收到的部分内容能解析成完整配置，也不会导入。若未声明长度且提前正常结束，程序只能按收到的内容检查格式。请在导入前保留原配置的备份。

[主窗口](android/Browser.java)为这两种读取使用独立于设置保存和附件写入的工作线程和授权服务。取消时释放临时读取授权，不接受迟到的结果。如果文档服务仍未结束上一次调用，重新选择时会提示稍后重试。此限制不影响已打开的网页。

[版本 23 对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52994284345)中，测试服务声明配置长 65,539 字节，却只提供语法完整的开头。原缩放被改成了 90%。在另一次读取中，关闭 WebDAV 表单 8 秒后，服务仍未观察到证书管道关闭。

[版本 24 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995386756)中，读到截断配置和提供方报错后，缩放都保持在 100%。在打开文件期间取消，服务两次收到取消信号。关闭证书表单、等待读取超时、切到后台这三次，提供方分别观察到管道在等待 6,698、29,926 和 5,998 毫秒后关闭。计时从管道开始等待算起，包含用户操作时间。每次读取结束后都未留下授权。随后从下载目录导入有效配置，重启后仍有 135% 缩放和新书签。

[旋转期间的迟到结果](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52998250889)用同一个原始 APK 验证。文档服务等待浏览器取消请求、系统撤回授权后，才交还一份缩放为 90% 的有效配置。恢复竖屏时，主进程和页面进程均未更换，缩放仍为 100%。重新选择配置并重启后，135% 缩放和新书签均保留。

[附件故障测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995972417)使用临时测试副本。附件传输等待管道关闭时，网页仍能读取已下载的文件。另一次等待附件回执时，WebDAV 表单能拒绝空证书。两个读取操作结束后都只剩附件写权限。两次传输分别在 44,929 和 44,957 毫秒后超时，写权限也随之释放。下一次成功保存了 131,072 字节。

可在 [Android 界面测试](.github/workflows/android-ui.yml)选择 `suite=settings-read`、`build=53003809479`，用[测试文档服务](ci/documents/TestDocuments.java)和[界面脚本](tests/android_settings_read.py)[复测版本 25](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004541924)。另选 `suite=transfer` 可复测八种附件传输情况。

### Android WebDAV 同步

1. 从菜单选择“推送到 WebDAV”或“从 WebDAV 拉取”。拉取会替换本机主页、缩放和书签，需要保留时先导出配置。填写 HTTPS **文件**地址，如 `https://dav.example.org/browser/profile.mmb`，账号和密码填入单独的输入框。
2. 默认使用系统证书。服务使用私有 CA 时，向管理员索取一张有效的 X.509 CA 公共证书，通过“选择 CA 证书”打开 PEM 或 DER 文件，最大 64 KiB。不要选择服务器终端证书、证书合集或私钥。
3. 通过可信渠道向管理员核对弹窗中完整的 SHA-256 指纹，确认一致后点“仅本次使用”。点“恢复系统证书”可撤销选择。点“同步”后，本次操作只信任所选 CA，仍检查服务器证书链和网址中的主机名。
4. 提示远端配置已变化时，请先导出本地配置，然后拉取远端版本，核对并重新应用需要保留的修改。客户端不会强制覆盖冲突的远端文件。

[同步表单](android/Browser.java)只在后台读取一次文件，不保留文件访问授权。关闭表单或旋转重建界面会丢弃未提交的选择和密码。[证书读取器](android/DavCertificate.java)检查有效期、CA 标志及签发用途，将核对过的证书交给 [JNI](android/host.cpp) 和[共享 WebDAV 客户端](core/webdav.cpp)。所选证书不会写入配置、应用的证书文件或系统证书库，网页和下一次同步仍按系统证书验证。

[安装版本 23 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52991380378)使用当时的原 APK。Android 14 模拟器通过系统选择器读取 PEM 和 DER，确认预览及拒绝证书后均无文件授权残留。Apache 依次记录创建 201、更新 204、冲突 412、拉取 200。重启应用后保留 90% 缩放和远端书签。错误主机名、未知 CA、终端证书、证书合集和超大文件均被拒绝。

[安装版本 24](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52995407659)用普通 APK 在模拟器上重复了上述检查。接入新读取器后，预览和拒绝证书都能释放临时授权。运行器上的 Apache 仍按顺序返回 201、204、412 和 200。仅本次选择的 CA 未改变后续同步或网页信任。未连接外部部署的 WebDAV 服务。

[安装版本 25](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53004570674)再次验证了证书预览、取消、拒绝及授权释放。Apache 对创建、更新、冲突和读取依次返回 201、204、412 和 200，此次选择的 CA 没有改变后续同步及网页的信任设置。

可在 [Android 界面测试](.github/workflows/android-ui.yml)选择 `build=53003809479` 和 `suite=dav` 复测。[早期运行](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52989684450)在下载目录中没找到 `leaf.pem`。[测试脚本](tests/android_ui.py)现按选择顺序逐份放入样本，并核对传输后的 SHA-256。

[版本 8 的普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52857140862)在 Android 14 模拟器连接运行器上的 Apache WebDAV。创建、更新、冲突和拉取依次返回 201、204、412、200。测试拒绝终端证书、多张证书、超大文件、错误主机名和未知 CA。一次同步使用的证书没有影响后续同步或页面访问，重启后仍能读回远端书签和 90% 缩放。

[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52688320271/job/163058743331)直接安装普通 APK，通过系统文件选择器分别读入 PEM 和 DER 并比对完整指纹。测试拒绝服务器终端证书、多个证书、超大文件和错误主机名，核对取消、恢复系统证书及成功同步后的网页和下一次同步均未继承所选 CA。运行器上的 Apache `mod_dav_fs` 依次记录创建 201、更新 204、拒绝过期写入 412 和拉取 200。冲突时两端各自保留修改，拉取并重启后读回 90% 缩放和远端书签。该测试使用临时回环服务，外部部署和真机仍待验证。

[读取器独立检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52689297227)还覆盖 64 KiB 边界、过期、尚未生效、签发用途不符、混入私钥块、截断和尾随字节。[共享客户端检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52687370595)在 Linux 和 ARM64 运行器上验证单次内存证书、无效输入及恢复默认信任。Android NDK 静态程序和模拟器 APK 分开验证。

### Android 停止加载

在地址栏访问网页后，如果主文档还没有返回响应，底部的刷新按钮会切换成“×”（停止加载）。点它或按系统返回键可以中止这次访问，继续使用原来的页面。如果正在编辑地址，返回键先结束地址编辑。页面进程已退出时，仍需手动选择“重新访问”。

[主文档网络适配](ci/document_stop.py)只公布当前主文档的请求编号。用户操作经[标签管理](android/Pages.java)和[页面服务](android/PageService.java)送到 [Blink 所在的页面进程](android/host.cpp)。取消前核对视图、编号和响应进度，由原来的网络线程移除请求。取消不会撤回服务器已经收到的内容，也不会停止新文档提交后继续下载的图片或脚本。停止与刷新使用各自的按钮，只有一个显示在工具栏中。

[版本 22 的对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52970503464)在服务器挂起请求时只能刷新。版本 23 的[首次测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52972073656)确认连接断开并保留草稿，但系统会将空地址栏的提示“输入网址”报告为文字。[测试](tests/android_stop.py)改为比较同一新标签访问前后的内容。[随后一次测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52973115398)发现按住“停止”期间页面加载完成，松手会误触刷新。分开两个按钮后，[复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52974415637)确认松手没有再发请求，重新点击刷新只发送一次。服务器还确认三个挂起连接均由客户端关闭，两个标签可分别停止，重定向后仍能停止和重新访问。

### Android 页面与进程

`android/Pages.java` 在应用主进程管理标签、当前地址和本次会话的最近访问。四个不可导出的 `PageService` 分别运行在 `:page0` 到 `:page3`，各自只创建一个 MiniBlink 视图。Binder 传递输入、页面状态和[附件管道](#android-保存附件)的写端，画面使用 Android 8.0 起可用的匿名共享内存。切换标签和改变尺寸都会更换画面映射。服务与应用仍共用 UID，页面进程仍有应用的文件和网络权限。

页面服务已连接、浏览内核尚未就绪时，如果服务退出，应用会保留标签和待访问地址，自动重启该服务一次。连续两次失败后，点“重新访问”或输入新地址即可再试。内核已经就绪后，页面进程退出仍需手动恢复。已发送的访问不会重放，未保存的表单和脚本状态无法恢复。

版本 22 的[手动恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52966156109)在一次性模拟器上保留第一个标签的脚本状态，让第二个页面在下载脚本时退出。浏览器保留失败地址，服务器在点击“重新访问”之前只收到一次文档和一次脚本请求。点击后，新页面进程重新获取了文档和脚本，各一次。关闭第二页后，第一页面的脚本状态和进程号不变。确认退出再启动也没有重发这组请求。在 [Android 工作流](.github/workflows/android-ui.yml) 中选择 `suite=recovery` 可复现这项受控测试。它验证了意外退出时用户可以怎样恢复，未复现公网访问时的原生故障。

返回键可能退回前一页或将应用移入后台。菜单中的“退出浏览器”需要确认，确认后关闭所有页面并移除当前任务，再次打开会从主页开始。配置、缩放和书签仍保留。

快速关闭再新建标签时，如果要用的页面服务还没退出，标题会显示“正在等待上一页退出…”。[标签管理器](android/Pages.java)通过 Android 的 [Binder 退出通知](https://developer.android.com/reference/android/os/IBinder#linkToDeath(android.os.IBinder.DeathRecipient,%20int))等待旧进程结束，再绑定同一服务。等待时可以关闭新标签。

### Android 多页稳定性与资源回收

在 [Android 模拟器工作流](.github/workflows/android-ui.yml)中，`suite=stability` 跑四轮，`suite=endurance` 跑十二轮。每轮在第一页之外打开三个动态页面，核对脚本、POST 回执和历史导航，再关回第一页。测试检查宿主和第一页的进程号、网页只加载一次以及每轮点击后的脚本计数。以下数据来自 Android 14 模拟器转译 ARM64 应用，无法据此推算真机内存或排除长时间运行后的增长。

从 `b7f8fb6` 起，Actions 摘要逐轮列出常驻、换出和合计 PSS，并单列主进程与第一页的合计 PSS 和打开的文件描述符数。没有按比例分摊的换出数据时，只列合计。[检查脚本](tests/android_ui.py)在四页时要求主进程各有四条 Cookie 和网页存储线程，关回第一页后只允许保留最初的两条线程。另一次[版本 15 休眠测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52915400137)保留第四页，依次核对了打开四页、休眠三页、重新访问一页和关闭该页，线程总数分别为 8、2、4、2。

[版本 15 四轮采样](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52915384274)共开关 12 个动态标签。初始一页合计 301,943 KiB。每轮关页后，原页面都能继续点击，仍由最初的两条线程处理 Cookie 和存储。表中 PSS 单位为 KiB，文件描述符数是关回一页后的采样。

| 轮次 | 四页合计 | 关页后常驻 | 关页后换出 | 关页后合计 | 主进程描述符 | 第一页描述符 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,062,595 | 125,009 | 166,075 | 291,084 | 132 | 84 |
| 2 | 1,085,346 | 127,206 | 165,506 | 292,712 | 133 | 84 |
| 3 | 1,102,247 | 111,430 | 180,077 | 291,507 | 132 | 84 |
| 4 | 1,091,609 | 110,595 | 179,976 | 290,571 | 133 | 84 |

[版本 14 十二轮采样](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52913441188)累计开关 36 个动态标签。宿主和第一页的进程号保持不变，第一页只加载一次。四页合计 PSS 最高为 1,111,482 KiB，关回一页后为 286,223 至 291,713 KiB。末轮比首轮高 3,696 KiB。这次未采集工作线程和文件描述符，不能用来判断这两项的长期变化。

[版本 14 单轮采样](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52913452748)从一页的 283,248 KiB 增至四页的 1,045,617 KiB，其中常驻 595,698 KiB、换出 449,919 KiB。关回一页后合计 289,421 KiB。三张隐藏位图从 6,778,212 字节压缩至 33,173 字节。同批 ARM64 Linux 运行器上的静态 NDK 程序没有 Activity 和系统服务，单页、四页和关回一页的常驻 PSS 分别为 55,192、94,022 和 55,224 KiB。

### Android 后台脚本内存

从 `4f284d9` 起，文档隐藏 15 秒后，[页面服务](android/PageService.java)请求检查一次脚本内存。切回原页或销毁服务会取消待执行的检查。旋转时短暂断开画面不会单独启动计时。[内核线程](ci/android-heap.inc)再次确认文档隐藏后，若 V8 已用堆或外部内存任一达到 16 MiB，便调用 `LowMemoryNotification` 回收无引用的对象。仍在使用的脚本和表单内容会保留。15 秒和 16 MiB 是当前的调度参数，均不限制页面可用内存。

收到 `TRIM_MEMORY_BACKGROUND` 或更高等级，以及旧系统的 `RUNNING_LOW` 或 `RUNNING_CRITICAL` 时，隐藏页会取消待执行的检查并直接请求回收。单独收到 `UI_HIDDEN` 不会提前回收。Android 14 起系统不再自动发送这些 `RUNNING_*` 通知。[模拟器测试](tests/android_ui.py)通过 `am send-trim-memory` 注入信号。真机在实际内存压力下的通知和恢复耗时待测。

在 Android 14 模拟器上运行 `suite=pageheap`，网页每次点击创建三份各含 1,048,576 个数值的数组，隐藏时解除引用并向回环服务发回执。下表来自普通 APK 的 `MiniBrowserHeap` 诊断。每行记录同一页面进程两次隐藏时的 V8 已用堆和回收耗时。第一次等待 15 秒，第二次注入 `RUNNING_CRITICAL`。四轮都在前台注入过 `RUNNING_LOW`，均未触发回收。

| 测试 | 普通隐藏，字节 | 耗时（毫秒） | 模拟后台压力，字节 | 耗时（毫秒） |
| --- | ---: | ---: | ---: | ---: |
| [第一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52725254258) | 已降至 384,652 | 跳过 | 33,940,268 → 382,912 | 50.093 |
| [第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52725271000) | 38,325,484 → 382,784 | 588.654 | 33,939,548 → 382,912 | 42.235 |
| [第三轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52726806813) | 38,325,484 → 382,784 | 90.855 | 33,939,548 → 382,912 | 19.697 |
| [第四轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52727915107) | 38,325,484 → 382,784 | 222.129 | 33,939,548 → 382,912 | 27.736 |

第二轮普通隐藏时，回收占用了内核线程 588.654 毫秒。这期间切回可能要等回收结束。四轮小首页的已用堆均为 10,996 字节，均跳过主动回收。四轮都确认提前处理压力后没有再次定时回收，恢复后原进程仍在，脚本数组、输入框、画面和点击正常，测试文档只加载了一次。

第三、四轮还做了快速切回测试，离开页面后分别用 8.34 秒和 8.67 秒读到原文档恢复可见的标题，再等 17 秒仍未出现新的堆回收记录。这个时间包含打开标签列表、切换和自动化读取界面的过程，不能当作页面自身的恢复耗时。

第四轮最后按 Home 键返回桌面，等网页报告隐藏后，测试向该页进程注入 `BACKGROUND`。V8 已用堆从 25,550,000 字节降至 383,120 字节，耗时 43.706 毫秒。再次打开应用后，原文档仍能交互。这次验证了收到通知后的处理，系统自行发出通知的时机和频率仍待真机测量。

[安装版本 14 复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52913482142)中，普通隐藏时 V8 已用堆从 38,325,484 字节降至 382,784 字节，注入后台压力时从 33,938,400 字节降至 382,912 字节。提前切回后没有额外回收。按 Home 键后注入 `BACKGROUND`，再回到浏览器，原文档和表单仍能使用。

[旧包对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52724440868)中，网页解除引用后再等 19 秒，页面进程的常驻与换出 PSS 合计也从 281,057 降至 258,872 KiB、从 327,711 降至 295,001 KiB。V8 也会自行回收，进程内存还受系统调度影响。表中的堆变化不能直接折算为相对旧版节省的整机内存。

[多页采样](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52725325067)中，ARM64 转译模拟器上应用及页面的合计 PSS 从单页的 299,577 KiB 增至四页的 1,060,504 KiB（常驻 499,557，换出 560,947），关回一页后为 288,862 KiB。同批独立静态 NDK 程序在 ARM64 Linux 运行器上分别为 55,860、94,759、55,868 KiB。后者没有 Android 界面和指令转译，两组数据都不能预测真机占用。

另一次[四轮多页测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52725343378)累计开关 12 个动态标签。原页进程保留，文档只请求一次，每轮都能继续点击。四页合计 PSS 最高采样为 1,093,427 KiB，关回一页后依次为 289,491、290,049、288,608 和 288,311 KiB。四轮采样覆盖了反复切页和关闭，长期趋势仍待观察。

### Android 后台位图压缩

从 `2d3fcb9` 起，切换标签或把浏览器移到后台后，[页面服务](android/PageService.java)会等 1 秒。如果这期间没有重新连接画面，服务让内核线程尝试无损压缩留在内存里的最后一帧。这个步骤不写文件，也不会主动结束页面进程。需要释放整个后台页面时，仍可手动选择[休眠](#后台标签与动画)。

[画面缓存](android/page-frame.hpp)使用项目已有的 zlib。仅当压缩结果不超过 1 MiB 且不超过原图一半时，才用压缩数据替换原图。压缩失败或节省太少时保留原图。切回时直接还原到新建的共享内存，画面尺寸变化时等待新尺寸的重绘。网页再次绘制后用最新内容替换缓存。

[独立 ARM64 测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52713911325/job/163143171551)逐字节核对 589 × 959 的测试图。原图 2,259,404 字节，压缩后 13,058 字节。测试还覆盖局部更新、尚未显示的修改、连续恢复、尺寸变化、难压缩的数据及两线程同时刷新。[第一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52713473260/job/163141504292)静态测试程序因线程局部存储对齐不足而未启动，复测前将测试对象按 64 字节对齐。

[普通 APK 双页切换](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714045853)在两张带输入框的网页之间切换 4 次。每次都核对中间色块和外侧背景，再点击改变色块，检查脚本计数、表单内容和两个页面进程。每个网址只请求一次。[可见性测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714081830)分别切换标签和返回桌面，两段隐藏期的动画帧计数分别保持在 184 和 354，恢复后继续变化。

下表记录同一组网页在两台独立 Android 14 模拟器上的单次采样。第一张网页保留点击计数，另外三个标签分别执行清单应用。单位为 KiB。合计包含应用主进程和各页进程的常驻及换出 PSS。

| 普通 APK | 单页合计 | 四页常驻 | 四页换出 | 四页合计 | 关回一页合计 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [`45ed34c`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52712504746) | 281,087 | 437,486 | 604,824 | 1,042,310 | 290,195 |
| [`2d3fcb9`](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714059804) | 281,230 | 504,707 | 555,676 | 1,060,383 | 290,189 |

`2d3fcb9` 的三个后台位图共 6,778,212 字节，压缩后共 33,173 字节。仅位图数据减少了约 6.43 MiB。四页合计 PSS 在这两次采样中反而高了 18,073 KiB，跨模拟器的单轮数据不能证明应用总内存下降。[同批 ARM64 静态对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714059804/job/163143151396)四进程的常驻 PSS 为 94,466 KiB，未运行 APK 或这段后台缓存逻辑。真机占用和切换耗时仍待测量。

为分开观察原生堆分配和系统换出，[测试副本](ci/android-test-copy.sh)只推迟 Java 的压缩回调，保留普通 APK 的原生库。选择 `suite=frameheap`，等四页都加载后，在同一组进程里先采样，再允许三个后台页压缩并重新采样。下表单位为 KiB。原生堆取自 Android 14 `dumpsys meminfo` 的 Native Heap 行中 Heap Alloc 一列。整组 PSS 还包含宿主和前台页。

| 测试副本 | 三个后台页已分配原生堆 | 整组常驻 PSS | 整组换出 PSS | 整组合计 PSS |
| --- | ---: | ---: | ---: | ---: |
| [第一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52715380324) | 54,147 → 47,557 | 625,209 → 629,763 | 447,652 → 434,724 | 1,072,861 → 1,064,487 |
| [第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52715393331) | 54,213 → 47,623 | 525,615 → 533,635 | 534,712 → 520,960 | 1,060,327 → 1,054,595 |

两轮后台页原生堆分配均减少 6,590 KiB，前台页原生堆分配不变。两次紧随压缩的采样中，常驻 PSS 都上升，换出 PSS 都下降。进程合计的变动还包含其他分配和系统调度，不能全部归因于位图。

[普通 APK 四轮测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714193025)累计开关 12 个动态标签。每轮回到原页面都能继续点击，最初的文档只请求一次。四页合计 PSS 最高采样为 1,080,134 KiB，关回一页后分别为 290,175、290,387、287,884、285,925 KiB。

[手动休眠测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714131799)使用另一组简单网页。释放三个后台页面后，合计 PSS 从 946,787 降到 299,010 KiB。休眠会丢失这些页面的运行状态。切回休眠标签只显示地址和标题，需要手动重新访问。

### Android 冷启动与显示

版本 22 在一个 Android 14 模拟器上[连续冷启动八次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52961748187)，每次请求一次保存的主页并绘制，八次均未触发自动重试。在另一个模拟器上，[网页存储测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52961771706)重开后成功请求 `/resume`，清理后再次启动，目标站点为空，另一端口的数据仍可读。两次测试都没有复现版本 21 曾发生的启动崩溃，原因仍未定位。

[版本 21 的一次站点存储测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52955823738)首次启动时页面进程退出，自动重试后进入首页，两个标签完成了写入、合并、同步和删除。退出再打开应用时，初次和自动重试的两个页面进程都在内核就绪前退出，网页还未请求 `/resume`。三次报告均为 `Mb132UiThread` 的 `SIGSEGV`，栈中有 `libndk_translation.so`。现有日志无法确认故障地址属于哪个模块，原因未定。

[同一 APK 复测存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52957129436)在新的模拟器上完成重启和 `/resume`，清理后重启读到空值，另一个端口的数据保持不变。独立的 Android 14 模拟器检查[连续冷启动八次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52957144491)，每次只请求一次保存的主页，均未触发自动重试。另一次[四页启动检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52957158607)保留前三个页面进程，连续四次重新创建第四页，回到原文档后仍能点击。同一工作流在 ARM64 Linux 运行器用 NDK 静态程序完成四轮四页渲染和表单回执检查。后者不覆盖 Android Activity 或模拟器转译层。

`8de6889` 的[首次表单测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52815424020)在内核就绪前两次退出，第一次退出后应用自动重试了一次。Android 14 x86_64 模拟器将 ARM64 代码转译执行，两个页面进程的 `RenderThreadImp` 都收到 `SIGSEGV`，栈中均有 `libndk_translation.so` 的 `ndk_translation_HandleNoExec`。日志不足以确定故障源头。测试现在看到“页面已退出”就直接报告失败。

[模拟器测试](tests/android_ui.py)会在结束时读取最近的崩溃记录。[筛选程序](tests/android_crashes.py)按报告进程和应用进程名匹配主程序及四个页面服务。即使服务自动重启后页面正常显示，匹配到的原生崩溃也会在 Actions 中产生警告。日志缓冲区有长度限制，缺少进程名的片段不会归入本应用。

自 `7a9cb53` 起，测试结束时遇到带故障地址的本应用原生崩溃，脚本才在一次性、可调试的模拟器上尝试读取匹配的 [Android 14 崩溃记录](https://android.googlesource.com/platform/system/core/+/refs/tags/android-14.0.0_r1/debuggerd/libdebuggerd/tombstone_proto_to_text.cpp#314)。按应用进程、报告进程、信号及地址核对，只取四行元数据，标注故障所在映射的类别、权限与相对偏移。不上传完整记录或内存内容。地址所属区域本身不能确定崩溃原因。

[启动恢复检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52819775991)在临时副本中让第一个服务主动退出。宿主保留了原标签，自动更换了服务。第二页延迟 55 秒启动，约 62.8 秒后报告就绪。第三页连续两次退出后，应用停止重试。手动输入新地址后，服务在就绪前又退出一次，替代服务只发出一次请求，前两页仍能使用。此检查和[普通包联网检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52819791056)均验证了日志筛选程序能区分截断、交错及复用报告进程号的样例。主动退出不等同于复现首次原生崩溃。

相同 APK 在另一台[模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52816563857)完成了 26 次表单相关请求。[独立冷启动测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52816576980)中，准备阶段和 8 次重启都未触发自动重试，每次重启后主进程和页面进程均已更换。每轮只有一次主页请求，地址、可见标题和页面动画回执均匹配。尚未在真机复核。

[同一 APK 的四页测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52818348703/job/163497464958)在保留前三页的情况下连续四次打开、访问并关闭第四页。四次均使用新的页面进程，主进程及前三页保持不变，回到第一页仍能点击更新计数。另在 [ARM64 Linux 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52818348703/job/163497464288)上执行四轮静态 NDK 程序，每轮检查四页渲染、三个动态 POST 回执及正常退出。这项检查不运行 APK。

`45ed34c` 的[首次冷启动验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52708805701)未通过。准备阶段和第一次重新启动时，页面服务各在就绪前退出一次。两次自动重试都报告了内核就绪。第一次重新启动后，回环服务收到了一次主页请求，但自动化工具在 150 秒内未读到预期的 `Visit-3` 标题，最后一次也没有读到应用控件。系统崩溃记录包含 `RenderThreadImp` 和 `libndk_translation.so`。现有记录无法确定具体原因。

[冷启动测试](tests/android_ui.py)在一次性 Android 14 模拟器上运行普通开发包。`suite=coldstart` 先保存回环主页，核对从另一页面点主页按钮的结果，再完全停止应用并重新启动 8 次。每次检查主进程和页面进程、请求次数、网址、可见标题、网页动画帧回执和屏幕中心像素。失败时还记录窗口焦点和设备唤醒状态。

两次复测使用同一份 `45ed34c` APK，只有[测试脚本](https://github.com/forever-zephyr/my_mini_browser/commit/67c629323767fd391df8f03f4e54f5d9e131a489)更新了。[第一台模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52710825861)和[第二台模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52710841087)各通过 8 次冷启动。每次都更换了两个进程，主页只请求一次，标题、地址、可见状态回执和像素均符合预期。两轮准备和重启期间的自动重试次数均为 0。复测没有重现首次故障，尚不能确认进程退出的原因。

[四标签测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52710853653/job/163132431744)在模拟器上连续打开和关闭第四页 4 次。主进程和前三页的进程保持不变，第四页每次使用新进程，回到第一页后仍能点击并更新标题。同一构建的[静态 NDK 程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52710853653/job/163132430776)在 ARM64 Linux 运行器上通过 4 轮对照，每轮检查四页绘制、三次动态页面 POST 回执和正常退出。模拟器使用 ARM64 指令转译，两种环境都无法确认 Android 真机表现。

[`2d3fcb9` 冷启动回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52714180722)通过同样的 8 次重启，准备和重启期间均未触发页面服务自动重试。

### Android 14 模拟器验证 · 1ef2ec6

普通开发包的[主页冷启动测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653047512)先通过菜单保存回环网址，切换页面后点主页按钮，再完全停止并重启应用 8 次。每轮主进程和页面进程都更换了，地址、标题正确，服务器各收到一次主页请求，自动重试共 0 次。[页面就绪后退出](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652891969)时，另一标签及主进程保持运行，只有用户点“重新访问”才发出第二次请求。

[临时测试副本](ci/android-test-copy.sh)使用相同的原生库，改动 Java 代码并重新签名。[第一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652866919)和[第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652879453)都在首页就绪前主动结束第一个服务，主进程自动换用新服务。第二个服务延迟 55 秒启动，第三个服务连续两次退出后暂停。用户输入新地址后再次允许重试，新网址只请求一次，前两页仍能使用。这验证了恢复逻辑，旧包[偶发启动退出](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650032868)的原因仍未确定。

| 使用的包 | 已验证场景 |
| --- | --- |
| 普通开发包 | [浏览、配置、旋转与输入法](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652918016)、[四页启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652905265)、[关闭后重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652943585)、[后台标签休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653141731)、[可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653196283) |
| 普通开发包 | [双指缩放与平移](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653153095)、[网站数据](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652955867)、[40 份分段脚本文档](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653129316)、[两个公开 HTTPS 页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653184257)、[WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653206416) |
| 临时测试副本 | [延迟退出和取消等待](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652930733)，使用临时回环证书的 [WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653217251) 和 [Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653228453) |

[四轮多页测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652974651)累计打开并关闭 12 个动态标签，初始页面只请求一次，每轮都能继续点击。模拟器内应用常驻和换出 PSS 合计从单页 273,709 KiB 增至四页峰值 1,102,511 KiB，四轮关闭后分别为 288,557、288,971、287,673 和 290,566 KiB。

[原滚动测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52653164751)和[同包复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52654105557)中，快速滑动都移动了 994 个 CSS 像素，末段计时却为零。旧测试在 300 毫秒没有新事件后重新计时。[新测试](tests/android_ui.py)按手势前后的事件数取首末时间戳，仍要求超过 200 毫秒且位移超过拖动距离的 1.35 倍。[第一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52654483441)和[第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52654494858)都移动了 994 个 CSS 像素，耗时分别为 886 和 1,233 毫秒。第二轮相邻事件最长间隔 504 毫秒，超过旧计时窗口。点按停止、嵌套滚动、切页、反向及缩放后滑动均通过。两次旧记录没有逐个事件的时间戳，无法还原当时的完整时序。

模拟器通过 x86_64 系统镜像转译 ARM64 指令。独立的 ARM64 运行器还做了[页面检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52652541574/job/162941705592)，使用静态 NDK 程序。两者都无法代替手机上的安装和长期运行测试。

### Android 14 模拟器验证 · b67566f

#### 双指缩放与平移

在网页上张开双指可以临时放大当前标签的内容。保持指间距离拖动可移动可见区域，合拢双指可缩回。菜单中的缩放比例仍然决定页面布局，双指手势不会改写配置。抬起一根手指后，本次手势结束。继续单指拖动时需要重新按下。

[网页视图](android/Browser.java)在第二根手指按下时取消单指识别和长按计时。两指间距或中心位移超过系统阈值后，[页面服务](android/host.cpp)按相邻两次间距之比绕上一个中心缩放，再把焦点移到新中心。[内核适配](ci/android-scroll.inc)把双指手势交给 Blink 的视觉视口。单指仍可滚动网页中的嵌套区域。

[旧包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52644516562)在张开双指后保持 1 倍。接入手势后，[第一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52645409248)和[第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52645421827)在菜单 125% 下边放大边移动时都偏离了目标，视口原点为 (102, 182)。Blink 合并两类输入时会先平移，再放大。页面在原始倍率下没有足够空间平移，部分位移会丢失。[Android 补丁](ci/elf_revision.py)保留两种操作的先后顺序，仍允许合并连续平移和同一焦点的缩放。

[ARM64 独立程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649589146/job/162931968505)用 640 × 480 的页面核对坐标。围绕 (200, 160) 放大两倍后，视口为 320 × 240，原点为 (100, 80)。放大时同步向右移动 40、向下移动 20，原点为 (80, 70)。两次缩回都回到 (0, 0)。

焦点修正后，[第一次换页](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52647262810)和[第二次换页](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52647273829)都丢失了 125% 菜单缩放。可见范围从 471 × 767 回到了默认的 589 × 959。[Android 适配](ci/elf_revision.py)改用 Blink 单独的布局倍率，避免设备显示比例更新覆盖配置。[修正后的首次验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52648835878)和[复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52648848317)均保留了菜单缩放。

[独立程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52648408642/job/162928371565)还发现新文档的第一段脚本先读到了上一页的两倍倍率，读取宽度触发布局后才变回一倍。[旧包的 HTTP 对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649637949)在正文中读取时已经是 1 倍，因此测试把首个读数移到了文档头部。[同一测试下的旧包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650641378/job/162934819365)首次为 2 倍，随后为 1 倍。[新版](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650629491/job/162934778917)两次都是 1 倍。同一文档通过 `pushState` 改变地址，再用工具栏后退和前进，两次都保留了两倍视觉缩放和 (109, 206) 的位置，服务器只收到一次文档请求。当主视口等待重设倍率时，读取 `visualViewport.scale` 也会更新布局。页面自己的比例约束仍由 Blink 计算。

[模拟器测试](tests/android_ui.py)使用[普通开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649589146)和一次性 Android 14 镜像。[第一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649901506)、[第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649913061)都用[独立输入程序](ci/ime/TestSwipe.java)发送双指事件，核对下列结果。模拟器通过 ARM64 转译运行，不能据此估算真机流畅度或内存。

| 操作 | 可见尺寸（CSS 像素） | 检查结果 |
| --- | --- | --- |
| 在屏幕宽度 37%、页面高度 43% 处放大两倍 | 589 × 959 → 295 × 480 | 原点为 (109, 206)，屏幕上的红色目标与网页点击命中一致 |
| 打开另一标签再切回 | 589 × 959 → 295 × 480 | 第二页未放大，第一页的位置、倍率及一次点击均保留 |
| 单指上移、双指等距拖动、合拢 | 295 × 480 → 589 × 959 | 依次移动到 (109, 288)、(145, 336)，缩回原点，无额外点击 |
| 菜单设为 125% 后边放大边移动 | 471 × 767 → 236 × 384 | 原点约为 (70, 146)，与预期相差不超过 1 个 CSS 像素 |
| 打开新文档 | 471 × 767 | 首次读取与稳定后的临时倍率均为 1，原点和点击计数归零，总计三次文档请求 |

#### 同一 APK 的其他回归

[分段脚本测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650032868/job/162932782793)首次运行时，首个页面服务在内核就绪前收到 `SIGSEGV`，尚未加载测试脚本。主界面显示“页面已退出”和“重新访问”。系统栈包含 `libndk_translation.so` 的 `ndk_translation_HandleNoExec`，与此前第二页启动时的现象相似，原因未定。用同一 APK 在两个全新模拟器里复测，两次都完成了 40 份分段脚本文档的加载和回执。

[冷启动恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52651018394/job/162936056261)只在[临时副本](ci/android-test-copy.sh)中让首个页面服务在内核就绪前退出一次。主进程 3729 等待手动点击“重新访问”，随后用进程 4545 替换 3878，保持一个标签并打开内置首页。第二页延迟启动后用时 65,543 毫秒就绪，两页都能交互。这项测试验证了恢复流程，原生库未改动，启动时偶发退出仍待定位。

[四页休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649972840/job/162932589839)释放三个后台页面后，各进程的常驻 PSS 合计从 543,409 降至 127,707 KiB，换出 PSS 从 419,886 降至 169,624 KiB。两项分开记录，均为这次模拟器采样。

| 环境 | 运行记录 |
| --- | --- |
| 普通包浏览与页面数据 | [单指滚动和惯性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649924104)、[浏览、配置、输入和生命周期](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649936591)、[存储与清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649960789)、[前后台可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650058290) |
| 普通包多页操作 | [第四页重复启动及原生对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649949531)、[休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649972840)、[快速重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650004837)、[故障页恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52649992781) |
| 普通包网络 | [公开 HTTPS 页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650046162)、[分段脚本复测一](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650725843)、[复测二](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650737959)、[WebSocket](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650084122) |
| 临时测试副本 | [延迟启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650068789)、[延迟退出](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650016922)、[带临时证书的 WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650096683)、[Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52650107293) |

### Android 14 模拟器验证 · 2b6c6dc

[普通开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641002361)在 x86_64 模拟器上通过 ARM64 转译执行。测试使用一次性系统镜像，不能据此估算真机的内存占用和启动速度。

#### 快速滑动与点击

系统 [GestureDetector](https://android.googlesource.com/platform/frameworks/base/+/android-14.0.0_r1/core/java/android/view/GestureDetector.java) 只在移动事件中调用 `onScroll`。旧包一次[快速滑动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52638145462/job/162892906444)只从 242 滚到 258 像素。[对照测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52639504313/job/162897499753)省略中间移动事件后，页面停在 1526 像素，点击次数从 1 变成了 2。

[Android 页面视图](android/Browser.java)在识别点击前补上单指抬起时的最后一段位移。长按、第二根手指加入或切换标签后不做补偿。若系统没有启动惯性，只有持续 32 至 200 毫秒、漏掉较大同向位移且达到系统速度阈值的手势会按平均速度继续滚动。最高速度取自系统设置。

[模拟器回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641331309/job/162903613472)在外层和内层各向下滚动了 256 个 CSS 像素。内层横向滚动 171 像素时，外层位置不变。快速滑动后自然滚动了 994 像素，点按停止时只滚动了 287 像素，下一次点按才触发网页点击。切回第一页时位置与点击计数不变。反向拖动后将菜单缩放改为 125%，同样距离的慢拖移动了 205 像素，仅按下和抬起也移动了 196 像素，未误触。

[一次点停测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52639939747/job/162898960703)出现额外点击，另一次[系统快滑命令](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641837224/job/162905299582)只移动了 245 像素，未观察到足够的惯性。Android 14 的 [input swipe](https://android.googlesource.com/platform/frameworks/base/+/android-14.0.0_r1/services/core/java/com/android/server/input/InputShellCommand.java) 在循环内读取实际时间，命令参数不能保证事件间隔。为对照两种手势，[独立测试 APK](ci/ime/TestSwipe.java)用相同时间戳发送四个移动事件，在第 95 毫秒抬起，点停组在 20 毫秒后再按下。另有[缺少全部移动事件的 95 毫秒快滑](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641851173/job/162905349731)，在 125% 下移动了 795 像素，滚动事件持续 798 毫秒，未增加点击。实际设备在负载下的表现仍待核实。

固定输入时间后，[第一轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52642794518)、[第二轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52642806899)和[第三轮](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52642821157)的自然滑动均移动 994 个 CSS 像素。相同的滑动加上点停，分别移动 325、292 和 299 像素，三次都没有误触，随后的普通点按均生效。125% 缩放下省略全部移动事件的快滑分别移动 795、796 和 795 像素。测试程序只安装在一次性模拟器中，[单独的中文输入回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641865845)也通过了。

#### 多页与网络

[中间版本的一次多页测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52640201487/job/162899845824)在第二个页面进程启动时收到 `SIGSEGV`，还没执行休眠。系统栈显示 `Mb132UiThread` 经过 `libndk_translation.so`，缺少可定位到内核源码的 ARM64 栈。此前第四页也出现过[类似现象](#android-14-模拟器验证--12586a6)。后续测试通过，原因仍待查。

[新版四页测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641341893/job/162903649538)休眠三个后台标签后，应用各进程的常驻 PSS 合计从 520,333 降到 125,708 KiB，换出 PSS 从 439,470 降到 167,550 KiB。旋转时没有重新请求已休眠的网页。手动重新访问后保留了 `localStorage`，原有 `sessionStorage` 已清空。

| 测试对象 | 运行记录 |
| --- | --- |
| 普通包浏览与页面数据 | [浏览、配置、输入和生命周期](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641366699)、[存储与清理](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641969977)、[前后台可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641451332) |
| 普通包多页操作 | [第四页重复启动及原生对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641354455)、[快速重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641396326)、[故障页恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641419804) |
| 普通包网页通信 | [公开 HTTPS 页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641440552)、[分段脚本加载](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641431522)、[WebSocket](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641472136) |
| 临时测试副本 | [延迟启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641460678)、[延迟退出](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641408972)、[带临时证书的 WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641483025) 和 [Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52641386062) |

### Android 14 模拟器验证 · 226f0c4

拖动网页可以纵向阅读，在横向列表或宽表格内也能左右滑动。快速滑动后松手会继续滚动。点一下可停止惯性，下一次点按才会触发网页点击。打开菜单、切页、调整窗口或离开应用会结束这次滚动。

[Android 界面](android/Browser.java)按屏幕与位图的宽高比例分别换算位移，保留不足一个像素的余量。松手后的位移由系统 [OverScroller](https://developer.android.com/reference/android/widget/OverScroller) 计算。[页面服务](android/host.cpp)把起点和两轴位移交给 [Blink 手势适配](ci/android-scroll.inc)，同一次滑动只在开始时选择滚动区域。这里实现的是滚动手势，网页的多指触摸、双指缩放和拖放尚未验证。

[旧版普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52636409479/job/162887156119)使用桌面滚轮接口，每次位移都按一个滚轮刻度处理。把手指缓慢向上移动约 240 个 CSS 像素，网页滚动了 5,500 像素。[新版普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52637681366/job/162891376873)在同样的 589 × 959 视口下得到以下结果。

| 操作 | 实测位移（CSS 像素） | 同时核对 |
| --- | ---: | --- |
| 1.1 秒慢拖 | 页面纵向 249 | 屏幕中央显示原先位于下方的红色标记 |
| 嵌套区域内先纵向后横向拖动 | 纵向 250，横向 170 | 外层页面保持在 249 |
| 同样距离快速滑动后松手 | 页面纵向 968 | 滚动事件持续 951 毫秒 |
| 快速滑动后点按停止 | 页面纵向 255 | 第一次点按未触发网页点击，第二次点按计数为 1 |

在第二页滑动后切回第一页，外层位置、内层两个方向的位置和点击计数都保留，服务器只收到两次页面请求。[静态 NDK 程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52637313047/job/162890926820)另在 ARM64 Linux 运行器验证了 7、42、88 像素的连续位移合计 137 像素。结束这次手势后，新的手势只把内层区域横向移动了 51 像素。这些测试均未使用 Android 真机。

### Android 14 模拟器验证 · 33c7700

在一次性 x86_64 模拟器上转译执行 ARM64 开发包。[公开 HTTPS 检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633760248)核对了 example.org 和 IANA 示例域名说明页的标题与地址。以下结果不代表真机上的启动速度、内存占用或输入法兼容性。

| 测试对象 | 运行结果 |
| --- | --- |
| 普通 APK 的日常操作 | [浏览、配置、中文输入和生命周期](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633657319)通过，覆盖旋转与后台恢复、导航、书签重启后读取，以及通过系统文件选择器保存并核对 131,072 字节附件 |
| 普通 APK 的页面服务 | [结束一个进程后重开、退出后启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633736343)、[前后台可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633770110)和[跨标签网站数据](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633723177)通过 |
| 普通 APK 的回环通信 | [WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633797211) 验证文本、二进制消息和正常关闭。[分段传输脚本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633748727)连续收到 40 次应用提交回执 |
| 临时证书副本 | [WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633809688) 通过消息交换。[Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633823791) 创建、更新、冲突、读取分别返回 201、204、412、200，重启后配置仍生效。普通 APK 不包含该证书 |
| 启动延迟副本 | [人为延迟第二页 55 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633783641)后，59,791 毫秒时内核就绪，两个页面仍可操作 |

[普通 APK 第四页检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633685510/job/162878063391)保留前三页，四次新建第四页均完成加载和关闭。从创建到内核就绪分别用时 15,579、6,258、4,412 和 4,010 毫秒。另在 [ARM64 Linux 运行器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633685510/job/162878062840)上用同次构建的静态 NDK 程序完成四轮四进程检查。

[手动休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633699634)前，四个页面和宿主的常驻 PSS 合计 474,364 KiB，换出 PSS 470,085 KiB。休眠三个后台页后分别为 122,430 和 171,132 KiB。选回一个标签时没有新请求，手动重新访问才加载该页。原有 `localStorage` 保留，`sessionStorage` 清空。

#### 快速重开标签

[普通旧包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52631415650)连续重开三次均成功。为了检验退出较慢的情况，`suite=slowexit` 仅在临时测试副本中将第二页的进程终止推迟 9 秒，保持主线程可响应。副本使用原 APK 中逐字节相同的 JNI 库，退出延迟不进入开发包。

[旧版 09b0658 的测试副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52631402134/job/162870416443)在解绑约 1.3 秒后再次绑定同一个进程，随后该进程的 `RenderThreadImp` 收到 `SIGSEGV`。修复后的 [06b6f4d 测试副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52632467528/job/162874061515)连续三次换用新进程。第四次在等待期间按返回键，旧进程退出后没有创建新页，第一页的点击计数继续增加。这项测试不能解释早前首次启动第四页时的偶发退出。

新版 [普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633711569) 和[延迟退出副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633670595)都通过了三次重开。普通包三次操作分别用时 2.07、1.64、2.04 秒，计时到发出新建操作并检查日志为止，不含等待网页加载。副本还验证了等待中按返回键取消。两组均核对了新旧进程、第一页的脚本和回环服务器的请求次数。

#### 网页输入

##### Android 网页剪贴板

聚焦普通网页文本框后，按 `Ctrl+A` 全选，按 `Ctrl+C` 复制或 `Ctrl+X` 剪切选区，按 `Ctrl+V` 或 `Ctrl+Shift+V` 粘贴纯文本。密码框禁用复制、剪切。复制、剪切和粘贴每次按下只执行一次，按住不重复。网页可在 `keydown` 取消快捷键，切换到另一个字段后不会把这次文字粘贴过去。

点进普通网页文本框，点地址栏旁的“编辑”，即可全选、复制、剪切或粘贴。选中部分文字后，复制和剪切只处理选区。点“完成”可返回地址栏。支持这些操作的输入法也可以直接发出命令。密码框只允许全选和粘贴。

一次处理一项纯文本，UTF-8 编码后最多 64 KiB。只取剪贴项里的原始文字，不加载 URI、图片或 HTML。网页可通过 `copy`、`cut`、`paste` 或 `beforeinput` 取消默认操作。取消剪切的删除步骤时，系统剪贴板已有副本，原文保留。触摸按钮和输入法命令均针对当前文本控件，暂不支持富文本编辑区、网页正文选取、网页改写复制内容或脚本直接读写系统剪贴板。

[主窗口](android/Browser.java)在用户操作时访问系统剪贴板。[页面进程](ci/android-editing.inc)核对编辑框，向网页分发本次事件，事件返回后取消对剪贴数据的访问。剪切先将选中文字传回前台标签，系统写入返回后再核对编辑框、选区起点与选中文字，确认未变化才允许删除。切换标签或失去焦点会取消待处理的复制请求。

在 [Android 工作流](.github/workflows/android-ui.yml) 中选择 `suite=shortcuts`、`build=52960935673`，关闭 `public_sites`。[版本 21](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52960464589)收到选区变化后，按 Ctrl+C 没有产生预期的键盘事件。[版本 22](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52961716628)验证了九次组合键。临时输入法连续发出 Ctrl+X 和 Ctrl+V 时，系统剪贴板最初是“测试42”，剪切的“🚀中”会先写入系统再粘贴。页面拒绝操作或焦点变化时会丢弃待处理的结果。最后一次 Ctrl+Shift+V 从带 HTML 的剪贴项取出原始文字，服务器收到“测试42”。

追加的[长按测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52963437557)在第十次按键后核对了原文、选区和系统剪贴板，随后把回车提交产生的 `beforeinput` 误计为剪贴板编辑。按 Blink 对[单行换行命令](https://github.com/weolar/miniblink132/blob/191f82c33fc0ff9ddaeedab90e6406a54a8e76c6/third_party/blink/renderer/core/editing/commands/editor_command.cc#L122-L125)的处理单独检查后，[同一开发包复测](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52964333433)通过。长按 Ctrl+X 时网页只收到一次剪切事件。网页取消剪切后，等候选中文字的粘贴被丢弃。五次剪贴板修改各有一对编辑事件，最后一次回车单独产生 `insertLineBreak` 并提交表单。

在 [Android 工作流](.github/workflows/android-ui.yml) 中选 `suite=clipboard`，关闭 `public_sites`。[版本 20 对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52953292507)用临时输入法选中 `a🚀中b` 中的 `🚀中`，确认系统剪贴板原值后请求复制，网页未收到 `copy` 事件。[版本 21](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52955178603) 在同一选区完成复制、粘贴和剪切。[测试页](tests/android_clipboard.py)还验证了网页取消、字段切换、密码框、忽略多项剪贴内容以及从带有 HTML 的剪贴项中只取纯文本。最终表单提交了“测试42”。测试键盘只比较预设结果，不记录剪贴内容。 [七项默认回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52956782133)另验证了网页取消复制并尝试提供自定义文字时系统剪贴板保持原值，以及网页在剪切的 `beforeinput` 中改选另一处相同文字时两处文字都未删除。

##### 按键和文字的先后顺序

全选、方向键和输入法文字都先排入 Blink 线程。旧版在处理按键时还要经过合成线程，后发的文字可能先写进编辑框。版本 19 在同一队列里向当前页面组件派发按键，再执行后续文字操作。[输入适配](ci/key_modifiers.py)保留网页取消快捷键的能力。Windows 的按键派发路径不变。

在 [Android 工作流](.github/workflows/android-ui.yml) 中选择 `suite=keyorder`、`build=52960935673`，关闭 `public_sites`。[测试键盘](ci/ime/TestKeyboard.java)先输入 `a🚀中b`，再连续 12 轮全选、逐字输入 `river`、向左扩选一个字符并替换成 `X`。最后全选并提交“测试42”。每轮中间都不等待页面重绘。[回环页](tests/android_ui.py)逐次核对 124 个事件的类型、字段值和两个 UTF-16 端点。

版本 18 的[第一次对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52939495837)在第 2 个事件就收到了文字，字段长度从 5 增至 6，全选按下事件还没到达。[第二次对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52939513434)在第 3 个事件收到了文字，按键尚未抬起。版本 19 的[第一次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941068867)和[第二次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52941158920)均按预期完成，输入法最后报告光标在 4，服务器收到完整表单。

##### 选区与中文输入

在 Android 网页输入框里，接入键盘后可用 `Ctrl+A` 全选，用 `Home`、`End` 移到行首或行尾，按住 `Shift` 移动可扩展选区。网页可以取消快捷键的默认行为。输入法也可以调用 `setSelection` 或发出全选命令。位置以 UTF-16 代码单元计数，例如 `a🚀中b` 的长度为 5，选中 🚀 时两个端点是 1 和 3。逆序端点按从小到大处理，不保留拖动方向。

[页面服务](android/PageService.java)随页面状态发回当前编辑框编号、输入类型、选区和组词范围。普通选区通知不含字段正文，密码框不发回范围。只有明确请求复制或剪切时才单次传回选中的文字。切到另一编辑框时，旧连接失效，新连接从当前选区开始。编辑过程中由系统输入法接收位置变化。嵌套批量编辑期间推迟通知，最外层结束后报告最新位置。

在 [Android 验证工作流](.github/workflows/android-ui.yml) 中选择 `build=52960935673`，关闭 `public_sites`，分别运行 `suite=selection` 和 `suite=ime`。[版本 17 对照](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52932232712)在输入 `a🚀中b` 后按全选，网页未收到快捷键，光标仍为 5。[版本 18](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935120287)同时检查网页实际选区和[测试键盘](ci/ime/TestKeyboard.java)收到的系统通知。网页取消第二次全选时仍可追加文字。批量编辑时，网页已选中 1 到 4，键盘仍显示 1 到 1，直到外层结束才收到 1 到 4。

[组词与提交](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52935133883/job/163887305154)中，拼音 `ceshi` 的组词范围是 0 到 5，换成“测试”后是 0 到 2。确认候选后组词范围清空。回环服务器实际收到“测试42”。测试键盘只在一次性模拟器里安装，退出测试时恢复原输入法并移除测试包。

[同类输入框切换](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52937549787)先在第一个文本框中写入“测试42”，再切到预选了 🚀 的第二个文本框。键盘的新连接以 1 到 3 为初始选区，输入 X 后第二个框变成 `aXb`，光标在 2。切回来时，第一个框的原文未变，光标恢复到 4。最后提交的仍是第一个框的文字。

`deleteSurroundingText` 按 UTF-16 单元计数。输入法调用 `deleteSurroundingTextInCodePoints` 时，[页面服务](android/PageService.java)通过 [JNI](android/host.cpp) 将范围交给 [Blink 的码点删除接口](ci/android-editing.inc)。文字、组词、按键和提交操作会核对当前输入连接、标签和焦点。多个码点组成的表情仍可能被分开删除。

[旧包的系统输入法测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52632905103/job/162875479598)在“测试42”后插入“🚀𠮷”，把光标留在二者之间。请求向两边各删一个码点后，两个字符仍在。修复后的 [ARM64 独立测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633220820/job/162877270481)记录到网页值依次变为“测试42🚀𠮷”“测试42𠮷”和“测试42”。

[新版普通 APK](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52633657319/job/162877973412)通过独立的[测试键盘](ci/ime/TestKeyboard.java)完成组词、候选替换、退格、插入和双向删除。网页显示“测试42”，提交后回环服务器收到相同的 UTF-8 内容并返回 HTTP 200。

### Android 14 模拟器验证 · 09b0658

以下检查在临时 x86_64 模拟器上运行 ARM64 开发包。真机的启动、输入、文件选择和内存表现仍待验证。

| 测试对象 | 结果 |
| --- | --- |
| 普通 APK | [浏览、附件、配置、中文输入及界面重建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622392263)、[故障恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622405539)、[网站数据](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622380493)、[手动休眠](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622417848)和[页面可见性](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622891556)通过 |
| 普通 APK 联网 | [公开 HTTPS 网页](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622460986)通过。回环服务器完成 [WS 通信](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622909342)和 [40 次动态页面加载与提交](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622940249) |
| 加入临时证书的测试副本 | [Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622431484) 和 [WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622447818) 通过，普通 APK 未加入这张证书 |
| 人为延迟第二页的测试副本 | [延迟 55 秒](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622927002)后，第二页在 62,435 毫秒时报告内核就绪 |

[单独启动第四页](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52622874734/job/162841629675)时，前三个页面进程保持不变，第四页四次启动到内核就绪分别为 3,797、3,833、2,988 和 2,747 毫秒。四次都完成访问和关闭，仍需跟踪下方记录的偶发退出。

### Android 14 模拟器验证 · 12586a6

**第四页启动曾失败。** [扩展休眠回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52617596882/job/162823582104)中，第四个页面服务已连接，尚未报告内核就绪，`Mb132UiThread` 收到 `SIGSEGV`。主界面显示“页面已退出”。当时还没有执行休眠、旋转或请求第四页网址。模拟器的系统栈包含 `libndk_translation.so`，没有足够证据定位到某个内核函数或判断真机是否受影响。

[相同 APK 和测试的复跑](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52618665067)完成了全部操作。选中休眠标签并切换横竖屏后，四项标签、地址和原有进程仍在，服务器没有收到重复请求。手动重新访问后，脚本能读回 `localStorage` 中的草稿，原 `sessionStorage` 标记已消失。这次复跑没有改动应用，不能据此判定启动问题已修复。

在 Android 模拟器工作流选择 `suite=tabstart` 可单独检查第四页启动。[模拟器专项测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52619189794/job/162829028140)保留前三页，连续四次新建、访问并关闭第四页。四个不同进程从创建标签到报告内核就绪分别用了 3,071、3,263、2,545 和 2,490 毫秒，均早于目标网页加载。前三页进程没有更换，第一页的像素和点击计数通过检查。测试没有执行休眠和旋转。

[同批静态 NDK 程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52619189794/job/162829028369)在 ARM64 Linux 运行器上独立执行四轮，每轮新建四个进程，核对三个动态页的 POST 回执、四页绘制和退出状态。它没有运行 APK 或 Android 服务，不能据此排除真机问题。

[普通开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52615582355)通过浏览、附件、配置、中文输入、旋转和后台恢复检查。同一包还通过了[公开 HTTPS 页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52615656267)、[故障恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52615612881)、[跨标签存储](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52615597006)和[后台动画](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52615627847)测试。

普通包通过了 [WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52616715102) 中文和二进制消息交换，并在[分段脚本测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52616755740)中连续完成 40 次动态页面加载和提交。带临时证书的测试副本通过了 [WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52616728945) 和 [Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52616743641)。服务器依次收到创建、更新、冲突和读取，返回 201、204、412 和 200，拉取的配置在重启后仍生效。[慢启动测试副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52616768450)人为延迟第二页 55 秒，62,003 毫秒后该页内核就绪，两个标签均能操作。

[手动休眠测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52615567827)打开四页，先取消并确认所有进程仍在，再休眠三个后台标签。三个页面服务退出，四个标签仍在，前台页的点击计数继续增加。选回第三个标签时服务器没有收到请求，点“重新访问”才收到第二次请求，且只重建了这个标签的页面服务。另一次确认期间，后台页通过 `history.pushState` 更改了地址。确认后它仍保留新地址和原进程。

以下数值按“四页运行 → 休眠三个后台标签”列出，均使用同一 APK。后两次还验证了横竖屏切换和两种网页存储的行为。

| 完成休眠的测试 | 常驻 PSS（KiB） | 换出 PSS（KiB） | 合计（KiB） |
| --- | ---: | ---: | ---: |
| [首次](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52615567827) | 448,204 → 123,516 | 500,596 → 170,182 | 948,800 → 293,698 |
| [扩展复跑](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52618665067) | 371,681 → 122,844 | 555,547 → 168,578 | 927,228 → 291,422 |
| [共用前三页启动步骤后](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52619201616) | 576,402 → 126,235 | 385,369 → 167,938 | 961,771 → 294,173 |

这里用三个简单页面验证释放效果。[多页内存测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52615640765)用三个动态清单页，四页合计 1,057,875 KiB，关闭三页后为 290,927 KiB。同批静态 NDK 程序在 ARM64 Linux 运行器上的四进程常驻 PSS 为 94,662 KiB。这些数据都不能代表 Android 真机的占用。

### Android 14 模拟器验证 · f905bd3

[普通开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52612791866)通过浏览、配置、附件、中文输入、旋转及后台恢复检查。另已通过[故障恢复和退出重开](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52612809225)、[公开 HTTPS 页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613602618)、[分段脚本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613678759)和 [WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613635237)。[WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613651361) 和 [Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613664905) 使用带回环证书的测试副本。[慢启动测试副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613701780)给第二页加入 55 秒延迟，页面服务在 60,411 毫秒后就绪。

[四轮稳定性测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613619778)保持第一页运行，累计打开并关闭 12 个动态标签。每轮关回一页后的合计 PSS 依次为 288,397、288,289、284,590、286,518 KiB。四页峰值为 1,109,752 KiB。

#### 如何看多页内存

选择 `suite=memory` 可在临时模拟器打开一页，再打开三个运行清单应用的标签，最后关回一页。[界面测试](tests/android_ui.py)按进程读取 `dumpsys meminfo`，核对原页面进程、像素和点击计数。Android 14 的 [Debug.MemoryInfo.getTotalPss](https://android.googlesource.com/platform/frameworks/base/+/android-14.0.0_r1/core/java/android/os/Debug.java#392) 包含按比例分摊的换出量。下表中常驻部分按 `TOTAL PSS` 减 `TOTAL SWAP PSS` 计算。本文此前记录的模拟器合计 PSS 均使用系统报告的总数。

| APK 与测试 | 一页合计 KiB | 四页常驻 KiB | 四页换出 KiB | 四页合计 KiB | 关回一页合计 KiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| [ae9f364](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613159321) | 309,961 | 525,374 | 529,230 | 1,054,604 | 290,268 |
| [f905bd3](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613175387) | 281,056 | 558,913 | 500,330 | 1,059,243 | 287,009 |

两次四页采样相差不到 1%，不能据此认定暂停合成节省了内存。两次测试都在 x86_64 模拟器转译 ARM64 应用，包含 Activity 和四个页面服务，系统换出量会随负载变化。

同一工作流另在 ARM64 Linux 运行器上用[静态 NDK 程序](tests/android_native_memory.py)各开四个页面进程。等三个动态页面完成 POST 和历史导航后读取各自的 `smaps_rollup`，最后核对标题、中心像素和正常退出。四个进程的常驻 PSS 合计分别为 [94,799 KiB](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613159321/job/162808350467) 和 [94,770 KiB](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52613175387/job/162808405606)。该对照使用 640 × 480 视图、运行器字体和静态链接，未运行 APK、Activity 或 Android 系统服务。两组测量都无法给出真机占用或单独的转译成本。复测需在构建的中间产物到期前下载 `page-check`，保留期为三天。

### Android 14 模拟器验证 · ae9f364

[普通 APK 界面回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608064998)分四组验证浏览和附件、配置读写、旋转和后台返回、中文输入。[故障恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608079429)检查一个页面退出后另一个页面能继续操作、故障页能重开，退出浏览器后也能重新启动。[公开 HTTPS 页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608178268)和 [WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608092118) 使用同一开发包。[分段脚本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608133552)连续加载 40 份文档，服务器收到 40 次正确回执。

[WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608105709) 和 [Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608121944) 用带回环证书的临时副本验证。[慢启动测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608164092)在另一份测试副本中将第二页内核线程延迟 55 秒。从创建到内核就绪共 64,395 毫秒，之后两页均可操作。该时间包含人为等待，不能用来估计真机启动速度。

[四轮多页检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52608149874)使用普通 APK，保留最初的页面，累计打开并关闭 12 个动态标签。宿主和第一页的进程号未变，第一页只向服务器请求一次，每轮关页后都能继续点击。宿主与页面进程合计 PSS 初始为 283,990 KiB，四页最高采样为 1,102,432 KiB。每轮关回一页后分别为 287,877、288,700、288,044 和 290,715 KiB。这是 x86_64 模拟器转译 ARM64 应用的采样，仍需在 ARM64 真机测量。

### Android 14 模拟器验证 · 2740f32

[上一版首次启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52598132435)耗尽 45 秒后显示“页面已退出”，当时尚未进入故障恢复测试。[Pages.java](android/Pages.java) 现在给旧进程退出与服务连接合计 45 秒，另给内核启动 90 秒、内置首页加载 30 秒。超时提示会指明阶段，启动日志记录槽位及从创建起的耗时。页面服务意外断开时仍显示“页面已退出”。

[普通 APK 故障恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52599965989)验证了第二页退出、第一页脚本继续运行、第二页重开后再次收到请求、取消退出、确认退出和重新启动。[界面回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52599976269)覆盖浏览、文件选择器、中文输入、配置恢复、旋转和后台返回。[公网检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52599990017)核对 example.org 和 IANA 的地址和标题。[分段脚本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52600044490)连续完成 40 次加载及 POST 回执。

[Apache WebDAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52600004550) 和 [WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52600030310) 使用带临时回环证书的测试副本。[WS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52600016054) 使用原始开发包。模拟器通过 ARM64 转译执行应用，结果不能代表 ARM64 真机的性能或兼容性。

[慢启动检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52601234203)使用 `suite=startup`。[最初的测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52599941190)因模拟器拒绝暂停进程而中止。现在 [ci/android-test-copy.sh](ci/android-test-copy.sh) 核对构建来源后生成不发布的 `testOnly` 副本，逐字节核对 JNI 库，仅在第二页的内核线程中加入 55 秒等待。超过 45 秒时界面仍提示正在启动，创建后 79,857 毫秒内核就绪。宿主和两个页面进程均保留，两页各请求一次，第一页仍能点击。耗时包含人为等待。脚本调整后的 [DAV](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52601247730) 和 [WSS](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52601261502) 也分别通过复测。

[四轮压力检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52599953892)保留第一页，另开再关闭 12 个动态页面。宿主和页面的合计 PSS 首次为 304,653 KiB，四页时最高采样为 1,104,421 KiB。每轮关回一页后分别为 287,232、287,701、287,175 和 289,863 KiB。首个页面仅请求一次，四次点击均能继续更新计数。

### 十二轮长测 · 8de7d69

[长时间开关标签](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52597996700)使用已修正管道、尚未拆分启动限时的上一版普通 APK。选择 `suite=endurance`，每轮打开三个动态页面，再关回原有一页。共收到 36 次正确的 POST 回执，第一页只请求一次。宿主和第一页的进程号始终未变，每轮关页后仍能点击并更新原脚本计数。

| 轮次 | 四页合计 PSS（KiB） | 关回一页（KiB） | 轮次 | 四页合计 PSS（KiB） | 关回一页（KiB） |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,056,982 | 288,879 | 7 | 1,107,326 | 291,844 |
| 2 | 1,086,071 | 290,101 | 8 | 1,111,124 | 292,322 |
| 3 | 1,100,452 | 289,841 | 9 | 1,109,932 | 292,910 |
| 4 | 1,098,306 | 291,433 | 10 | 1,107,457 | 293,432 |
| 5 | 1,109,689 | 291,733 | 11 | 1,107,076 | 292,762 |
| 6 | 1,112,736 | 292,417 | 12 | 1,107,314 | 292,791 |

最初一页为 283,717 KiB，四页时最高采样为 1,112,736 KiB。末轮关页后比首轮多 3,912 KiB。这次测试能确认多次开关后仍可操作，无法据此排除更长时间的内存增长。

### 早期多进程版的模拟器验证

[首次多进程压力测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52588519655)使用 `e12e05b`，在启用 ARM64 转译的 Android 14 模拟器上同时保留四个页面，统计宿主和各页进程的 PSS 合计。四轮动态页面的峰值采样最高为 1,101,221 KiB，关回一页分别为 287,925、288,312、288,301 和 288,313 KiB。首个页面只请求一次，四轮都能继续点击。此数据不代表真机，四页峰值和长期占用仍需优化。

使用 `17932f6` 的普通 APK，[故障恢复](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52592153655)在第二页进程终止后保留宿主和第一页，重新访问时服务端再次收到请求。取消退出后页面仍可用，确认退出后所有页面进程结束。立即重开只出现一个新标签，重新加载和点击均通过标题及像素检查。

[浏览、中文输入、配置恢复和生命周期](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52592167114)包括系统文件选择器保存并核对 131,072 字节、横竖屏和后台返回。[公网检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52592179807)核对了 example.org 和 IANA 的地址及标题。[WebDAV 测试副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52592193463)连接运行器的 Apache，完成创建、更新、冲突保护、拉取和重启后读回。

[四轮动态页面测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52592137983)首次打开一页的合计 PSS 为 279,610 KiB，四页最高采样为 1,096,600 KiB。每轮关闭三个标签后分别为 288,671、289,084、287,834、288,353 KiB。第一个页面只请求一次，四次点击计数连续。可用 `suite=stability` 重测四轮，或用 `suite=endurance` 连续测试十二轮。两者均使用临时模拟器。

### 历史验证和实现细节

**关闭标签的稳定性仍在验证。** 在 [Android 14 生命周期作业](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52559707481/job/162623385501)中，`b9b8067` 经过旋转、后台恢复和打开四个标签后，关闭标签时渲染线程访问已销毁的互斥锁，导致整个应用退出。模拟器报告的调用栈只显示系统和 ARM64 转译层，无法确认触发异常的具体调用。相同开发包在[另一轮测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52559565676)中成功开关了 12 个动态页面，原页面的脚本计数和进程仍保留。

[ci/android_teardown.py](ci/android_teardown.py) 在运行器的 Android 内核副本中修正两处并发问题。视图等宿主和合成服务都完成关闭后才投递一次释放任务。合成客户端和服务端使用同一把锁登记和解除双向引用。[独立 ARM64 程序](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52564828386/job/162642237235)通过 `--tab-cycles` 反复创建页面，等待绘制到指定像素后再关闭，连续 24 次后点击首个页面，标题更新为 `Retained-42`。

[普通 APK 动态页面压力测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52565356375)保留第一个页面，在另外三个标签中打开清单应用，再逐个关闭。四轮共关闭 12 页，进程号不变，首个文档只请求一次，像素和点击计数都通过检查。首次打开一页时进程 PSS 为 250,438 KiB，四轮恢复到一页后分别为 311,488、319,763、326,419、328,668 KiB。采样来自带 ARM64 转译的 Android 14 模拟器。末轮高于首轮，需要更长时间的测试才能判断增长是否持续。

[配置恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52566671633/job/162647700866)通过系统选择器导出配置，仅在全新模拟器上卸载本次测试应用，逐字节核对下载目录中的配置，再安装同一个普通 APK。首次启动检查默认缩放 100%，导入并重启后检查 125% 和书签复访。此前使用 `pm clear` 的[一次测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52565308339/job/162642896107)在清理后未启动新进程。

[WebDAV 界面测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52566268395)与 [Linux CLI](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52566290324) 共用临时 Apache `mod_dav_fs` 服务的启动代码。Android 从菜单推送 125% 和 150% 的配置，核对服务端文件和 HTTP 201、204。服务端另行修改文件后，旧版本写入收到 412，两端内容均保留。用户界面确认拉取后收到 200，重启时显示 90% 和新书签。

上面的早期 WebDAV 界面测试与 WSS 测试都使用带临时回环 CA 的 `testOnly` 副本。当前 `dav` 作业直接安装[普通开发包](#android-webdav-同步)，由用户界面选择公开 CA。`wss` 仍比对 Java 源码和应用清单，逐字节核对并复用开发包的 `libmmb.so`，仅在测试副本中增加运行器的短期回环证书。副本不上传为产物，也不修改系统证书。

[中文输入法回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52566671633/job/162647700932)在全新的 Android 14 模拟器中安装独立测试键盘，通过系统 `InputConnection` 对开发浏览器的普通文本框执行固定编辑。页面逐步显示 `ceshi`、`测试`、`测试43`、`测试4`、`测试42`，提交后 HTTP 服务核对 UTF-8 参数。键盘没有网络或存储权限，不读取输入框内容，不打进浏览器 APK，测试结束后恢复原输入法并卸载。独立 NDK 测试覆盖 Blink 编辑接口，模拟器覆盖系统输入通道，两者均未验证真机日常输入法。

[生命周期回归](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52565308339/job/162642895788)和[第二次验证](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52566671633/job/162647700506)用屏幕中心像素和 JavaScript 计数核对横竖屏切换、后台恢复和四个标签的增删。服务端只收到一次原页面请求，切回时点击计数继续到 5。此前[旧版旋转测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52550666914)会丢失未提交的网址。现在 Activity 重建时只给同一标签恢复草稿和选择范围，不写入配置或系统保存的 Bundle。进程退出后不恢复草稿。

`core/frame.hpp` 为每个视图保留一份完整画面，合并变化区域。多进程版本由 `android/shared-frame.inc` 将变更写入共享帧，再按 Android 位图行跨度复制到前台。切换页面或重建画面时完整刷新。尺寸不符时保留待复制内容。[两种架构的组件检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52551704450)覆盖了部分刷新和调整尺寸。`60c00d8` 的一次模拟器采样中，一页、四页、关三页后的进程 PSS 分别为 260,972、301,883、292,451 KiB。单轮数据不能说明长期占用。

早期的 `ffa6575` 开发包点击普通网页文字可能退出。离屏视图现已取消桌面输入法专用的光标矩形计算，并使用系统中可用的默认字体。点击可编辑输入框时按 Blink 报告的字段类型请求键盘。Java 通过 JNI 传递 UTF-8 字符串，Blink 线程处理组词、提交和删除。密码框使用密码输入类型。

[Android 62506c8 开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52537677850)通过七个 JNI 入口核验及独立 ARM64 表单测试，网页依次收到拼音组词、中文替换、提交、删除和最终文本“测试42”。[Android 14 模拟器](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52538081010)验证启动、点击、书签重启、滚动、键入和退格，服务端实际收到 `/submit?q=mmb42`。随后验证前进后退，访问尚未接通的端口，接通后按“重新访问”成功加载，再查看并清空最近访问。模拟器通过 ADB 键盘事件输入英文，中文输入法和系统文件选择器仍需在真机验证。

`android/Browser.java` 使用系统控件和位图视图。地址栏访问 HTTP(S)，底栏支持前进、后退、主页、刷新和菜单。长按网页输入位置可调出键盘。菜单可管理书签、主页和缩放，通过系统文件选择器导入导出，或使用 HTTPS WebDAV 文件地址同步。配置文件不含网站数据和密码。网页和默认同步使用[内存中的系统信任根](#android-网页的系统证书)。

`android/host.cpp` 在页面服务的独立线程运行 MiniBlink。关闭标签时解除服务绑定，旧服务的回调不会投递给重新打开的页面。Activity 重建不保留旧的 Java 界面引用。浏览器和 C++ 依赖静态链接进 `libmmb.so`，Android 平台通过 JNI 加载它。仅允许 libc、libm、libdl、liblog、libandroid、libjnigraphics 系统库。APK 和 JNI 动态库不使用 UPX。开发包使用隔离包名 `org.minibrowser.mmb.dev` 和单次 CI 临时签名，不可用作正式升级包。

### Android 页面生命周期诊断

每次页面服务启动前，主进程创建一份独立的 64 字节匿名共享记录。页面进程进入 JNI 后写入自己的 PID，并依次记录系统证书映射、Cookie 与本地存储通道接入、`mbInit`、网页视图创建、消息循环、视图销毁和 `mbUninit`。阶段与结束状态共用一个原子字，阶段只能前进；首次显式异常和正常退出互斥。记录不包含网址、Cookie、网页内容或配置。信号中止可能来不及写入失败阶段，但已经完成的最后阶段仍留在共享页中。

首次启动失败仍只自动重试一次。自动重试把诊断写入 Logcat；连续两次启动失败、启动超时或已经就绪的页面意外退出时，错误页追加页面 PID、最后阶段和可用的失败阶段。正常关页、休眠和主动退出会关闭宿主描述符，不显示诊断。每次重试和用户重新访问都会创建新记录，旧进程不能覆盖新页面的状态。本机制只提高可定位性，页面服务仍共用应用 UID；启用 `isolatedProcess` 前还需把页面网络代理到宿主。

### Android 页面匿名共享内存

页面内核不再接收 `getCacheDir()` 路径，也不再设置 `TMPDIR`。Android 专用内核补丁在 `mbInit` 前接收三个进程内回调：创建匿名区域、把区域保护收紧为只读，以及核对区域大小。宿主使用 API 26 的 `ASharedMemory` 实现这些回调，继续保留 Chromium writable/read-only 双句柄的转换语义。一旦 APK 注册回调，创建失败会直接让内核初始化失败，不会回退为页面进程可访问的临时文件。独立 ARM64 `page-check` 没有注册回调，仍使用原有 POSIX 临时文件路径，因而不依赖 Android 平台动态库。

生命周期回归会从页面 PID 的 Logcat 核对第一次实际匿名分配。这个改动只移除了页面进程对应用目录的直接依赖；页面加载器目前仍直接创建网络连接，所以清单尚未启用 `android:isolatedProcess`。

[Android 宿主检查](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53103458050)编译了 Java、DEX、JNI 和原生宿主，并在 ARM64 运行器验证记录大小、阶段单调、失败只记一次、正常/失败互斥及损坏记录拒绝。[重链构建](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53103655568)通过 APK 对齐、签名、依赖和页面检查。[启动故障副本](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53104445784)在 native 入口前先后结束四个页面进程，宿主均读到“尚未进入原生入口、最后阶段为宿主创建记录”；55 秒人工延迟的页面在 59,877 毫秒内就绪。连续两次失败停止自动重试，用户重新访问后只向新进程发送待访问地址。

[恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53104460690)结束已经就绪以及正在下载脚本的页面进程，界面核对实际 PID 和“运行消息循环”，保留其他页面，只有点击“重新访问”后才再次请求文档与脚本。[八次冷启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53104486165)每次只请求一次保存的主页且自动重试数为零；[生命周期](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53104475820)继续通过旋转、后台恢复和标签释放；[第四页启动](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53104505945)使用四个新页面进程逐次加载并释放，前三页进程和原文档保持不变。[三端指纹预检](https://github.com/forever-zephyr/my_mini_browser/actions/runs/53104518347)确认宿主探针头文件不改变内核链接指纹。以上均为 Android 14 x86_64 模拟器上的 ARM64 转译验证，不代表真机结果。

[配置恢复测试](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52548430869/job/162584112105)使用 Android 系统文件选择器导出 `profile.mmb`，对比文件中的书签和 125% 缩放。只在新建的 Actions 模拟器上清除临时应用数据，确认缩放回到 100% 后，选择同一文件导入。重启进程后缩放仍为 125%，点击恢复的书签可以重新加载测试页。此测试未连接真机或远端 WebDAV 账户。

[Android 宿主检查](https://github.com/forever-zephyr/my_mini_browser/actions/workflows/android-host.yml) 编译 Java、DEX、清单、JNI 和共享配置代码。完整链接另由内核工作流完成，检查依赖、16 KiB 对齐和签名。源码检查、内核运行、APK 安装和真机操作是不同的验证步骤。当前尚无真机验收结果。

网页 HTTPS 检查使用临时生成的回环证书。传入 `MMB_CA_FILE` 时必须读取页面并验证脚本结果，移除该信任文件后必须收到 TLS 证书告警且服务端不能收到 HTTP 请求。Win32 的自动检查超时后以失败码退出。网页和 Worker 不需要嵌入程序私有的查询、调试或模拟 Web API 脚本，构建时取消这些注入，并限制 curl 页面请求与重定向为 HTTP(S)。

[Windows 52508253270](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52508253270)（`89d1e65`）通过真实 HTTP、可信 HTTPS、未知 CA 拒绝、页面原生接口隔离及配置回归。压缩前 70,265,856 字节，压缩后 27,951,616 字节，已在两种状态重复导航。[开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52508253270/artifacts/18139805755) 的 ZIP SHA-256 为 `3564844ae6c04888a918ef2206b9823bc091f68f8d43c2e257dcc81aea313586`，保留至北京时间 2027-01-05 19:16。旧包仅用于追溯。Linux 的[静态离屏页面](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52507037938/job/162446595115)已通过真实脚本和绿色像素检查，同轮 CLI 正文未通过。

[Linux 52509212342](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52509212342)（`23168f9`）的静态 CLI 通过脚本标题、绿色像素、正文、版本、帮助、终端颜色、配置、回环 HTTP 和 HTTPS 及拒绝未知 CA 的检查。UPX 压缩后重测通过，程序为 43,349,360 字节。[开发包](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52509212342/artifacts/18139831477) ZIP 的 SHA-256 为 `400feb7b952c1c712c55751e5943d815289ca62c19e2d32f5267ee650bd1ab13`，保留至北京时间 2027-01-05 19:20。

[Linux 全量 52510738891](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52510738891)（`9897c3a`）通过全部 24 项作业。移除无需分发的符号后为 90,218,824 字节，UPX 后为 34,061,552 字节。链接产物无 ELF 解释器或 NEEDED 项，压缩前后两轮功能回归通过。ZIP SHA-256 为 `6b7b523bbb3399c56002cb400c2ab157a00575d85ed47368e995d950af34da4a`。

[Android 重链 52512668767](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52512668767)（`3a11be1`）链接了 `libmmb.so`，检查了六个 JNI 入口、系统库依赖、加载段地址与文件偏移、APK 对齐、签名及包名。APK SHA-256 为 `3b5d1216f2062ef1956eafe7b85d3a243d550b6ee04a25d08b9452f7446b7acb`，ZIP SHA-256 为 `9becd1ca35dd24577f1a5721a8856c8cfdb5093d9e785a18e12f204aea611038`。静态 NDK 程序在 ARM64 Linux 运行器通过离线标题与像素、HTTP、可信 HTTPS 及未知 CA 拒绝测试。独立的 `android-ui.yml` 使用临时 Android 模拟器，输入 `build` 为已通过的 APK 工作流运行号。此流程只操作 Actions 模拟器。

[Android 全量 52512730515](https://github.com/forever-zephyr/my_mini_browser/actions/runs/52512730515)（`3a11be1`）全部 24 项作业通过，含 20 个源码分片和 ARM64 静态页面验证。表格中的 APK SHA-256 为 `9398fd4e1de8307adcf58eb26791e813839b2319bedf4f17ebef1c46e00ca9e3`，ZIP SHA-256 为 `a25bf5b713511ba89a5aeb6fcf2156dab8388915961a90f2a41e523472b6148c`。

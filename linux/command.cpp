#include "command.hpp"
#include "../core/site_files.hpp"
#include <cstdlib>
#include <ctime>
#include <iostream>
#include <optional>
#include <unistd.h>

namespace mini {
namespace {
bool debug, color;
std::string env(const char* name) {
    auto* value = std::getenv(name);
    return value ? value : "";
}
fs::path default_path() {
    fs::path dir=env("XDG_CONFIG_HOME");
    if (!dir.is_absolute()) {
        dir=env("HOME");
        if (!dir.is_absolute()) throw std::runtime_error("Set HOME or provide --config FILE");
        dir/=".config";
    }
    return dir/"my-mini-browser"/"settings.mmb";
}
int number(std::string_view value, int low, int high) {
    int n{};
    auto result=std::from_chars(value.data(),value.data()+value.size(),n);
    if (result.ec!=std::errc{} || result.ptr!=value.data()+value.size() || n<low || n>high)
        throw std::runtime_error("Numeric argument out of range");
    return n;
}
std::string url(std::string_view s) {
    auto normalized=address(s);
    if (normalized.empty()) throw std::runtime_error("Use an HTTP or HTTPS address");
    return normalized;
}
constexpr auto usage=R"(用法  mmb [选项] [网址]
  网址                        省略协议时使用 HTTPS，默认输出页面正文
  --title                     只打印页面标题
  --download 文件             保存服务器附件，默认关闭，最多 16 MiB，不覆盖已有文件
                              仅与网址或 --open-home 一起使用，不能同时提取标题或正文
  --timeout 秒                加载时限 1 到 300 秒，默认 30
  --require-landlock          无 Landlock ABI 3 时拒绝加载，默认尽量启用并在不可用时警告
  --allow-tcp-port 端口       限制页面出站 TCP 目标端口，可重复，范围 1 到 65535
                              默认不限，指定后要求 Landlock ABI 4，不限制地址、UDP 或宿主同步
  --tcp-only                  页面只新建 TCP 网络套接字，默认关闭，要求 Linux x64 seccomp
                              DNS 也走 TCP，限定端口时需另允许 53，宿主同步不受影响
  --allow-ip 地址或网段       只允许网页与 WebSocket 连接指定的 IPv4、IPv6 或 CIDR 网段
                              默认不限，可重复，最多 64 个不同规则，网段主机位须为零
                              按解析出的 IP 判断，不限制 DNS 查询和宿主 WebDAV
  --wait-ms 毫秒              主文档就绪后等待脚本更新，默认 0，范围 0 到 60000
                              等待时间计入加载时限
  --config 文件               默认 $XDG_CONFIG_HOME/my-mini-browser/settings.mmb
                              XDG_CONFIG_HOME 未指定时使用 $HOME/.config
  --home 网址                 保存主页，使用 - 恢复为空
  --open-home                 访问已保存的主页
  --zoom 百分比               保存缩放 50 到 300，默认 100
  --bookmark 网址             添加书签，可重复
  --list                      列出书签
  --site-data                 列出本机 localStorage 来源和字节数，默认不列出
  --clear-site-data 来源      删除指定来源的 localStorage，默认不删除
  --cookie-scopes             列出持久 Cookie 的范围和条数，默认不列出
  --clear-cookie-scope 范围    仅清除列表中该范围的持久 Cookie，默认不清除
                              前导点表示包含子域，无前导点表示仅限该主机
  --clear-persistent-cookies  清除当前配置目录中所有网站的持久 Cookie，默认不清除
                              以上五项只可单选，并仅可搭配配置路径和诊断选项
  --import 文件               导入并替换本地配置
  --export 文件               导出配置，不包含同步凭据
  --pull                      从 WebDAV 下载并替换本地配置，建议先导出
  --push                      上传到 WebDAV，拒绝覆盖未知或已更改的版本
  -d, -debug, --debug, -v     显示详细诊断，默认关闭
  -color                      在支持颜色的终端启用彩色日志，默认关闭
  -h, --help                  显示帮助，无参数时也显示帮助
  --version, --verison        显示版本
  --page-worker               内部页面子进程，默认由加载命令自动启动，不能单独使用
WebDAV 使用 MMB_DAV_URL 指定 HTTPS 文件地址，MMB_DAV_USER 和 MMB_DAV_PASSWORD
用于可选认证。MMB_CA_FILE 可指定自定义 PEM 信任库。下载与导入互斥，下载与上传互斥。
默认示例  mmb example.org
完整示例  mmb -d -color --config ./settings.mmb --import ./backup.mmb --home example.org \
            --zoom 120 --bookmark example.org/docs --export ./new.mmb --push --timeout 45 --wait-ms 800 --require-landlock --allow-tcp-port 443 --title --open-home
端口示例  mmb --allow-tcp-port 80 --allow-tcp-port 443 example.org
协议示例  mmb --tcp-only --allow-tcp-port 53 --allow-tcp-port 443 --title example.org
地址示例  mmb --allow-ip 127.0.0.1 --allow-ip ::1 --allow-tcp-port 8080 http://localhost:8080/
同步示例  mmb --pull --list
附件示例  mmb --timeout 60 --download ./report.bin https://example.org/report.bin
查看示例  mmb --config ./settings.mmb --site-data
清理示例  mmb --config ./settings.mmb --clear-site-data https://example.org
查看示例  mmb --config ./settings.mmb --cookie-scopes
清理示例  mmb --config ./settings.mmb --clear-cookie-scope .example.org
清理示例  mmb --config ./settings.mmb --clear-persistent-cookies
)";
}

Diagnostics diagnostics() { return {debug,color}; }
void diagnostics(Diagnostics flags) {
    debug=flags.debug!=0;
    color=flags.color!=0 && isatty(STDERR_FILENO);
}

void log_line(std::string_view message,bool detail) {
    if (detail && !debug) return;
    auto now=std::time(nullptr);
    std::tm local{};
    localtime_r(&now,&local);
    char prefix[32]{};
    std::strftime(prefix,sizeof(prefix),"%Y-%m-%d %H:%M:%S",&local);
    std::cerr << prefix << (color ? " \033[36m" : " ") << (detail ? "[debug] " : "[mmb] ");
    for (unsigned char ch : message) std::cerr.put(ch<32 || ch==127 ? ' ' : ch);
    std::cerr << (color ? "\033[0m" : "") << '\n';
}

Request command(int argc,char** argv) {
    Request req;
    if (argc==1) { std::cout<<usage; return {}; }
    bool pull=false,push=false,list=false,open=false;
    bool otherAction=false;
    std::string_view siteAction;
    std::string selection;
    std::optional<int> zoom;
    std::optional<std::string> home;
    std::vector<std::string> bookmarks;
    fs::path path,input,output;
    for (int i=1;i<argc;++i) {
        std::string_view opt=argv[i];
        auto value=[&]() -> std::string {
            if (++i>=argc || !*argv[i]) throw std::runtime_error("Missing option value");
            return argv[i];
        };
        if (opt=="--version" || opt=="--verison") { std::cout<<"My Mini Browser "<<version<<'\n'; return {}; }
        if (opt=="-h" || opt=="--help") { std::cout<<usage; return {}; }
        if (opt=="-d" || opt=="-debug" || opt=="--debug" || opt=="-v") { debug=true; continue; }
        if (opt=="-color") {
            color=isatty(STDERR_FILENO) && !env("TERM").empty() && env("TERM")!="dumb" && !std::getenv("NO_COLOR");
            continue;
        }
        if (opt=="--config") { path=value(); continue; }
        if (opt=="--site-data" || opt=="--clear-site-data" || opt=="--clear-persistent-cookies" ||
                opt=="--cookie-scopes" || opt=="--clear-cookie-scope") {
            if (!siteAction.empty()) throw std::runtime_error("Choose one website data operation");
            siteAction=opt;
            if (opt=="--clear-site-data" || opt=="--clear-cookie-scope") selection=value();
            continue;
        }
        otherAction=true;
        if (opt=="--title") req.title=true;
        else if (opt=="--require-landlock") req.require_landlock=true;
        else if (opt=="--tcp-only") req.tcp_only=true;
        else if (opt=="--allow-ip") req.page_ips.add(value());
        else if (opt=="--allow-tcp-port") req.tcp_ports.set(number(value(),1,65535));
        else if (opt=="--download") {
            req.download=value();
            if (req.download.filename().empty()) throw std::runtime_error("Specify an attachment file");
        }
        else if (opt=="--timeout") req.timeout=number(value(),1,300);
        else if (opt=="--wait-ms") req.wait_ms=number(value(),0,60000);
        else if (opt=="--zoom") zoom=number(value(),50,300);
        else if (opt=="--home") { auto s=value(); home=s=="-" ? "" : url(s); }
        else if (opt=="--open-home") open=true;
        else if (opt=="--bookmark") bookmarks.push_back(url(value()));
        else if (opt=="--import") input=value();
        else if (opt=="--export") output=value();
        else if (opt=="--push") push=true;
        else if (opt=="--pull") pull=true;
        else if (opt=="--list") list=true;
        else if (opt.starts_with('-') || !req.url.empty()) throw std::runtime_error("Unknown option or extra URL. See -h");
        else req.url=url(opt);
    }
    if (!siteAction.empty()) {
        if (otherAction) throw std::runtime_error("Website data commands only accept --config and diagnostics");
        auto storage=fs::absolute(path.empty()?default_path():path).parent_path()/"LocalStorage";
        log_line("Local storage only, no navigation or settings changes",true);
        if (siteAction=="--cookie-scopes") {
            log_line("Listing persistent cookie scopes");
            for (const auto& [scope,count]:sites::cookieScopes(storage)) std::cout<<scope<<'\t'<<count<<'\n';
        } else if (siteAction=="--clear-cookie-scope") {
            log_line("Clearing persistent cookies for the selected scope");
            sites::eraseCookieScope(storage,selection);
            log_line("Selected persistent cookies cleared");
        } else if (siteAction=="--clear-persistent-cookies") {
            log_line("Clearing persistent cookies for all sites in this profile directory");
            sites::erasePersistentCookies(storage);
            log_line("Persistent cookies cleared");
        } else if (siteAction=="--site-data") {
            log_line("Listing local website data");
            for (const auto& [origin,bytes]:sites::list(storage)) std::cout<<origin<<'\t'<<bytes<<'\n';
        } else {
            log_line("Clearing local website data");
            sites::erase(storage,selection);
            log_line("Website data cleared");
        }
        return {};
    }
    bool edit=zoom || home || !bookmarks.empty() || !input.empty();
    if (req.require_landlock && req.url.empty() && !open)
        throw std::runtime_error("--require-landlock needs a URL or --open-home");
    if (req.tcp_only && req.url.empty() && !open)
        throw std::runtime_error("--tcp-only needs a URL or --open-home");
    if (req.page_ips.count && req.url.empty() && !open)
        throw std::runtime_error("--allow-ip needs a URL or --open-home");
    if (req.tcp_ports.any() && req.url.empty() && !open)
        throw std::runtime_error("--allow-tcp-port needs a URL or --open-home");
    if (!req.download.empty() && ((req.url.empty() && !open) || req.title || req.wait_ms ||
            edit || list || pull || push || !output.empty()))
        throw std::runtime_error("--download requires only a URL or --open-home and no document options");
    if (req.wait_ms>=req.timeout*1000)
        throw std::runtime_error("--wait-ms must be shorter than --timeout");
    if ((pull && (push || !input.empty())) || (open && !req.url.empty()))
        throw std::runtime_error("Conflicting operations");
    if (req.url.empty() && !open && !pull && !push && !edit && output.empty() && !list)
        throw std::runtime_error("Specify a URL or settings operation. See -h");
    if (path.empty()) path=default_path();
    log_line("Reading settings");
    log_line("Profile format MMB/1",true);
    DavEndpoint server;
    if (pull || push)
        server={env("MMB_DAV_URL"),env("MMB_DAV_USER"),env("MMB_DAV_PASSWORD"),env("MMB_CA_FILE")};
    if (pull) { log_line("Downloading settings"); pull_profile(path,server); }
    auto settings=input.empty() ? load_profile(path) : Settings::decode(read_file(input));
    if (zoom) settings.zoom=*zoom;
    if (home) settings.home=*home;
    for (const auto& item: bookmarks) settings.add(item);
    if (open) req.url=url(settings.home);
    req.zoom=settings.zoom;
    if (edit) { replace_file(path,settings.encode()); log_line("Settings saved"); }
    if (!output.empty()) { replace_file(output,settings.encode()); log_line("Settings exported"); }
    if (push) { log_line("Uploading settings"); push_profile(path,server); }
    if (list) for (const auto& entry:settings.favorites) std::cout<<entry<<'\n';
    if (!req.url.empty()) {
        auto storage=fs::absolute(path).parent_path()/"LocalStorage";
        fs::create_directories(storage);
        if (setenv("MMB_STORAGE_DIR",storage.c_str(),1)) throw std::runtime_error("Cannot configure storage");
    }
    return req;
}
}

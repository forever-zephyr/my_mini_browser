#include "../core/webdav.hpp"
#include "../core/navigation.hpp"
#include <cstdio>
#include <iostream>
#ifdef __ANDROID__
alignas(64) thread_local volatile char aligned_tls = 1;
#endif

using namespace mini;
static void expect(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

template<class Operation>
static void reject(Operation op, std::string_view reason = {}) {
    try { op(); }
    catch (const std::runtime_error& e) {
        if (std::string_view(e.what()).find(reason) == std::string_view::npos) throw;
        return;
    }
    throw std::runtime_error("Expected rejection");
}

int main(int argc, char** argv) try {
#ifdef __ANDROID__
    if (!aligned_tls) return 3;
#endif
    if (argc != 3) return 2;
    const std::string binary("abc\0\xff",5);
    save_attachment("files/download.bin",binary);
    reject([]{ save_attachment("files/download.bin","overwrite"); }, "unused filename");
    expect(read_file("files/download.bin")==binary,"saved bytes changed");
    std::vector<std::string> visits;
    Navigation page(visits);
    page.begin("https://example.org/start");
    page.commit("about:blank",false,false);
    expect(page.loading && page.recent.empty(), "initial document cancelled navigation");
    page.commit("https://example.org/final",true,false);
    page.begin("example.org/other");
    page.fail("https://example.org/old",-3);
    expect(page.loading && page.error.empty(), "cancelled request replaced a newer one");
    page.fail("https://example.org/other",-207);
    expect(!page.loading && !page.error.empty() && page.current=="https://example.org/final" &&
           page.display()=="https://example.org/other" && page.recent.size()==1, "failed visit recorded");
    page.dismiss();
    expect(page.display()==page.current && page.error.empty(), "return from error");
    for (int i=0;i<34;++i) page.commit(("https://example.org/"+std::to_string(i)).c_str(),true,false);
    page.commit("https://example.org/10",true,false);
    expect(page.recent.size()==32 && page.recent.front()==page.current &&
           page.recent.back()=="https://example.org/2", "recent documents order");
    Navigation other(visits);
    other.commit("https://example.org/second",false,false);
    expect(page.recent.front()==other.current && page.current!=other.current, "tab metadata isolation");
    other.recent.clear();
    expect(page.back && page.current=="https://example.org/10", "clearing list changed active document");
    const fs::path a = "first/config", b = "second/config";
    expect(address("[::1]:443/a") == "https://[::1]:443/a" &&
           address("example.org:8080") == "https://example.org:8080", "port conversion");
    for (auto url : {"example.org:0", "http://a:65536", "http://a:", "https://[::1]x",
                     "http://a/\xc0\x80", "https://a/\xed\xa0\x80", "https://a/\xf4\x90\x80\x80"})
        expect(address(url).empty(), "bad URL accepted");
    auto settings = load_profile(a);
    settings.home = "https://example.org/主页";
    settings.zoom = 125;
    settings.add("example.org/收藏");
    settings.add("https://example.org/收藏");
    expect(settings.favorites.size() == 1, "duplicate");
    replace_file("export.mmb", settings.encode());
    import_profile(a, read_file("export.mmb"));
    expect(load_profile(a) == settings, "round trip");
    for (auto extra : {"home=x", "bookmark=file:///a", "bookmark=https://user:pass@host/", "unknown=42"})
        reject([&]{ import_profile(a, settings.encode() + extra); });
    reject([&]{ import_profile(a, std::string(max_profile_size + 1, 'x')); });
    reject([&]{ import_profile(a, "MMB/1\nhome=\nzoom=301\n"); });
    expect(load_profile(a) == settings, "failed import replaced file");
    std::puts("Address, UTF-8, export, import and rollback passed");
    std::string base = argv[1];
    DavEndpoint server{base + "/settings", "test", "local-only", argv[2]};
    auto bad = server;
    bad.ca_file.clear();
    reject([&]{ push_profile(a, bad); }, "WebDAV:");
    bad = server;
    bad.password = "incorrect";
    reject([&]{ pull_profile(a, bad); }, "401");
    bad = server;
    bad.url.replace(0, 5, "http");
    reject([&]{ push_profile(a, bad); }, "HTTPS");
    push_profile(a, server);
    auto memory = server;
    memory.ca_pem = read_file(server.ca_file);
    reject([&]{ pull_profile(b, memory); }, "one certificate source");
    memory.ca_file.clear();
    auto malformed = memory;
    malformed.ca_pem = "invalid";
    reject([&]{ pull_profile(b, malformed); }, "WebDAV:");
    expect(!fs::exists(b), "failed TLS changed local profile");
    reject([&]{ push_profile(b, server); }, "conflict");
    pull_profile(b, memory);
    expect(load_profile(b) == settings, "download");
    auto defaults = server;
    defaults.ca_file.clear();
    reject([&]{ pull_profile(b, defaults); }, "WebDAV:");
    expect(load_profile(b) == settings, "one-shot trust leaked or modified local data");
    std::puts("WebDAV memory CA, invalid input, file exclusion and trust reset passed");
    settings.zoom = 150;
    replace_file(a, settings.encode());
    push_profile(a, server);
    reject([&]{ push_profile(b, server); }, "conflict");
    expect(load_profile(b).zoom == 125, "conflict lost local state");
    pull_profile(b, server);
    expect(load_profile(b) == settings, "conflict lost server state");
    for (auto path : {"/redirect", "/broken", "/large"}) {
        bad.url = base + path;
        reject([&]{ pull_profile(b, bad); });
        expect(load_profile(b) == settings, "bad response replaced file");
    }
    for (auto file : {"second/config", "second/config.dav"})
        expect(read_file(file).find(server.password) == std::string::npos, "password persisted");
    server.url = base + "/changing";
    auto oldTag = read_file("second/config.dav");
    reject([&]{ pull_profile(b, server); }, "conflict");
    expect(load_profile(b) == settings && read_file("second/config.dav") == oldTag,
           "unstable validator changed local data");
    server.url = base + "/weak";
    pull_profile(b, server);
    reject([&]{ push_profile(b, server); }, "strong ETag");
    std::puts("TLS, Basic auth, conditional PUT, GET, stale clients and invalid responses passed");
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}

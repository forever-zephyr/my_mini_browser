#include "webdav.hpp"
#define CURL_STATICLIB
#include <curl/curl.h>
#include <memory>
#include <chrono>
#include <thread>

namespace mini {
namespace {
struct Reply {
    std::string body, etag;
    long status{};
    bool weak = false;
};

bool strong_etag(std::string_view value) {
    if (value.size() < 2 || value.size() > 1024 || !value.starts_with('"') || !value.ends_with('"')) return false;
    for (unsigned char c : value.substr(1, value.size() - 2))
        if (c < 0x21 || c >= 0x7f || c == '"') return false;
    return true;
}

size_t receive(char* data, size_t size, size_t count, void* userdata) noexcept {
    auto& body = static_cast<Reply*>(userdata)->body;
    if (size != 1 || count > max_profile_size - body.size()) return 0;
    try { body.append(data, count); } catch (...) { return 0; }
    return count;
}

size_t header(char* data, size_t size, size_t count, void* userdata) noexcept {
    if (size != 1) return 0;
    auto& reply = *static_cast<Reply*>(userdata);
    std::string_view value(data, count);
    if (value.starts_with("HTTP/")) {
        reply.etag.clear();
        reply.weak = false;
    }
    if (count < 5 || !curl_strnequal(data, "ETag:", 5)) return count;
    value.remove_prefix(5);
    while (!value.empty() && (value.front() == ' ' || value.front() == '\t')) value.remove_prefix(1);
    while (!value.empty() && std::string_view("\r\n \t").find(value.back()) != value.npos) value.remove_suffix(1);
    if (!reply.etag.empty() || reply.weak) return 0;
    if (value.starts_with("W/") && strong_etag(value.substr(2))) {
        reply.weak = true;
    } else if (strong_etag(value)) {
        try { reply.etag.assign(value); } catch (...) { return 0; }
    }
    return count;
}

void checked(CURLcode result) {
    if (result != CURLE_OK)
        throw std::runtime_error(std::string("WebDAV: ") + curl_easy_strerror(result));
}

void validate(const DavEndpoint& server) {
    if (!server.ca_pem.empty() && !server.ca_file.empty())
        throw std::runtime_error("WebDAV: choose one certificate source");
    const auto& url = server.url;
    if (!url.starts_with("https://") || address(url) != url || url.find_first_of("?#") != url.npos ||
        url.find('/', 8) == url.npos || url.ends_with('/') || server.user.find(':') != server.user.npos ||
        server.user.find('\0') != server.user.npos || server.password.find('\0') != server.password.npos ||
        (server.user.empty() && !server.password.empty()))
        throw std::runtime_error("Use an HTTPS WebDAV file URL without credentials, query or fragment");
}

Reply request(const DavEndpoint& server, const std::string* upload, const std::string& revision) {
    validate(server);
    static const auto init = curl_global_init(CURL_GLOBAL_DEFAULT);
    checked(init);
    std::unique_ptr<CURL, decltype(&curl_easy_cleanup)> handle(curl_easy_init(), curl_easy_cleanup);
    if (!handle) throw std::runtime_error("WebDAV initialization failed");
    CURL* c = handle.get();
    Reply reply;
    checked(curl_easy_setopt(c, CURLOPT_URL, server.url.c_str()));
    checked(curl_easy_setopt(c, CURLOPT_PROTOCOLS_STR, "https"));
    checked(curl_easy_setopt(c, CURLOPT_FOLLOWLOCATION, 0L));
    checked(curl_easy_setopt(c, CURLOPT_SSL_VERIFYPEER, 1L));
    checked(curl_easy_setopt(c, CURLOPT_SSL_VERIFYHOST, 2L));
    checked(curl_easy_setopt(c, CURLOPT_SSLVERSION, long(CURL_SSLVERSION_TLSv1_2)));
    checked(curl_easy_setopt(c, CURLOPT_CONNECTTIMEOUT, 10L));
    checked(curl_easy_setopt(c, CURLOPT_TIMEOUT, 30L));
    checked(curl_easy_setopt(c, CURLOPT_NOSIGNAL, 1L));
    checked(curl_easy_setopt(c, CURLOPT_WRITEFUNCTION, receive));
    checked(curl_easy_setopt(c, CURLOPT_WRITEDATA, &reply));
    checked(curl_easy_setopt(c, CURLOPT_HEADERFUNCTION, header));
    checked(curl_easy_setopt(c, CURLOPT_HEADERDATA, &reply));
    if (!server.ca_pem.empty()) {
        curl_blob ca{const_cast<char*>(server.ca_pem.data()), server.ca_pem.size(), CURL_BLOB_COPY};
        checked(curl_easy_setopt(c, CURLOPT_CAPATH, static_cast<const char*>(nullptr)));
        checked(curl_easy_setopt(c, CURLOPT_CAINFO_BLOB, &ca));
    } else if (!server.ca_file.empty()) {
        checked(curl_easy_setopt(c, CURLOPT_CAINFO, server.ca_file.c_str()));
    }
#ifdef _WIN32
    else checked(curl_easy_setopt(c, CURLOPT_SSL_OPTIONS, long(CURLSSLOPT_NATIVE_CA)));
#endif
    if (!server.user.empty()) {
        checked(curl_easy_setopt(c, CURLOPT_HTTPAUTH, long(CURLAUTH_BASIC)));
        checked(curl_easy_setopt(c, CURLOPT_USERNAME, server.user.c_str()));
        checked(curl_easy_setopt(c, CURLOPT_PASSWORD, server.password.c_str()));
    }
    std::unique_ptr<curl_slist, decltype(&curl_slist_free_all)> headers(nullptr, curl_slist_free_all);
    if (upload) {
        auto append = [&](const char* text) {
            auto* next = curl_slist_append(headers.get(), text);
            if (!next) throw std::bad_alloc();
            headers.release();
            headers.reset(next);
        };
        append("Content-Type: text/plain; charset=utf-8");
        if (revision.empty()) append("If-None-Match: *");
        else append(("If-Match: " + revision).c_str());
        checked(curl_easy_setopt(c, CURLOPT_HTTPHEADER, headers.get()));
        checked(curl_easy_setopt(c, CURLOPT_POSTFIELDS, upload->data()));
        checked(curl_easy_setopt(c, CURLOPT_POSTFIELDSIZE, long(upload->size())));
        checked(curl_easy_setopt(c, CURLOPT_CUSTOMREQUEST, "PUT"));
    }
    auto result = curl_easy_perform(c);
    if (result == CURLE_PEER_FAILED_VERIFICATION)
        throw std::runtime_error("WebDAV: TLS certificate verification failed");
    checked(result);
    checked(curl_easy_getinfo(c, CURLINFO_RESPONSE_CODE, &reply.status));
    if (reply.status == 412 || reply.status == 409)
        throw std::runtime_error("WebDAV conflict. Export local changes before pulling the remote version.");
    if (reply.status != 200 && !(upload && (reply.status == 201 || reply.status == 204)))
        throw std::runtime_error("WebDAV HTTP " + std::to_string(reply.status));
    return reply;
}

Reply read_revision(const DavEndpoint& server) {
    auto reply = request(server, nullptr, {});
    // Apache httpd can mark a fresh file as weak for its first second.
    // Only accept a strong validator actually issued for the same bytes.
    if (reply.weak) {
        std::this_thread::sleep_for(std::chrono::milliseconds(1100));
        auto next = request(server, nullptr, {});
        if (next.body != reply.body) throw std::runtime_error("WebDAV conflict during version check");
        return next;
    }
    return reply;
}

fs::path metadata(fs::path local) {
    local += ".dav";
    return local;
}
void remember(const fs::path& local, const DavEndpoint& server, const std::string& etag) {
    replace_file(metadata(local), server.url + "\n" + etag);
}
}

void pull_profile(const fs::path& local, const DavEndpoint& remote) {
    const auto result = read_revision(remote);
    import_profile(local, result.body);
    remember(local, remote, result.etag);
}

void push_profile(const fs::path& local, const DavEndpoint& remote) {
    validate(remote);
    std::string etag;
    if (fs::exists(metadata(local))) {
        auto data = read_file(metadata(local));
        if (data.starts_with(remote.url + "\n")) {
            etag = data.substr(remote.url.size() + 1);
            if (!strong_etag(etag)) throw std::runtime_error("WebDAV needs a strong ETag before updating a file");
        }
    }
    const auto body = load_profile(local).encode();
    auto result = request(remote, &body, etag);
    if (result.etag.empty()) {
        // RFC 9110 permits a successful PUT without a validator. Adopt a new
        // one only if GET confirms that the server kept exactly these bytes.
        remember(local, remote, {});
        result = read_revision(remote);
        if (result.body != body) throw std::runtime_error("Remote configuration differs after upload");
    }
    remember(local, remote, result.etag);
}
}

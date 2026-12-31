#include "profile.hpp"
#include <atomic>
#include <fstream>
#ifdef __ANDROID__
#include "storage_records.hpp"
#endif
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "../windows/page_integrity.hpp"
#else
#include <fcntl.h>
#include <unistd.h>
#endif

namespace mini {
namespace {
void require(bool valid, const char* message = "Invalid configuration") {
    if (!valid) throw std::runtime_error(message);
}

std::string_view line(std::string_view& data, std::string_view prefix) {
    auto pos = data.find('\n');
    auto value = data.substr(0, pos);
    data.remove_prefix(pos == data.npos ? data.size() : pos + 1);
    if (value.ends_with('\r')) value.remove_suffix(1);
    require(value.starts_with(prefix));
    return value.substr(prefix.size());
}

void validate_url(std::string_view url) {
    require(!url.empty() && address(url) == url, "Invalid profile URL");
}
}

void Settings::add(std::string_view url) {
    auto normalized = address(url);
    validate_url(normalized);
    if (std::find(favorites.begin(), favorites.end(), normalized) == favorites.end()) {
        require(favorites.size() < 256, "Too many bookmarks");
        favorites.emplace_back(std::move(normalized));
    }
}

std::string Settings::encode() const {
    if (!home.empty()) validate_url(home);
    require(zoom >= 50 && zoom <= 300 && favorites.size() <= 256);
    std::string data = "MMB/1\nhome=" + home + "\nzoom=" + std::to_string(zoom) + "\n";
    for (const auto& url : favorites) {
        validate_url(url);
        data += "bookmark=" + url + "\n";
    }
    require(data.size() <= max_profile_size, "Configuration too large");
    return data;
}

Settings Settings::decode(std::string_view data) {
    require(data.size() <= max_profile_size && line(data, "MMB/1").empty());
    Settings result;
    result.home = line(data, "home=");
    if (!result.home.empty()) validate_url(result.home);
    auto zoom = line(data, "zoom=");
    require(!zoom.empty());
    const auto end = zoom.data() + zoom.size();
    auto parsed = std::from_chars(zoom.data(), end, result.zoom);
    require(parsed.ec == std::errc{} && parsed.ptr == end && result.zoom >= 50 && result.zoom <= 300);
    while (!data.empty()) {
        auto url = line(data, "bookmark=");
        validate_url(url);
        result.add(url);
    }
    return result;
}

std::string read_file(const fs::path& path) {
    require(fs::is_regular_file(path), "Expected a regular configuration file");
    std::ifstream stream(path, std::ios::binary);
    require(bool(stream), "Cannot open configuration file");
    std::string bytes(max_profile_size + 1, '\0');
    stream.read(bytes.data(), bytes.size());
    require(stream.eof() && !stream.bad() && stream.gcount() <= std::streamsize(max_profile_size),
            "Configuration too large or unreadable");
    bytes.resize(stream.gcount());
    return bytes;
}

static void write_file(const fs::path& path, std::string_view data, bool replace,
                       [[maybe_unused]] bool pageFile=false) {
    require(!path.filename().empty(), "Missing file name");
    if (!path.parent_path().empty()) fs::create_directories(path.parent_path());
    static std::atomic_uint serial{};
    fs::path tmp = path;
#ifdef __ANDROID__
    // Allow long partition names without appending beyond NAME_MAX.
    if (pageFile) tmp = path.parent_path()/".mmb-site";
#endif
#ifdef _WIN32
    auto pid = GetCurrentProcessId();
#else
    auto pid = getpid();
#endif
    tmp += ".tmp." + std::to_string(pid) + "." + std::to_string(++serial);
#ifdef _WIN32
    DWORD access = GENERIC_WRITE;
    if (pageFile) access |= READ_CONTROL | WRITE_DAC | WRITE_OWNER;
    HANDLE file = CreateFileW(tmp.c_str(), access, 0, nullptr, CREATE_NEW,
                              FILE_ATTRIBUTE_NORMAL, nullptr);
    require(file != INVALID_HANDLE_VALUE, "Cannot create temporary file");
    DWORD written = 0;
    bool ok = WriteFile(file, data.data(), static_cast<DWORD>(data.size()), &written, nullptr)
        && written == data.size() && FlushFileBuffers(file)
        && (!pageFile || page_integrity::allowStorageWrites(file));
    ok = CloseHandle(file) && ok;
    if (ok) ok = MoveFileExW(tmp.c_str(), path.c_str(),
                             MOVEFILE_WRITE_THROUGH | (replace ? MOVEFILE_REPLACE_EXISTING : 0));
#else
    int fd = open(tmp.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    require(fd >= 0, "Cannot create temporary file");
    while (!data.empty()) {
        auto count = write(fd, data.data(), data.size());
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) break;
        data.remove_prefix(static_cast<std::size_t>(count));
    }
    bool ok = data.empty() && fsync(fd) == 0;
    ok = close(fd) == 0 && ok;
    if (ok && replace) ok = rename(tmp.c_str(), path.c_str()) == 0;
    else if (ok) {
        // Create the destination only if absent, even if another writer
        // raced the file chooser. Make completed bytes visible atomically.
        ok = link(tmp.c_str(),path.c_str()) == 0;
        if (ok) unlink(tmp.c_str());
    }
#endif
    if (!ok) {
        std::error_code ignored;
        fs::remove(tmp, ignored);
        throw std::runtime_error(replace ? "Cannot replace configuration file" :
                                 "Cannot save attachment. Choose an unused filename");
    }
}

void replace_file(const fs::path& path, std::string_view data) {
    require(data.size() <= max_profile_size, "Configuration too large");
    write_file(path,data,true);
}

#ifdef __ANDROID__
void replace_storage_file(const fs::path& path, std::string_view data) {
    require(data.size() <= MmbStorageRecords::maxFile && data.starts_with(MmbStorageRecords::magic),
            "Invalid storage record");
    write_file(path,data,true,true);
}
#endif

#ifdef _WIN32
// The host writes at medium integrity. Grant the restricted page access to
// this exact temporary file before publishing it, while the jar is locked.
void replace_page_file(const fs::path& path, std::string_view data) {
    require(data.size() <= max_profile_size, "Website data too large");
    write_file(path,data,true,true);
}
#endif

void save_attachment(const fs::path& path, std::string_view data) {
    require(data.size() <= max_attachment_size, "Attachment too large");
    write_file(path,data,false);
}

Settings load_profile(const fs::path& path) {
    return fs::exists(path) ? Settings::decode(read_file(path)) : Settings{};
}

void import_profile(const fs::path& path, std::string_view data) {
    replace_file(path, Settings::decode(data).encode());
}
}

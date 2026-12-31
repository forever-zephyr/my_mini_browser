#pragma once
#include "browser.hpp"
#include <filesystem>
#include <stdexcept>
#include <vector>

namespace mini {
namespace fs = std::filesystem;
inline constexpr std::size_t max_profile_size = 256 * 1024;
struct Settings {
    std::string home;
    int zoom = 100;
    std::vector<std::string> favorites;
    bool operator==(const Settings&) const = default;
    void add(std::string_view url);
    std::string encode() const;
    static Settings decode(std::string_view data);
};

std::string read_file(const fs::path& path);
void replace_file(const fs::path& path, std::string_view data);
#ifdef __ANDROID__
void replace_storage_file(const fs::path& path, std::string_view data);
#endif
#ifdef _WIN32
void replace_page_file(const fs::path& path, std::string_view data);
#endif
void save_attachment(const fs::path& path, std::string_view data);
Settings load_profile(const fs::path& path);
void import_profile(const fs::path& path, std::string_view data);
}

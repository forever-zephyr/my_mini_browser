#pragma once
#include "profile.hpp"

namespace mini {
// Supplied by the host for one operation. Never serialize these with Settings.
struct DavEndpoint {
    std::string url, user, password;
    std::string ca_file;
    // One operation may supply public certificates in memory instead of a file.
    std::string ca_pem{};
};
void pull_profile(const fs::path& local, const DavEndpoint& remote);
void push_profile(const fs::path& local, const DavEndpoint& remote);
}

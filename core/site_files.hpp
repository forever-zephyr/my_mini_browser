#pragma once
#include "profile.hpp"
#include <cstdint>
#include <map>

namespace mini::sites {
// Storage is grouped by protocol, host and effective port. Never expose file
// names, partition identifiers or the keys and values to the user interface.
using Usage = std::map<std::string, std::uint64_t>;
Usage list(const fs::path& directory);
void erase(const fs::path& directory, const std::string& origin);
}

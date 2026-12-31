#pragma once
#include "profile.hpp"
#include <cstdint>
#include <map>
#ifdef __ANDROID__
#include "storage_records.hpp"
extern "C" void mmbStorageChannel(MmbStorageRecords::Exchange fn);
#endif

// Register the profile callback before mbInit. The standalone engine checks
// have no browser profile and leave the default in-memory jar untouched.
// The policy callback reads with mode zero or remembers S, L or N for a
// serialized curl record. No C++ container crosses the engine boundary.
using MmbCookiePolicy = char (*)(const char*, char);
extern "C" void mmbCookieProfile(void (*sync)(void*, MmbCookiePolicy));
// Per page process: 0 clean, 1 failed edits still pending, 2 a storage
// area was destroyed with unsaved edits, 3 still pending after manual retry.
// No origin or data crosses the API.
extern "C" int mmbStorageStatus();
extern "C" void mmbRetryStorage();

namespace mini::sites {
// Storage is grouped by protocol, host and effective port. Never expose file
// names, partition identifiers or the keys and values to the user interface.
using Usage = std::map<std::string, std::uint64_t>;
Usage list(const fs::path& directory);
void erase(const fs::path& directory, const std::string& origin);
using CookieSync = void (*)(void*, MmbCookiePolicy);
#ifdef __ANDROID__
// Each page borrows separate sockets for cookies and localStorage.
MmbStorageRecords::Exchange storageChannel(int fd);
void serveStorage(const fs::path& directory,int fd) noexcept;
CookieSync cookieChannel(int fd);
void serveCookies(const fs::path& directory,int fd) noexcept;
#else
CookieSync cookieStore(const fs::path& directory);
#endif
// Keys are the exact cookie scopes. A leading dot includes subdomains.
// The UI gets active record counts, never names, paths or values.
Usage cookieScopes(const fs::path& directory);
void eraseCookieScope(const fs::path& directory, const std::string& scope);
void erasePersistentCookies(const fs::path& directory);
#ifdef _WIN32
void preparePageStorage(const fs::path& profile);
#endif
}

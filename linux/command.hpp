#pragma once
#include "../core/webdav.hpp"

namespace mini {
struct Request {
    std::string url;
    int zoom = 100;
    int timeout = 30;
    int wait_ms = 0;
    bool title = false;
    bool require_landlock = false;
    fs::path download;
};
// Empty URL indicates a completed, non-navigation command.
Request command(int argc, char** argv);
void log_line(std::string_view message, bool detail = false);
struct Diagnostics { int debug, color; };
Diagnostics diagnostics();
void diagnostics(Diagnostics flags);
}

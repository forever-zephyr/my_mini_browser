#pragma once
#include "../core/webdav.hpp"
#include "ip_rules.hpp"
#include <bitset>

namespace mini {
// Empty means unrestricted outbound TCP. Port zero is never selectable.
using TcpPorts=std::bitset<65536>;
struct Request {
    std::string url;
    int zoom = 100;
    int timeout = 30;
    int wait_ms = 0;
    bool title = false;
    bool require_landlock = false;
    bool tcp_only = false;
    fs::path download;
    TcpPorts tcp_ports;
    IpRules page_ips;
};
// Empty URL indicates a completed, non-navigation command.
Request command(int argc, char** argv);
void log_line(std::string_view message, bool detail = false);
struct Diagnostics { int debug, color; };
Diagnostics diagnostics();
void diagnostics(Diagnostics flags);
}

#include "../linux/command.hpp"
#include <iostream>

// Test driver for option processing only. Never distributed as the browser.
int main(int argc, char** argv) try {
    auto request=mini::command(argc,argv);
    if (!request.url.empty())
        std::cout<<request.url<<' '<<request.zoom<<' '<<request.timeout<<' '<<request.title<<'\n';
    return 0;
} catch (const std::exception& e) {
    mini::log_line(e.what());
    return 2;
}

#include "../core/browser.hpp"
#include <cstdio>

int main() {
    for (auto value : {"", "   ", "file:///etc", "data:text/plain,1", "https://", "http://user@host",
                       "javaScript:alert(1)", "https://a b", "https://a\\b", "//example.org"}) {
        if (!mini::address(value).empty()) return 1;
    }
    if (mini::address(" example.org ") != "https://example.org") return 2;
    if (mini::address("HTTPS://example.org/q?x=1") != "https://example.org/q?x=1") return 3;
    std::printf("Shared C++ %s: address checks passed\n", mini::version);
}

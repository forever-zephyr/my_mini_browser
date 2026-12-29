#include "../core/browser.hpp"
#include "../core/frame.hpp"
#include "content/common/LiveIdDetect.h"
#include <climits>
#include <cstdio>
#include <thread>

alignas(64) static thread_local unsigned char source[24] = {7};

int main() {
    for (auto value : {"", "   ", "file:///etc", "data:text/plain,1", "https://", "http://user@host",
                       "javaScript:alert(1)", "https://a b", "https://a\\b", "//example.org"}) {
        if (!mini::address(value).empty()) return 1;
    }
    if (mini::address(" example.org ") != "https://example.org") return 2;
    if (mini::address("HTTPS://example.org/q?x=1") != "https://example.org/q?x=1") return 3;
    std::printf("Shared C++ %s: address checks passed\n", mini::version);
    using Update = mini::Frames::Update;
    mini::Frames queue;
    auto* input = source;
    if (queue.submit(nullptr, 3, 2, 0, 0, 3, 2) != Update::rejected ||
        queue.submit(source, INT_MAX, INT_MAX, 0, 0, 1, 1) != Update::rejected ||
        queue.submit(source, 3, 2, INT_MAX, 0, INT_MAX, 1) != Update::rejected) return 4;
    if (queue.submit(source, 3, 2, -1, -1, 2, 2) != Update::post) return 5;
    source[0] = 11;
    source[20] = 21;
    if (queue.submit(source, 3, 2, 2, 1, INT_MAX, INT_MAX) != Update::merged) return 6;
    auto first = queue.take();
    if (!first.pixels || first.pixels[0] != 7 || first.pixels[20] != 21 ||
        first.left || first.top || first.right != 3 || first.bottom != 2 || queue.take().pixels) return 7;
    std::thread producer([&] {
        queue.submit(input, 3, 2, 0, 0, 1, 1);
        queue.submit(input, 2, 1, 1, 0, 1, 1);
    });
    producer.join();
    source[0] = 0;
    auto next = queue.take();
    if (!next.pixels || next.width != 2 || next.height != 1 || next.left || next.top ||
        next.right != 2 || next.bottom != 1 || next.pixels[0] != 11 || first.pixels[0] != 7) return 8;
    std::puts("Offscreen copy, clipping, coalescing and resize checks passed");
    // Android reuses the complete native surface while copying only damage
    // into the Java bitmap. A resized or recreated bitmap needs every pixel.
    mini::Frames retained;
    unsigned char canvas[32];
    std::memset(canvas, 0xff, sizeof(canvas));
    source[0] = 13;
    source[20] = 77;
    if (retained.submit(source, 3, 2, 1, 0, 1, 1) != Update::post ||
        retained.copy_to(canvas, 2, 3, 16, false) || retained.copy_to(canvas, 3, 2, 11, false) ||
        !retained.has_update() || !retained.copy_to(canvas, 3, 2, 16, false) ||
        retained.has_update() || canvas[0] != 13 || canvas[24] != 77 || canvas[12] != 0xff ||
        retained.copy_to(canvas, 3, 2, 16, false)) return 11;
    std::memset(canvas, 0xcc, sizeof(canvas));
    source[0] = 19; // outside both damage rectangles
    source[4] = 55;
    source[20] = 88;
    if (retained.submit(source, 3, 2, 1, 0, 1, 1) != Update::post ||
        retained.submit(source, 3, 2, 2, 1, 1, 1) != Update::merged ||
        !retained.copy_to(canvas, 3, 2, 16, false) || canvas[0] != 0xcc ||
        canvas[4] != 55 || canvas[24] != 88 || canvas[12] != 0xcc ||
        !retained.copy_to(canvas, 3, 2, 16, true) || canvas[0] != 13 || canvas[24] != 88) return 12;
    if (retained.submit(source, 2, 1, 1, 0, 1, 1) != Update::post ||
        !retained.copy_to(canvas, 2, 1, 8, false) || canvas[0] != 19 || canvas[4] != 55) return 13;
    std::puts("Retained surface, stride, partial update, resize and full refresh passed");
    auto* ids = common::LiveIdDetect::getMbWebviewIds();
    const auto id = ids->constructed(&queue);
    if (ids->getPtrLocked(id) != &queue) return 9;
    // A pending UI task can be overtaken by view destruction. A reused
    // address must not make the old task refer to a different view.
    std::thread destroy([=] { common::LiveIdDetect::getMbWebviewIds()->deconstructed(id); });
    ids->unlock(id, &queue);
    destroy.join();
    const auto replacement = ids->constructed(&queue);
    if (replacement == id || ids->getPtrLocked(id) || ids->getPtr(replacement) != &queue) return 10;
    ids->deconstructed(replacement);
    std::puts("MiniBlink view registry: lifecycle and stale ID checks passed");
}

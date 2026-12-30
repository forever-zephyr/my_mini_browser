#include "../android/page-frame.hpp"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <random>
#include <thread>
#include <vector>

int main() {
    using Update = mini::Frames::Update;
    constexpr int width = 589, height = 959;
    mini::PageFrame frame;
    std::vector<unsigned char> pixels(width * height * 4, 0xff), out(pixels.size());
    for (int i = 0; i < height; ++i) pixels[4 * (i * width + i % width)] = i;
    assert(!frame.compact().raw);
    assert(frame.submit(pixels.data(), width, height, 0, 0, 1, 1) == Update::post);
    assert(frame.copy_to(out.data(), width, height, false) && out == pixels);
    auto bytes = frame.compact(); // clean but still needed on reattach
    assert(bytes.raw == out.size() && bytes.packed && bytes.packed <= bytes.raw / 2);
    std::printf("Retained RGBA bytes %lu packed %lu\n", bytes.raw, bytes.packed);
    assert(!frame.compact().raw);
    assert(frame.submit(nullptr, width, height, 0, 0, width, height) == Update::rejected);
    for (int i = 0; i < 3; ++i) {
        std::fill(out.begin(), out.end(), 0);
        assert(!frame.copy_to(nullptr, width, height, true));
        assert(!frame.copy_to(out.data(), height, width, true));
        assert(!frame.copy_to(out.data(), width, height, false));
        assert(frame.copy_to(out.data(), width, height, true) && out == pixels);
    }
    // An accepted partial repaint supersedes the entire saved image.
    pixels[4] = 43;
    std::fill(out.begin(), out.end(), 0);
    assert(frame.submit(pixels.data(), width, height, 1, 0, 1, 1) == Update::post);
    assert(frame.copy_to(out.data(), width, height, false) && out == pixels);
    pixels.back() = 42;
    assert(frame.submit(pixels.data(), width, height, width-1, height-1, 1, 1) == Update::post);
    assert(frame.compact().packed); // pending damage has not been sent yet
    assert(frame.copy_to(out.data(), width, height, true) && out == pixels);
    assert(frame.submit(pixels.data(), height, width, 0, 0, 1, 1) == Update::post);
    assert(!frame.copy_to(out.data(), width, height, true));
    assert(frame.copy_to(out.data(), height, width, true) && out == pixels);

    // The static ARM64 Bionic executable needs 64-byte TLS alignment.
    alignas(64) static thread_local std::mt19937 rng(144);
    for (auto& pixel : pixels) pixel = rng();
    assert(frame.submit(pixels.data(), width, height, 0, 0, width, height) == Update::post);
    bytes = frame.compact();
    assert(bytes.raw == pixels.size() && !bytes.packed);
    assert(frame.copy_to(out.data(), width, height, true) && out == pixels);
    std::puts("Clean, dirty, repeated, partial, resized and incompressible frames verified");

    // Like the service, allow an occasional missed tick while the engine
    // transfers ownership. Every published surface must be a complete frame.
    std::fill(pixels.begin(), pixels.end(), 0x31);
    assert(frame.submit(pixels.data(), width, height, 0, 0, width, height) == Update::post);
    std::atomic<int> published{}, checked{};
    std::thread producer([&] {
        for (int round = 0; round < 24; ++round) {
            assert(frame.compact().packed);
            published = round + 1;
            std::fill(pixels.begin(), pixels.end(), 0x31 + (round & 1));
            assert(frame.submit(pixels.data(), width, height, 0, 0, width, height) == Update::post);
            while (checked < round + 1) std::this_thread::yield();
        }
    });
    for (int round = 0; round < 24; ++round) {
        while (published < round + 1) std::this_thread::yield();
        assert(frame.copy_to(out.data(), width, height, true));
        assert(out[0] == 0x31 || out[0] == 0x32);
        assert(std::all_of(out.begin(), out.end(), [&](auto pixel) { return pixel == out[0]; }));
        checked = round + 1;
    }
    producer.join();
    assert(frame.copy_to(out.data(), width, height, true) && out == pixels);
    std::puts("Concurrent consumer and final image verified");
}

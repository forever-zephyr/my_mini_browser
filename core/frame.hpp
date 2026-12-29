#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <memory>
#include <mutex>
#include <new>

namespace mini {
struct Frame {
    std::unique_ptr<unsigned char[]> pixels;
    int width{}, height{};
    int left{}, top{}, right{}, bottom{};
};

// The compositor supplies tightly packed 32-bit pixels under its own lock.
// Keep at most one pending UI notification, even during a resize storm.
class Frames {
    std::mutex mutex_;
    Frame pending_;
public:
    enum class Update { rejected, merged, post };
    Update submit(const unsigned char* data, int width, int height, int x, int y, int w, int h) {
        if (!data || width <= 0 || height <= 0 || w <= 0 || h <= 0) return Update::rejected;
        const auto count = static_cast<std::uint64_t>(width) * height;
        if (count > 16 * 1024 * 1024) return Update::rejected;
        const auto right = std::min<std::int64_t>(width, std::int64_t{x} + w);
        const auto bottom = std::min<std::int64_t>(height, std::int64_t{y} + h);
        x = std::max(0, x);
        y = std::max(0, y);
        if (x >= right || y >= bottom) return Update::rejected;

        std::lock_guard guard(mutex_);
        const bool post = !pending_.pixels;
        if (post || width != pending_.width || height != pending_.height) {
            std::unique_ptr<unsigned char[]> pixels(new (std::nothrow) unsigned char[count * 4]);
            if (!pixels) return Update::rejected;
            std::memcpy(pixels.get(), data, count * 4);
            pending_ = Frame{std::move(pixels), width, height, x, y, int(right), int(bottom)};
            if (!post) {
                pending_.left = pending_.top = 0;
                pending_.right = width;
                pending_.bottom = height;
            }
        } else {
            for (int row = y; row < bottom; ++row) {
                const auto offset = (std::size_t(row) * width + x) * 4;
                std::memcpy(pending_.pixels.get() + offset, data + offset, (right - x) * 4);
            }
            pending_.left = std::min(pending_.left, x);
            pending_.top = std::min(pending_.top, y);
            pending_.right = std::max(pending_.right, int(right));
            pending_.bottom = std::max(pending_.bottom, int(bottom));
        }
        return post ? Update::post : Update::merged;
    }
    Frame take() {
        std::lock_guard guard(mutex_);
        return std::move(pending_);
    }
};
} // namespace mini

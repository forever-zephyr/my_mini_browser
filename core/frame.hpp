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
    bool dirty_ = false;
    bool resized_ = false;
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
        const bool post = !dirty_;
        if (!pending_.pixels || width != pending_.width || height != pending_.height) {
            std::unique_ptr<unsigned char[]> pixels(new (std::nothrow) unsigned char[count * 4]);
            if (!pixels) return Update::rejected;
            std::memcpy(pixels.get(), data, count * 4);
            pending_ = Frame{std::move(pixels), width, height, x, y, int(right), int(bottom)};
            resized_ = true;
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
            pending_.left = post ? x : std::min(pending_.left, x);
            pending_.top = post ? y : std::min(pending_.top, y);
            pending_.right = post ? int(right) : std::max(pending_.right, int(right));
            pending_.bottom = post ? int(bottom) : std::max(pending_.bottom, int(bottom));
        }
        dirty_ = true;
        return post ? Update::post : Update::merged;
    }
    // The compositor hands off ownership. An Android tab instead retains one
    // complete backing store so it can restore a new bitmap without a repaint.
    Frame take() {
        std::lock_guard guard(mutex_);
        if (!dirty_) return {};
        dirty_ = resized_ = false;
        return std::move(pending_);
    }
    // Move an entire retained image out even after its last damage was sent.
    // A returned backing store always requires a complete refresh.
    Frame exchange(Frame next) {
        std::lock_guard guard(mutex_);
        std::swap(pending_, next);
        dirty_ = resized_ = bool(pending_.pixels);
        return next;
    }
    bool has_update() {
        std::lock_guard guard(mutex_);
        return dirty_;
    }
    bool copy_to(void* data, unsigned width, unsigned height, std::size_t stride, bool refresh) {
        std::lock_guard guard(mutex_);
        const auto& f = pending_;
        if (!data || !f.pixels || (!dirty_ && !refresh) ||
            width != unsigned(f.width) || height != unsigned(f.height) ||
            stride < width * 4 || stride > SIZE_MAX / height) return false;
        const bool full = refresh || resized_;
        const int left = full ? 0 : f.left, right = full ? f.width : f.right;
        const int top = full ? 0 : f.top, bottom = full ? f.height : f.bottom;
        auto* out = static_cast<unsigned char*>(data);
        for (int y = top; y < bottom; ++y) {
            std::memcpy(out + std::size_t(y) * stride + left * 4,
                        f.pixels.get() + (std::size_t(y) * width + left) * 4, (right - left) * 4);
        }
        dirty_ = resized_ = false;
        return true;
    }
};
} // namespace mini

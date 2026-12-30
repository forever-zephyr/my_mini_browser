#pragma once

#include "../core/frame.hpp"

// The source-built network archive renames its zlib symbols to keep them
// separate from Blink's copy. Use the matching declarations from that build.
#define compress2 mmb_net_compress2
#define uncompress mmb_net_uncompress
#include <zlib.h>
#undef uncompress
#undef compress2

namespace mini {
// submit() and compact() run serially on the MiniBlink UI thread. The
// service's main looper copies frames out to a newly mapped or live surface.
class PageFrame {
    Frames live_;
    std::mutex saved_mutex_;
    std::unique_ptr<unsigned char[]> saved_;
    unsigned width_{}, height_{};
    uLong saved_size_{};
public:
    struct Sizes { uLong raw{}, packed{}; };

    Frames::Update submit(const unsigned char* data, int w, int h, int x, int y, int dx, int dy) {
        auto result = live_.submit(data, w, h, x, y, dx, dy);
        // Even partial paints arrive with a complete compositor image.
        // After compaction the first accepted paint repopulates all pixels.
        if (saved_ && result != Frames::Update::rejected) {
            std::lock_guard guard(saved_mutex_);
            saved_.reset();
        }
        return result;
    }

    Sizes compact() {
        auto image = live_.exchange({});
        if (!image.pixels) return {};
        const uLong bytes = uLong(image.width) * image.height * 4;
        // Cap temporary output and only replace the raw image if the packed
        // representation uses at most half as much space. Keep no file copy.
        uLong capacity = std::min<uLong>(bytes / 2, 1024 * 1024);
        std::unique_ptr<unsigned char[]> work(new (std::nothrow) unsigned char[capacity]);
        if (work && mmb_net_compress2(work.get(), &capacity, image.pixels.get(),
                                      bytes, Z_BEST_SPEED) == Z_OK) {
            std::unique_ptr<unsigned char[]> packed(new (std::nothrow) unsigned char[capacity]);
            if (packed) {
                std::memcpy(packed.get(), work.get(), capacity);
                std::lock_guard guard(saved_mutex_);
                width_ = image.width;
                height_ = image.height;
                saved_size_ = capacity;
                saved_ = std::move(packed);
                return {bytes, capacity};
            }
        }
        live_.exchange(std::move(image));
        return {bytes, 0};
    }

    // The mapping is tightly packed. Decode straight into it on first use.
    // A resize waits for a matching repaint. Never publish a partial decode.
    bool copy_to(unsigned char* pixels, unsigned w, unsigned h, bool refresh) {
        if (refresh) {
            std::lock_guard guard(saved_mutex_);
            if (saved_) {
                if (!pixels || w != width_ || h != height_) return false;
                const uLong expected = uLong(w) * h * 4;
                uLong size = expected;
                return mmb_net_uncompress(pixels, &size, saved_.get(), saved_size_) == Z_OK &&
                       size == expected;
            }
        }
        return live_.copy_to(pixels, w, h, size_t(w) * 4, refresh);
    }
};
} // namespace mini

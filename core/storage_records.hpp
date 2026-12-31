#pragma once
#include <cstdint>
#include <cstring>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <utility>

// Compiled into the storage provider and the Android host. No STL object
// crosses the host/engine boundary. Preserve the exact UTF-16 code units,
// including embedded zeroes, unpaired surrogates and empty keys.
struct MmbStorageRecords {
    using Text = std::u16string;
    using Items = std::map<Text, Text>;
    using Changes = std::map<Text, std::optional<Text>>;
    static constexpr size_t quota = 10 * 1024 * 1024;
    static constexpr size_t maxFile = 5 * quota + 32;
    static constexpr std::string_view magic = "\xffMMBLS1\n";

    static bool take(std::string_view& data, Text& text) {
        uint32_t size;
        if (data.size() < sizeof(size)) return false;
        std::memcpy(&size, data.data(), sizeof(size));
        data.remove_prefix(sizeof(size));
        if (size > data.size()/2 || size > quota/2) return false;
        text.resize(size);
        if (size) std::memcpy(text.data(), data.data(), size*2);
        data.remove_prefix(size*2);
        return true;
    }
    static void append(std::string& data, const Text& text) {
        uint32_t size = static_cast<uint32_t>(text.size());
        data.append(reinterpret_cast<const char*>(&size), sizeof(size));
        data.append(reinterpret_cast<const char*>(text.data()), size*2);
    }
    template<class Convert>
    static bool parse(std::string_view data, Items& items, Convert convert) {
        if (data.size() > maxFile) return false;
        bool legacy = !data.starts_with(magic);
        if (!legacy) data.remove_prefix(magic.size());
        auto next = [&](Text& text) {
            if (!legacy) return take(data, text);
            constexpr std::string_view sep = "--mb-sep--\n";
            size_t n = data.find(sep);
            if (n == data.npos) return false;
            auto field = data.substr(0,n);
            data.remove_prefix(n+sep.size());
            return field == "--mb-ept--" || convert(field, text);
        };
        size_t used = 0;
        while (!data.empty()) {
            Text key, value;
            if (!next(key) || !next(value)) return false;
            used += 2*(key.size()+value.size());
            if (used > quota || !items.emplace(std::move(key), std::move(value)).second) return false;
        }
        return true;
    }
    static bool pack(const Items& items, std::string& bytes) {
        bytes.assign(magic);
        size_t used = 0;
        for (const auto& [key,value] : items) {
            used += 2*(key.size()+value.size());
            if (used > quota || bytes.size()+8+2*(key.size()+value.size()) > maxFile) return false;
            append(bytes, key);
            append(bytes, value);
        }
        return true;
    }
#ifdef __ANDROID__
    enum Operation : uint32_t { readArea = 1, existsArea, mergeArea, clearArea };
    using Allocate = char* (*)(void*, size_t);
    using Exchange = int (*)(uint32_t, const char*, size_t, const char*, size_t, void*, Allocate);
    // One checkpoint can remove an entire quota of old keys and insert a
    // different set. UINT32_MAX is a tombstone, distinct from a zero length.
    static constexpr size_t maxDelta = 2 * maxFile;
    static constexpr uint32_t erased = UINT32_MAX;
    static bool delta(const Changes& changes, std::string& bytes) {
        for (const auto& [key, value] : changes) {
            if (key.size() > quota/2 || (value && value->size() > quota/2) ||
                bytes.size()+8+2*(key.size()+(value ? value->size() : 0)) > maxDelta) return false;
            append(bytes, key);
            if (value) append(bytes, *value);
            else bytes.append(reinterpret_cast<const char*>(&erased), sizeof(erased));
        }
        return true;
    }
    static bool apply(std::string_view changes, Items& items) {
        if (changes.size() > maxDelta) return false;
        Text previous;
        bool first = true;
        size_t inserted = 0;
        while (!changes.empty()) {
            Text key;
            if (!take(changes, key) || (!first && key <= previous) || changes.size() < 4) return false;
            first = false;
            previous = std::move(key);
            uint32_t size;
            std::memcpy(&size, changes.data(), sizeof(size));
            if (size == erased) {
                items.erase(previous);
                changes.remove_prefix(sizeof(size));
            } else {
                Text value;
                if (!take(changes, value)) return false;
                // Distinct, ordered replacements must all fit in the final
                // area. Deletions can still free an entire old quota.
                inserted += 2*(previous.size()+value.size());
                if (inserted > quota) return false;
                items[previous] = std::move(value);
            }
        }
        return true;
    }
#endif
};

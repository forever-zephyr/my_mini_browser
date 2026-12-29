    sync_file_info info{};
    if (ioctl(fd, SYNC_IOC_FILE_INFO, &info) < 0 || info.status < 0)
        return FenceStatus::kInvalid;
    if (!info.status) return FenceStatus::kNotSignaled;
    if (!info.num_fences || info.num_fences > 65536) return FenceStatus::kInvalid;
    std::vector<sync_fence_info> points(info.num_fences);
    info.sync_fence_info = reinterpret_cast<uintptr_t>(points.data());
    if (ioctl(fd, SYNC_IOC_FILE_INFO, &info) < 0 || info.status != 1 || info.num_fences > points.size())
        return FenceStatus::kInvalid;
    uint64_t timestamp_ns = 0;
    for (size_t i = 0; i < info.num_fences; ++i)
        timestamp_ns = std::max<uint64_t>(timestamp_ns, points[i].timestamp_ns);
    if (!timestamp_ns || timestamp_ns > INT64_MAX) return FenceStatus::kInvalid;

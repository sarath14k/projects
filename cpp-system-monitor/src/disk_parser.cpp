#include "sysmon_parsers.hpp"

DiskInfo diskInfoFromStatvfs(const std::string& mount, const struct statvfs& stats) {
    DiskInfo info{mount, 0, 0, 0.0};

    const long double block_size = stats.f_frsize != 0 ? stats.f_frsize : stats.f_bsize;
    const long double total_bytes = stats.f_blocks * block_size;
    const long double free_bytes = stats.f_bavail * block_size;
    // f_bfree includes reserved blocks; f_bavail is what unprivileged users can use.
    const long double used_bytes = stats.f_blocks > stats.f_bfree
        ? (stats.f_blocks - stats.f_bfree) * block_size
        : 0;
    constexpr long double bytes_per_gb = 1024.0L * 1024.0L * 1024.0L;

    info.total_gb = static_cast<long>(total_bytes / bytes_per_gb);
    info.free_gb = static_cast<long>(free_bytes / bytes_per_gb);
    if (total_bytes > 0) {
        info.usage_percent = static_cast<double>(used_bytes * 100.0L / total_bytes);
    }
    return info;
}

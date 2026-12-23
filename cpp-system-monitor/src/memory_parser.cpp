#include "sysmon_parsers.hpp"

#include <string>

MemInfo parseMemInfo(const std::string& content) {
    MemInfo info;
    // Keep raw values in kB first so subtraction happens before unit conversion.
    long total_kb = 0;
    long avail_kb = 0;

    // Extract MemTotal from the line "MemTotal: <number> kB".
    size_t pos = content.find("MemTotal:");
    if (pos != std::string::npos) {
        const size_t start = pos + 9;  // Position after "MemTotal:".
        const size_t end = content.find(" kB", pos);
        if (end != std::string::npos) {
            try {
                total_kb = std::stol(content.substr(start, end - start));
            } catch (...) {
                // Malformed value leaves total_kb at zero.
            }
        }
    }

    // Extract MemAvailable from "MemAvailable: <number> kB".
    pos = content.find("MemAvailable:");
    if (pos != std::string::npos) {
        const size_t start = pos + 13;  // Position after "MemAvailable:".
        const size_t end = content.find(" kB", pos);
        if (end != std::string::npos) {
            try {
                avail_kb = std::stol(content.substr(start, end - start));
            } catch (...) {
                // Malformed value leaves avail_kb at zero.
            }
        }
    }

    if (total_kb > 0) {
        // Used memory is total minus available, clamped to avoid negatives.
        const long used_kb = total_kb > avail_kb ? total_kb - avail_kb : 0;
        constexpr long kb_per_gb = 1024 * 1024;
        // Store whole GiB (truncated) while computing percent from kB.
        info.total_gb = total_kb / kb_per_gb;
        info.used_gb = used_kb / kb_per_gb;
        info.usage_percent = static_cast<double>(used_kb) * 100.0 / total_kb;
    }

    return info;
}

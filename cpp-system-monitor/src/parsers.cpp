#include "sysmon_parsers.hpp"

#include <cctype>
#include <set>
#include <sstream>
#include <utility>

namespace {

std::string trim(const std::string& value) {
    size_t begin = 0;
    while (begin < value.size() &&
           std::isspace(static_cast<unsigned char>(value[begin])) != 0) {
        ++begin;
    }
    size_t end = value.size();
    while (end > begin &&
           std::isspace(static_cast<unsigned char>(value[end - 1])) != 0) {
        --end;
    }
    return value.substr(begin, end - begin);
}

}  // namespace

CpuInfo parseCpuInfo(const std::string& content) {
    CpuInfo info;
    int logical = 0;
    int cpu_cores_field = 0;
    std::string current_physical;
    std::string current_core;
    std::set<std::pair<std::string, std::string>> physical_cores;

    std::istringstream stream(content);
    std::string line;
    while (std::getline(stream, line)) {
        const size_t colon = line.find(':');
        if (colon == std::string::npos) {
            continue;
        }
        const std::string key = trim(line.substr(0, colon));
        const std::string value = trim(line.substr(colon + 1));

        if (key == "processor") {
            ++logical;
            current_physical.clear();
            current_core.clear();
        } else if (key == "model name" && info.model_name.empty()) {
            info.model_name = value;
        } else if (key == "cpu MHz" && info.frequency_mhz == 0.0) {
            try {
                info.frequency_mhz = std::stod(value);
            } catch (...) {
                // Leave frequency at zero if the value is malformed.
            }
        } else if (key == "physical id") {
            current_physical = value;
            if (!current_core.empty()) {
                physical_cores.emplace(current_physical, current_core);
            }
        } else if (key == "core id") {
            current_core = value;
            if (!current_physical.empty()) {
                physical_cores.emplace(current_physical, current_core);
            }
        } else if (key == "cpu cores" && cpu_cores_field == 0) {
            try {
                cpu_cores_field = std::stoi(value);
            } catch (...) {
                // Ignore malformed values.
            }
        }
    }

    info.threads = logical;
    if (!physical_cores.empty()) {
        info.cores = static_cast<int>(physical_cores.size());
    } else if (cpu_cores_field > 0) {
        info.cores = cpu_cores_field;
    } else {
        info.cores = logical;
    }

    return info;
}

MemInfo parseMemInfo(const std::string& content) {
    MemInfo info;
    long total_kb = 0;
    long avail_kb = 0;

    size_t pos = content.find("MemTotal:");
    if (pos != std::string::npos) {
        const size_t start = pos + 9;
        const size_t end = content.find(" kB", pos);
        if (end != std::string::npos) {
            try {
                total_kb = std::stol(content.substr(start, end - start));
            } catch (...) {
            }
        }
    }

    pos = content.find("MemAvailable:");
    if (pos != std::string::npos) {
        const size_t start = pos + 13;
        const size_t end = content.find(" kB", pos);
        if (end != std::string::npos) {
            try {
                avail_kb = std::stol(content.substr(start, end - start));
            } catch (...) {
            }
        }
    }

    if (total_kb > 0) {
        const long used_kb = total_kb > avail_kb ? total_kb - avail_kb : 0;
        constexpr long kb_per_gb = 1024 * 1024;
        info.total_gb = total_kb / kb_per_gb;
        info.used_gb = used_kb / kb_per_gb;
        info.usage_percent = static_cast<double>(used_kb) * 100.0 / total_kb;
    }

    return info;
}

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

std::string jsonEscape(const std::string& value) {
    std::ostringstream out;
    for (const char ch : value) {
        switch (ch) {
            case '"': out << "\\\""; break;
            case '\\': out << "\\\\"; break;
            case '\b': out << "\\b"; break;
            case '\f': out << "\\f"; break;
            case '\n': out << "\\n"; break;
            case '\r': out << "\\r"; break;
            case '\t': out << "\\t"; break;
            default:
                if (static_cast<unsigned char>(ch) < 0x20) {
                    const char* hex = "0123456789abcdef";
                    const unsigned char byte = static_cast<unsigned char>(ch);
                    out << "\\u00" << hex[byte >> 4] << hex[byte & 0x0f];
                } else {
                    out << ch;
                }
                break;
        }
    }
    return out.str();
}

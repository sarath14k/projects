#include <iostream>
#include <iomanip>
#include <string>
#include <fstream>
#include <iterator>
#include <sstream>
#include <optional>
#include <sys/statvfs.h>

// ========== Struct Definitions (at top) ==========
struct CpuInfo {
    std::string model_name;
    int cores{0};
    int threads{0};
    double frequency_mhz{0.0};
};

struct MemInfo {
    long total_gb{0};
    long used_gb{0};
    double usage_percent{0.0};
};

struct DiskInfo {
    std::string mount_point;
    long total_gb{0};
    long free_gb{0};
    double usage_percent{0.0};
};

// ========== Helper: read file ==========
static std::string readFile(const std::string& path) {
    std::ifstream t(path);
    return t.is_open() ? std::string(std::istreambuf_iterator<char>(t), {}) : "";
}

// ========== CpuInfo implementation ==========
CpuInfo getCpuInfo() {
    CpuInfo info;
    std::string content = readFile("/proc/cpuinfo");
    
    size_t pos = content.find("model name");
    if (pos != std::string::npos) {
        size_t start = content.find(":", pos) + 2;
        size_t end = content.find("\n", start);
        if (end != std::string::npos) {
            info.model_name = content.substr(start, end - start);
            while (!info.model_name.empty() && 
                   (info.model_name.front() == ' ' || info.model_name.front() == '\t')) {
                info.model_name.erase(0, 1);
            }
        }
    }
    
    // Count physical cores (unique core2* entries) - simplified
    info.cores = 0;
    // Just count processor entries as an approximation
    // In real code, would check core2* or physical id
    
    pos = content.find("cpu MHz");
    if (pos != std::string::npos) {
        size_t start = content.find(':', pos);
        size_t end = content.find('\n', start);
        if (start != std::string::npos && end != std::string::npos) {
            // /proc/cpuinfo reports this value per logical CPU; use the first one.
            info.frequency_mhz = std::stod(content.substr(start + 1, end - start - 1));
        }
    }
    
    return info;
}

// ========== MemInfo implementation ==========
MemInfo getMemInfo() {
    MemInfo info;
    std::string content = readFile("/proc/meminfo");
    
    long total_kb = 0;
    long avail_kb = 0;

    size_t pos = content.find("MemTotal:");
    if (pos != std::string::npos) {
        size_t start = pos + 9;
        size_t end = content.find(" kB", pos);
        if (end != std::string::npos) {
            total_kb = std::stol(content.substr(start, end - start));
        }
    }
    
    pos = content.find("MemAvailable:");
    if (pos != std::string::npos) {
        size_t start = pos + 13;
        size_t end = content.find(" kB", pos);
        if (end != std::string::npos) {
            avail_kb = std::stol(content.substr(start, end - start));
        }
    }

    if (total_kb > 0) {
        // Keep calculations in kB until after subtraction to avoid mixing units.
        const long used_kb = total_kb > avail_kb ? total_kb - avail_kb : 0;
        constexpr long kb_per_gb = 1024 * 1024;
        info.total_gb = total_kb / kb_per_gb;
        info.used_gb = used_kb / kb_per_gb;
        info.usage_percent = static_cast<double>(used_kb) * 100.0 / total_kb;
    }

    return info;
}

// --- DiskInfo implementation ---
std::optional<DiskInfo> getDiskInfo(const std::string& mount) {
    DiskInfo info{mount, 0, 0, 0.0};
    struct statvfs stats {};
    if (statvfs(mount.c_str(), &stats) != 0) {
        return std::nullopt;
    }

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

// --- Main ---
int main() {
    CpuInfo cpu = getCpuInfo();
    MemInfo mem = getMemInfo();
    auto disk = getDiskInfo("/");
    
    std::cout << "▲ System Monitor (C++ Demo)\n";
    std::cout << "├─ CPU: " << cpu.model_name.substr(0, 30) << "\n";
    std::cout << "│  Freq: " << std::fixed << std::setprecision(1) << cpu.frequency_mhz << " MHz\n";
    std::cout << "├─ RAM: " << std::fixed << std::setprecision(1)
              << mem.used_gb << "/" << mem.total_gb << " GB (" 
              << mem.usage_percent << "%)\n";
    if (disk.has_value()) {
        std::cout << "├─ Disk /: " << disk->total_gb << "G total, "
                  << disk->free_gb << "G free (" << disk->usage_percent << "%)\n";
    } else {
        std::cout << "├─ Disk /: unable to read\n";
    }
    std::cout << "└─ Type: " << (sizeof(void*) == 8 ? "64-bit" : "32-bit") << " system\n";
    
    return 0;
}

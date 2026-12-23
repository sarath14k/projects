#pragma once

#include <string>
#include <vector>
#include <optional>
#include <sstream>
#include <iomanip>

struct GpuTemp {
    std::string label;
    std::string sensor;
    double value;
    std::string status;
};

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

class SystemMonitor {
public:
    SystemMonitor() = default;

    std::vector<GpuTemp> readGpuTemps() const;
    CpuInfo readCpuInfo() const;
    MemInfo readMemInfo() const;
    std::optional<DiskInfo> readDiskInfo(const std::string& mount) const;
    std::string getSummary() const;
    std::string toJson() const;
};

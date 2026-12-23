#pragma once

#include <optional>
#include <string>
#include <vector>

// One temperature sensor reading from /sys/class/hwmon.
struct GpuTemp {
    std::string label;   // hwmon device name (e.g. amdgpu, k10temp, nvme)
    std::string sensor;  // sensor file name without "_input" (e.g. temp1)
    double value{0.0};   // temperature in degrees Celsius
    std::string status;  // "ok", "warm", or "hot"
};

// Parsed data from /proc/cpuinfo.
struct CpuInfo {
    std::string model_name;    // first "model name" field
    int cores{0};              // unique physical cores
    int threads{0};            // logical processors
    double frequency_mhz{0.0}; // first "cpu MHz" value
};

// Parsed data from /proc/meminfo, stored in whole GiB.
struct MemInfo {
    long total_gb{0};
    long used_gb{0};
    double usage_percent{0.0};
};

// Filesystem statistics for one mount point, stored in whole GiB.
struct DiskInfo {
    std::string mount_point;
    long total_gb{0};
    long free_gb{0};        // space available to unprivileged users
    double usage_percent{0.0};
};

// Reads live system data from /proc, /sys, and statvfs().
class SystemMonitor {
public:
    SystemMonitor() = default;

    // Scan all /sys/class/hwmon temperature inputs.
    std::vector<GpuTemp> readGpuTemps() const;
    // Read and parse /proc/cpuinfo.
    CpuInfo readCpuInfo() const;
    // Read and parse /proc/meminfo.
    MemInfo readMemInfo() const;
    // Query a mount point with statvfs(); std::nullopt if it cannot be read.
    std::optional<DiskInfo> readDiskInfo(const std::string& mount) const;
    // Human-readable summary for "/" including temperature sensors.
    std::string getSummary() const;
    // Single-line JSON snapshot for "/" including temperature sensors.
    std::string toJson() const;
};

// Pure formatting helpers shared by the CLI and tests.
std::string formatSummary(const CpuInfo& cpu, const MemInfo& mem,
                          const std::vector<DiskInfo>& disks,
                          const std::vector<GpuTemp>& gpus);
std::string formatJson(const CpuInfo& cpu, const MemInfo& mem,
                       const std::vector<DiskInfo>& disks,
                       const std::vector<GpuTemp>& gpus);

// Escape a string for safe inclusion inside a JSON string literal.
std::string jsonEscape(const std::string& value);

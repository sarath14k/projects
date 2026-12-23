#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace sysmon {

// CPU utilization and load averages.
struct CpuStats {
    double usage_percent = 0.0;
    double load1 = 0.0;
    double load5 = 0.0;
    double load15 = 0.0;
};

// Memory usage in MiB (meminfo kB / 1024).
struct MemoryStats {
    double total_mb = 0.0;
    double used_mb = 0.0;
    double usage_percent = 0.0;
};

// One hwmon temperature input. Status is "ok", "warm" or "hot".
struct Temperature {
    std::string label;   // hwmon "name" file, e.g. "k10temp"
    std::string sensor;  // input basename without "_input", e.g. "temp1"
    double value_c = 0.0;
    std::string status;
};

// One filesystem usage entry. Sizes are GiB (bytes / 1024^3).
struct DiskStats {
    std::string mount;
    double total_gb = 0.0;
    double free_gb = 0.0;
    double usage_percent = 0.0;
};

// Complete single-line snapshot payload.
struct Snapshot {
    CpuStats cpu;
    MemoryStats memory;
    std::vector<Temperature> temperatures;
    std::vector<DiskStats> disks;
    double uptime_seconds = 0.0;
    std::int64_t timestamp = 0;  // Unix epoch seconds
};

}  // namespace sysmon

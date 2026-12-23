#pragma once

#include <string>
#include <vector>

#include "sysmon/types.hpp"

namespace sysmon {

// Collects system metrics from /proc, /sys/class/hwmon and statvfs(3).
//
// CPU usage is derived from deltas of the aggregate "cpu" line in /proc/stat.
// collect_once() takes its own ~100 ms sample; collect() reuses the previous
// sample kept by the collector, which makes it suitable for a periodic daemon.
class MetricsCollector {
public:
    explicit MetricsCollector(std::vector<std::string> disk_mounts);

    // Read one CPU sample and remember it as the baseline for collect().
    // Returns false if /proc/stat could not be parsed.
    bool seed_cpu();

    // Sample CPU usage over roughly 100 ms, then gather all other metrics.
    // Also stores the final CPU sample as the baseline for later collect() calls.
    Snapshot collect_once();

    // Sample CPU usage relative to the previous sample (or 0% if none exists),
    // then gather all other metrics.
    Snapshot collect();

private:
    Snapshot collect_with_cpu(double usage_percent) const;

    std::vector<std::string> disk_mounts_;
    unsigned long long previous_total_ = 0;
    unsigned long long previous_idle_ = 0;
    bool has_previous_cpu_ = false;
};

}  // namespace sysmon

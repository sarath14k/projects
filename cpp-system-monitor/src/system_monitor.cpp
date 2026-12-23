#include "system_monitor.hpp"
#include "file_utils.hpp"
#include "sysmon_parsers.hpp"

#include <sys/statvfs.h>
#include <vector>

CpuInfo SystemMonitor::readCpuInfo() const {
    // Snapshot /proc/cpuinfo and hand the text to the pure parser.
    return parseCpuInfo(sysmon::readFile("/proc/cpuinfo"));
}

MemInfo SystemMonitor::readMemInfo() const {
    // Snapshot /proc/meminfo and hand the text to the pure parser.
    return parseMemInfo(sysmon::readFile("/proc/meminfo"));
}

std::optional<DiskInfo> SystemMonitor::readDiskInfo(const std::string& mount) const {
    // Query the kernel for filesystem statistics on the requested mount.
    struct statvfs stats {};
    if (statvfs(mount.c_str(), &stats) != 0) {
        // Missing mount or permission failure -> caller decides how to report it.
        return std::nullopt;
    }
    // Convert raw block counts into GiB and usage percentage.
    return diskInfoFromStatvfs(mount, stats);
}

std::string SystemMonitor::getSummary() const {
    // Collect root filesystem info when available.
    std::vector<DiskInfo> disks;
    if (auto disk = readDiskInfo("/")) {
        disks.push_back(*disk);
    }
    // Delegate formatting to the pure text formatter.
    return formatSummary(readCpuInfo(), readMemInfo(), disks, readGpuTemps());
}

std::string SystemMonitor::toJson() const {
    // Same data collection as getSummary(), but rendered as JSON.
    std::vector<DiskInfo> disks;
    if (auto disk = readDiskInfo("/")) {
        disks.push_back(*disk);
    }
    return formatJson(readCpuInfo(), readMemInfo(), disks, readGpuTemps());
}

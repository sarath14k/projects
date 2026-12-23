#include "system_monitor.hpp"
#include "file_utils.hpp"
#include "sysmon_parsers.hpp"

#include <sys/statvfs.h>
#include <vector>

CpuInfo SystemMonitor::readCpuInfo() const {
    return parseCpuInfo(sysmon::readFile("/proc/cpuinfo"));
}

MemInfo SystemMonitor::readMemInfo() const {
    return parseMemInfo(sysmon::readFile("/proc/meminfo"));
}

std::optional<DiskInfo> SystemMonitor::readDiskInfo(const std::string& mount) const {
    struct statvfs stats {};
    if (statvfs(mount.c_str(), &stats) != 0) {
        return std::nullopt;
    }
    return diskInfoFromStatvfs(mount, stats);
}

std::string SystemMonitor::getSummary() const {
    std::vector<DiskInfo> disks;
    if (auto disk = readDiskInfo("/")) {
        disks.push_back(*disk);
    }
    return formatSummary(readCpuInfo(), readMemInfo(), disks, readGpuTemps());
}

std::string SystemMonitor::toJson() const {
    std::vector<DiskInfo> disks;
    if (auto disk = readDiskInfo("/")) {
        disks.push_back(*disk);
    }
    return formatJson(readCpuInfo(), readMemInfo(), disks, readGpuTemps());
}

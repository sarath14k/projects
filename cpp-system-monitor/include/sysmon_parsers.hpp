#pragma once

#include <string>
#include <sys/statvfs.h>

#include "system_monitor.hpp"

// Parse /proc/cpuinfo text into CPU information.
CpuInfo parseCpuInfo(const std::string& content);

// Parse /proc/meminfo text into memory information.
MemInfo parseMemInfo(const std::string& content);

// Convert statvfs() output for a mount point into DiskInfo.
DiskInfo diskInfoFromStatvfs(const std::string& mount, const struct statvfs& stats);

// Escape a string for safe inclusion inside a JSON string literal.
std::string jsonEscape(const std::string& value);

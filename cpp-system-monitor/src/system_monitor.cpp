#include "system_monitor.hpp"
#include "sysmon_parsers.hpp"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iterator>
#include <sstream>
#include <sys/statvfs.h>

namespace {

std::string readFile(const std::string& path) {
    std::ifstream stream(path);
    if (!stream.is_open()) {
        return "";
    }
    return std::string(std::istreambuf_iterator<char>(stream), {});
}

std::optional<double> readNumberFile(const std::string& path) {
    const std::string content = readFile(path);
    if (content.empty()) {
        return std::nullopt;
    }
    try {
        return std::stod(content);
    } catch (...) {
        return std::nullopt;
    }
}

}  // namespace

std::vector<GpuTemp> SystemMonitor::readGpuTemps() const {
    std::vector<GpuTemp> temps;
    std::error_code ec;
    const std::filesystem::path hwmon_root("/sys/class/hwmon");
    if (!std::filesystem::is_directory(hwmon_root, ec)) {
        return temps;
    }

    for (const auto& entry : std::filesystem::directory_iterator(hwmon_root, ec)) {
        if (ec) {
            break;
        }
        const std::string dir_name = entry.path().filename().string();
        if (dir_name.rfind("hwmon", 0) != 0) {
            continue;
        }

        std::string label = readFile((entry.path() / "name").string());
        while (!label.empty() &&
               (label.back() == '\n' || label.back() == '\r' || label.back() == ' ')) {
            label.pop_back();
        }
        if (label.empty()) {
            label = dir_name;
        }

        std::error_code iter_ec;
        for (const auto& sensor_entry :
             std::filesystem::directory_iterator(entry.path(), iter_ec)) {
            if (iter_ec) {
                break;
            }
            const std::string filename = sensor_entry.path().filename().string();
            const std::string suffix = "_input";
            if (filename.rfind("temp", 0) != 0 ||
                filename.size() <= suffix.size() ||
                filename.compare(filename.size() - suffix.size(), suffix.size(), suffix) != 0) {
                continue;
            }

            const auto raw = readNumberFile(sensor_entry.path().string());
            if (!raw.has_value()) {
                continue;
            }

            const std::string sensor = filename.substr(0, filename.size() - suffix.size());
            GpuTemp temp;
            temp.label = label;
            temp.sensor = sensor;
            temp.value = *raw / 1000.0;

            const auto max_value =
                readNumberFile((entry.path() / (sensor + "_max")).string());
            if (max_value.has_value() && *max_value > 0 && *raw >= *max_value) {
                temp.status = "hot";
            } else if (temp.value >= 80.0) {
                temp.status = "hot";
            } else if (temp.value >= 70.0) {
                temp.status = "warm";
            } else {
                temp.status = "ok";
            }
            temps.push_back(temp);
        }
    }

    std::sort(temps.begin(), temps.end(), [](const GpuTemp& a, const GpuTemp& b) {
        if (a.label != b.label) {
            return a.label < b.label;
        }
        return a.sensor < b.sensor;
    });
    return temps;
}

CpuInfo SystemMonitor::readCpuInfo() const {
    return parseCpuInfo(readFile("/proc/cpuinfo"));
}

MemInfo SystemMonitor::readMemInfo() const {
    return parseMemInfo(readFile("/proc/meminfo"));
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

std::string formatSummary(const CpuInfo& cpu, const MemInfo& mem,
                          const std::vector<DiskInfo>& disks,
                          const std::vector<GpuTemp>& gpus) {
    std::vector<std::vector<std::string>> blocks;

    std::vector<std::string> cpu_lines;
    cpu_lines.push_back("CPU: " + (cpu.model_name.empty() ? "unknown" : cpu.model_name));
    {
        std::ostringstream freq;
        freq << std::fixed << std::setprecision(1) << cpu.frequency_mhz;
        cpu_lines.push_back("Freq: " + freq.str() + " MHz");
    }
    if (cpu.cores > 0 || cpu.threads > 0) {
        std::ostringstream cores;
        cores << "Cores: " << cpu.cores << " physical, " << cpu.threads << " logical";
        cpu_lines.push_back(cores.str());
    }
    blocks.push_back(cpu_lines);

    {
        std::ostringstream ram;
        ram << std::fixed << std::setprecision(1)
            << "RAM: " << mem.used_gb << "/" << mem.total_gb << " GB ("
            << mem.usage_percent << "%)";
        blocks.push_back({ram.str()});
    }

    for (const auto& disk : disks) {
        std::ostringstream line;
        line << std::fixed << std::setprecision(1)
             << "Disk " << disk.mount_point << ": " << disk.total_gb
             << "G total, " << disk.free_gb << "G free ("
             << disk.usage_percent << "%)";
        blocks.push_back({line.str()});
    }

    for (const auto& gpu : gpus) {
        std::ostringstream line;
        line << std::fixed << std::setprecision(1)
             << "Temp " << gpu.sensor << " (" << gpu.label << "): "
             << gpu.value << "\xC2\xB0" << "C [" << gpu.status << "]";
        blocks.push_back({line.str()});
    }

    blocks.push_back({"Type: " + std::string(sizeof(void*) == 8 ? "64-bit" : "32-bit") +
                      " system"});

    std::ostringstream out;
    out << "\xE2\x96\xB2 System Monitor\n";
    for (size_t i = 0; i < blocks.size(); ++i) {
        const bool last = i + 1 == blocks.size();
        const std::string branch = last ? "\xE2\x94\x94\xE2\x94\x80 " : "\xE2\x94\x9C\xE2\x94\x80 ";
        const std::string continuation = last ? "   " : "\xE2\x94\x82  ";
        for (size_t j = 0; j < blocks[i].size(); ++j) {
            out << (j == 0 ? branch : continuation) << blocks[i][j] << "\n";
        }
    }
    return out.str();
}

std::string formatJson(const CpuInfo& cpu, const MemInfo& mem,
                       const std::vector<DiskInfo>& disks,
                       const std::vector<GpuTemp>& gpus) {
    std::ostringstream out;
    out << std::fixed << std::setprecision(1);
    out << "{";
    out << "\"cpu\":{\"model\":\"" << jsonEscape(cpu.model_name)
        << "\",\"cores\":" << cpu.cores
        << ",\"threads\":" << cpu.threads
        << ",\"frequency_mhz\":" << cpu.frequency_mhz << "},";
    out << "\"memory\":{\"total_gb\":" << mem.total_gb
        << ",\"used_gb\":" << mem.used_gb
        << ",\"usage_percent\":" << mem.usage_percent << "},";
    out << "\"disks\":[";
    for (size_t i = 0; i < disks.size(); ++i) {
        if (i > 0) {
            out << ",";
        }
        out << "{\"mount\":\"" << jsonEscape(disks[i].mount_point)
            << "\",\"total_gb\":" << disks[i].total_gb
            << ",\"free_gb\":" << disks[i].free_gb
            << ",\"usage_percent\":" << disks[i].usage_percent << "}";
    }
    out << "],\"temperatures\":[";
    for (size_t i = 0; i < gpus.size(); ++i) {
        if (i > 0) {
            out << ",";
        }
        out << "{\"label\":\"" << jsonEscape(gpus[i].label)
            << "\",\"sensor\":\"" << jsonEscape(gpus[i].sensor)
            << "\",\"value\":" << gpus[i].value
            << ",\"status\":\"" << jsonEscape(gpus[i].status) << "\"}";
    }
    out << "],\"arch\":\"" << (sizeof(void*) == 8 ? "64-bit" : "32-bit") << "\"}";
    return out.str();
}

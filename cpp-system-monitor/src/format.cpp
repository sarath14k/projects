#include "system_monitor.hpp"

#include <iomanip>
#include <sstream>
#include <string>
#include <vector>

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

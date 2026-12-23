#include "sysmon_parsers.hpp"

#include <cctype>
#include <set>
#include <sstream>
#include <utility>

namespace {

std::string trim(const std::string& value) {
    size_t begin = 0;
    while (begin < value.size() &&
           std::isspace(static_cast<unsigned char>(value[begin])) != 0) {
        ++begin;
    }
    size_t end = value.size();
    while (end > begin &&
           std::isspace(static_cast<unsigned char>(value[end - 1])) != 0) {
        --end;
    }
    return value.substr(begin, end - begin);
}

}  // namespace

CpuInfo parseCpuInfo(const std::string& content) {
    CpuInfo info;
    int logical = 0;
    int cpu_cores_field = 0;
    std::string current_physical;
    std::string current_core;
    std::set<std::pair<std::string, std::string>> physical_cores;

    std::istringstream stream(content);
    std::string line;
    while (std::getline(stream, line)) {
        const size_t colon = line.find(':');
        if (colon == std::string::npos) {
            continue;
        }
        const std::string key = trim(line.substr(0, colon));
        const std::string value = trim(line.substr(colon + 1));

        if (key == "processor") {
            ++logical;
            current_physical.clear();
            current_core.clear();
        } else if (key == "model name" && info.model_name.empty()) {
            info.model_name = value;
        } else if (key == "cpu MHz" && info.frequency_mhz == 0.0) {
            try {
                info.frequency_mhz = std::stod(value);
            } catch (...) {
                // Leave frequency at zero if the value is malformed.
            }
        } else if (key == "physical id") {
            current_physical = value;
            if (!current_core.empty()) {
                physical_cores.emplace(current_physical, current_core);
            }
        } else if (key == "core id") {
            current_core = value;
            if (!current_physical.empty()) {
                physical_cores.emplace(current_physical, current_core);
            }
        } else if (key == "cpu cores" && cpu_cores_field == 0) {
            try {
                cpu_cores_field = std::stoi(value);
            } catch (...) {
                // Ignore malformed values.
            }
        }
    }

    info.threads = logical;
    if (!physical_cores.empty()) {
        info.cores = static_cast<int>(physical_cores.size());
    } else if (cpu_cores_field > 0) {
        info.cores = cpu_cores_field;
    } else {
        info.cores = logical;
    }

    return info;
}

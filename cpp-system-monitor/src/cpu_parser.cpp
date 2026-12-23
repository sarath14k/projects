#include "sysmon_parsers.hpp"

#include <cctype>
#include <set>
#include <sstream>
#include <utility>

namespace {

// Strip leading and trailing whitespace from a line fragment.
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
    int logical = 0;          // Number of "processor" entries seen.
    int cpu_cores_field = 0;  // First "cpu cores" value, used as fallback.
    std::string current_physical;  // Current block's "physical id".
    std::string current_core;      // Current block's "core id".
    // Unique (physical id, core id) pairs represent physical cores.
    std::set<std::pair<std::string, std::string>> physical_cores;

    // /proc/cpuinfo is a sequence of key : value lines grouped per processor.
    std::istringstream stream(content);
    std::string line;
    while (std::getline(stream, line)) {
        // Ignore lines that do not contain a key/value separator.
        const size_t colon = line.find(':');
        if (colon == std::string::npos) {
            continue;
        }
        const std::string key = trim(line.substr(0, colon));
        const std::string value = trim(line.substr(colon + 1));

        if (key == "processor") {
            // A new processor block starts; reset per-block identifiers.
            ++logical;
            current_physical.clear();
            current_core.clear();
        } else if (key == "model name" && info.model_name.empty()) {
            // Keep the first model name only.
            info.model_name = value;
        } else if (key == "cpu MHz" && info.frequency_mhz == 0.0) {
            // Frequency varies per logical CPU; use the first valid reading.
            try {
                info.frequency_mhz = std::stod(value);
            } catch (...) {
                // Leave frequency at zero if the value is malformed.
            }
        } else if (key == "physical id") {
            // Record the socket id; combine with core id if already seen.
            current_physical = value;
            if (!current_core.empty()) {
                physical_cores.emplace(current_physical, current_core);
            }
        } else if (key == "core id") {
            // Record the core id; combine with physical id if already seen.
            current_core = value;
            if (!current_physical.empty()) {
                physical_cores.emplace(current_physical, current_core);
            }
        } else if (key == "cpu cores" && cpu_cores_field == 0) {
            // Keep the first cores-per-socket field as a fallback.
            try {
                cpu_cores_field = std::stoi(value);
            } catch (...) {
                // Ignore malformed values.
            }
        }
    }

    // Logical thread count is simply the number of processor blocks.
    info.threads = logical;
    // Prefer unique core-id pairs, then "cpu cores", then the logical count.
    if (!physical_cores.empty()) {
        info.cores = static_cast<int>(physical_cores.size());
    } else if (cpu_cores_field > 0) {
        info.cores = cpu_cores_field;
    } else {
        info.cores = logical;
    }

    return info;
}

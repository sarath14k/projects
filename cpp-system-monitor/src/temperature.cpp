#include "system_monitor.hpp"
#include "file_utils.hpp"

#include <algorithm>
#include <filesystem>
#include <string>
#include <vector>

std::vector<GpuTemp> SystemMonitor::readGpuTemps() const {
    std::vector<GpuTemp> temps;
    std::error_code ec;
    const std::filesystem::path hwmon_root("/sys/class/hwmon");
    // If hwmon is unavailable (e.g. non-Linux or restricted container), return none.
    if (!std::filesystem::is_directory(hwmon_root, ec)) {
        return temps;
    }

    // Each hwmonN directory represents one hardware monitoring device.
    for (const auto& entry : std::filesystem::directory_iterator(hwmon_root, ec)) {
        if (ec) {
            break;
        }
        const std::string dir_name = entry.path().filename().string();
        if (dir_name.rfind("hwmon", 0) != 0) {
            continue;
        }

        // Prefer the human-readable driver/device name from the "name" file.
        std::string label = sysmon::readFile((entry.path() / "name").string());
        while (!label.empty() &&
               (label.back() == '\n' || label.back() == '\r' || label.back() == ' ')) {
            label.pop_back();
        }
        // Fall back to the hwmonN directory name if the name file is missing.
        if (label.empty()) {
            label = dir_name;
        }

        // Scan this device for temp*_input files.
        std::error_code iter_ec;
        for (const auto& sensor_entry :
             std::filesystem::directory_iterator(entry.path(), iter_ec)) {
            if (iter_ec) {
                break;
            }
            const std::string filename = sensor_entry.path().filename().string();
            const std::string suffix = "_input";
            // Select only names of the form tempN_input.
            if (filename.rfind("temp", 0) != 0 ||
                filename.size() <= suffix.size() ||
                filename.compare(filename.size() - suffix.size(), suffix.size(), suffix) != 0) {
                continue;
            }

            // Read the raw millidegree value; skip unreadable sensors.
            const auto raw = sysmon::readNumberFile(sensor_entry.path().string());
            if (!raw.has_value()) {
                continue;
            }

            // Derive the sensor prefix (e.g. "temp1" from "temp1_input").
            const std::string sensor = filename.substr(0, filename.size() - suffix.size());
            GpuTemp temp;
            temp.label = label;
            temp.sensor = sensor;
            // hwmon reports millidegrees Celsius; convert to degrees Celsius.
            temp.value = *raw / 1000.0;

            // Use the driver's tempN_max limit when available, then heuristics.
            const auto max_value =
                sysmon::readNumberFile((entry.path() / (sensor + "_max")).string());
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

    // Stable ordering by device label, then sensor name.
    std::sort(temps.begin(), temps.end(), [](const GpuTemp& a, const GpuTemp& b) {
        if (a.label != b.label) {
            return a.label < b.label;
        }
        return a.sensor < b.sensor;
    });
    return temps;
}

#include "sysmon/metrics.hpp"

#include <glob.h>
#include <sys/statvfs.h>

#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cctype>
#include <cstddef>
#include <ctime>
#include <fstream>
#include <sstream>
#include <string>
#include <utility>
#include <vector>

namespace sysmon {
namespace {

constexpr const char* kProcStatPath = "/proc/stat";
constexpr const char* kProcLoadavgPath = "/proc/loadavg";
constexpr const char* kProcMeminfoPath = "/proc/meminfo";
constexpr const char* kProcUptimePath = "/proc/uptime";
constexpr const char* kHwmonTempPattern = "/sys/class/hwmon/hwmon*/temp*_input";

constexpr double kBytesPerGiB = 1024.0 * 1024.0 * 1024.0;
constexpr double kKbPerMiB = 1024.0;
constexpr double kMilliDegreesPerDegree = 1000.0;

constexpr double kHotTemperatureC = 80.0;
constexpr double kWarmTemperatureC = 70.0;

// CPU counters read from the aggregate "cpu" line in /proc/stat.
// total includes user..steal (guest time is already accounted in user/nice);
// idle includes idle+iowait so "busy" is everything else.
struct CpuTimes {
    unsigned long long total = 0;
    unsigned long long idle = 0;
};

double clamp_percent(double value)
{
    if (!std::isfinite(value)) {
        return 0.0;
    }
    return std::clamp(value, 0.0, 100.0);
}

// Read the first line of /proc/stat and sum its CPU counters.
bool read_cpu_times(CpuTimes& out)
{
    std::ifstream input(kProcStatPath);
    if (!input) {
        return false;
    }

    std::string line;
    if (!std::getline(input, line)) {
        return false;
    }

    std::istringstream fields(line);
    std::string key;
    if (!(fields >> key) || key != "cpu") {
        return false;
    }

    // user nice system idle iowait irq softirq steal [guest guest_nice]
    std::array<unsigned long long, 8> values{};
    std::size_t count = 0;
    unsigned long long value = 0;
    while (count < values.size() && (fields >> value)) {
        values[count] = value;
        ++count;
    }

    // At minimum user, nice, system and idle must be present.
    if (count < 4) {
        return false;
    }

    unsigned long long total = 0;
    for (std::size_t i = 0; i < count; ++i) {
        total += values[i];
    }

    out.total = total;
    out.idle = values[3] + values[4];  // iowait is 0 when only 4 fields exist
    return true;
}

// Busy CPU percentage between two counter snapshots.
double cpu_usage_between(const CpuTimes& previous, const CpuTimes& current)
{
    if (current.total <= previous.total) {
        return 0.0;
    }

    const double total_delta = static_cast<double>(current.total - previous.total);
    const double idle_delta = current.idle > previous.idle
        ? static_cast<double>(current.idle - previous.idle)
        : 0.0;
    const double busy_delta = total_delta > idle_delta ? total_delta - idle_delta : 0.0;
    return clamp_percent(busy_delta / total_delta * 100.0);
}

// Sleep for a fixed interval, resuming after signals that interrupt nanosleep.
void sleep_milliseconds(long milliseconds)
{
    struct timespec request {};
    request.tv_sec = milliseconds / 1000;
    request.tv_nsec = (milliseconds % 1000) * 1000000L;
    while (::nanosleep(&request, &request) != 0 && errno == EINTR) {
        // nanosleep updates request with the remaining time; retry it.
    }
}

// /proc/loadavg starts with the 1, 5 and 15 minute load averages.
bool read_load_averages(double& load1, double& load5, double& load15)
{
    std::ifstream input(kProcLoadavgPath);
    double first = 0.0;
    double second = 0.0;
    double third = 0.0;
    if (!(input >> first >> second >> third)) {
        return false;
    }
    if (!std::isfinite(first) || !std::isfinite(second) || !std::isfinite(third)) {
        return false;
    }

    load1 = first;
    load5 = second;
    load15 = third;
    return true;
}

// Memory totals from MemTotal/MemAvailable in /proc/meminfo.
MemoryStats read_memory()
{
    MemoryStats stats;

    std::ifstream input(kProcMeminfoPath);
    if (!input) {
        return stats;
    }

    long long total_kb = -1;
    long long available_kb = -1;
    std::string line;
    while (std::getline(input, line)) {
        std::istringstream fields(line);
        std::string key;
        long long value = 0;
        if (!(fields >> key >> value)) {
            continue;
        }
        if (key == "MemTotal:") {
            total_kb = value;
        } else if (key == "MemAvailable:") {
            available_kb = value;
        }
    }

    if (total_kb <= 0) {
        return stats;
    }
    if (available_kb < 0 || available_kb > total_kb) {
        // Missing MemAvailable is treated as no available memory; a bogus
        // larger value is clamped to the total.
        available_kb = available_kb < 0 ? 0 : total_kb;
    }

    const long long used_kb = total_kb - available_kb;
    stats.total_mb = static_cast<double>(total_kb) / kKbPerMiB;
    stats.used_mb = static_cast<double>(used_kb) / kKbPerMiB;
    stats.usage_percent = clamp_percent(
        static_cast<double>(used_kb) / static_cast<double>(total_kb) * 100.0);
    return stats;
}

// First number in /proc/uptime is seconds since boot.
double read_uptime_seconds()
{
    std::ifstream input(kProcUptimePath);
    double uptime = 0.0;
    if (!(input >> uptime) || !std::isfinite(uptime) || uptime < 0.0) {
        return 0.0;
    }
    return uptime;
}

// Read a small text file and strip surrounding whitespace.
bool read_trimmed_file(const std::string& path, std::string& out)
{
    std::ifstream input(path);
    if (!input) {
        return false;
    }

    std::string line;
    if (!std::getline(input, line)) {
        return false;
    }

    const std::size_t first = line.find_first_not_of(" \t\r\n");
    if (first == std::string::npos) {
        out.clear();
        return true;
    }
    const std::size_t last = line.find_last_not_of(" \t\r\n");
    out = line.substr(first, last - first + 1);
    return true;
}

// Read a sysfs numeric attribute. Missing files or garbage return false.
bool read_number_file(const std::string& path, double& out)
{
    std::ifstream input(path);
    double value = 0.0;
    if (!(input >> value) || !std::isfinite(value)) {
        return false;
    }
    out = value;
    return true;
}

// Collect all readable hwmon temperature inputs and classify their status.
std::vector<Temperature> read_temperatures()
{
    std::vector<Temperature> temperatures;

    glob_t matches {};
    const int glob_result = ::glob(kHwmonTempPattern, GLOB_NOSORT, nullptr, &matches);
    if (glob_result != 0) {
        return temperatures;  // no hwmon sensors, or glob failure: report none
    }

    for (std::size_t i = 0; i < matches.gl_pathc; ++i) {
        const std::string input_path(matches.gl_pathv[i]);
        const std::size_t slash = input_path.rfind('/');
        if (slash == std::string::npos) {
            continue;
        }

        const std::string directory = input_path.substr(0, slash);
        const std::string filename = input_path.substr(slash + 1);

        // Expected basename: temp<digits>_input.
        constexpr std::size_t kSuffixLength = 6;  // strlen("_input")
        if (filename.size() <= kSuffixLength
            || filename.compare(filename.size() - kSuffixLength, kSuffixLength, "_input") != 0) {
            continue;
        }
        const std::string sensor = filename.substr(0, filename.size() - kSuffixLength);
        if (sensor.size() <= 4 || sensor.compare(0, 4, "temp") != 0) {
            continue;
        }
        bool sensor_is_numeric = true;
        for (std::size_t j = 4; j < sensor.size(); ++j) {
            if (std::isdigit(static_cast<unsigned char>(sensor[j])) == 0) {
                sensor_is_numeric = false;
                break;
            }
        }
        if (!sensor_is_numeric) {
            continue;
        }

        // Read the temperature in millidegrees Celsius; skip unreadable sensors.
        double millidegrees = 0.0;
        if (!read_number_file(input_path, millidegrees)) {
            continue;
        }
        const double value_c = millidegrees / kMilliDegreesPerDegree;

        // Label comes from the hwmon "name" file; fall back to the directory
        // name (for example "hwmon0") when the name file is unavailable.
        std::string label;
        if (!read_trimmed_file(directory + "/name", label) || label.empty()) {
            const std::size_t dir_slash = directory.rfind('/');
            label = dir_slash == std::string::npos ? directory : directory.substr(dir_slash + 1);
        }

        // Optional max threshold (also millidegrees). >= max means "hot".
        double max_millidegrees = 0.0;
        const bool has_max = read_number_file(directory + "/" + sensor + "_max", max_millidegrees);
        const bool at_or_above_max = has_max && value_c >= max_millidegrees / kMilliDegreesPerDegree;

        std::string status = "ok";
        if (value_c >= kHotTemperatureC || at_or_above_max) {
            status = "hot";
        } else if (value_c >= kWarmTemperatureC) {
            status = "warm";
        }

        Temperature reading;
        reading.label = label;
        reading.sensor = sensor;
        reading.value_c = value_c;
        reading.status = status;
        temperatures.push_back(std::move(reading));
    }

    ::globfree(&matches);

    // Deterministic order: label, then sensor number (temp2 before temp10).
    std::sort(temperatures.begin(), temperatures.end(),
        [](const Temperature& a, const Temperature& b) {
            if (a.label != b.label) {
                return a.label < b.label;
            }
            if (a.sensor.size() != b.sensor.size()) {
                return a.sensor.size() < b.sensor.size();
            }
            return a.sensor < b.sensor;
        });

    return temperatures;
}

// Collect disk usage with statvfs(3); unreadable or invalid mounts are omitted.
std::vector<DiskStats> read_disks(const std::vector<std::string>& mounts)
{
    std::vector<DiskStats> disks;
    disks.reserve(mounts.size());

    for (const std::string& mount : mounts) {
        struct statvfs info {};
        if (::statvfs(mount.c_str(), &info) != 0) {
            continue;
        }

        const unsigned long block_size = info.f_frsize != 0 ? info.f_frsize : info.f_bsize;
        if (block_size == 0) {
            continue;
        }

        const double total_bytes = static_cast<double>(info.f_blocks) * static_cast<double>(block_size);
        // f_bavail is the space available to unprivileged users, matching df.
        const double free_bytes = static_cast<double>(info.f_bavail) * static_cast<double>(block_size);
        const double used_bytes = total_bytes > free_bytes ? total_bytes - free_bytes : 0.0;
        const double usage_percent = total_bytes > 0.0
            ? clamp_percent(used_bytes / total_bytes * 100.0)
            : 0.0;

        DiskStats disk;
        disk.mount = mount;
        disk.total_gb = total_bytes / kBytesPerGiB;
        disk.free_gb = free_bytes / kBytesPerGiB;
        disk.usage_percent = usage_percent;
        disks.push_back(std::move(disk));
    }

    return disks;
}

}  // namespace

MetricsCollector::MetricsCollector(std::vector<std::string> disk_mounts)
    : disk_mounts_(std::move(disk_mounts))
{
}

bool MetricsCollector::seed_cpu()
{
    CpuTimes current;
    if (!read_cpu_times(current)) {
        return false;
    }
    previous_total_ = current.total;
    previous_idle_ = current.idle;
    has_previous_cpu_ = true;
    return true;
}

Snapshot MetricsCollector::collect_once()
{
    double usage_percent = 0.0;

    CpuTimes first;
    if (read_cpu_times(first)) {
        // Sample over ~100 ms so the one-shot output reflects recent activity.
        sleep_milliseconds(100);

        CpuTimes second;
        if (read_cpu_times(second)) {
            usage_percent = cpu_usage_between(first, second);
            previous_total_ = second.total;
            previous_idle_ = second.idle;
            has_previous_cpu_ = true;
        }
    }

    return collect_with_cpu(usage_percent);
}

Snapshot MetricsCollector::collect()
{
    double usage_percent = 0.0;

    CpuTimes current;
    if (read_cpu_times(current)) {
        if (has_previous_cpu_) {
            const CpuTimes previous {previous_total_, previous_idle_};
            usage_percent = cpu_usage_between(previous, current);
        }
        previous_total_ = current.total;
        previous_idle_ = current.idle;
        has_previous_cpu_ = true;
    }

    return collect_with_cpu(usage_percent);
}

Snapshot MetricsCollector::collect_with_cpu(double usage_percent) const
{
    Snapshot snapshot;
    snapshot.cpu.usage_percent = clamp_percent(usage_percent);

    // Load averages are optional; leave zeros if /proc/loadavg is unreadable.
    (void)read_load_averages(snapshot.cpu.load1, snapshot.cpu.load5, snapshot.cpu.load15);

    snapshot.memory = read_memory();
    snapshot.temperatures = read_temperatures();
    snapshot.disks = read_disks(disk_mounts_);
    snapshot.uptime_seconds = read_uptime_seconds();

    const auto now = std::chrono::system_clock::now();
    snapshot.timestamp = static_cast<std::int64_t>(
        std::chrono::duration_cast<std::chrono::seconds>(now.time_since_epoch()).count());

    return snapshot;
}

}  // namespace sysmon

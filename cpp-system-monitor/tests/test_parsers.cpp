#include "sysmon_parsers.hpp"
#include "system_monitor.hpp"

#include <cmath>
#include <iostream>
#include <string>

namespace {

int g_failures = 0;

void check(bool condition, const std::string& name) {
    if (!condition) {
        ++g_failures;
        std::cerr << "FAIL: " << name << "\n";
    }
}

bool approximately(double a, double b, double epsilon = 0.01) {
    return std::fabs(a - b) <= epsilon;
}

void testCpuParsing() {
    const std::string sample =
        "processor\t: 0\n"
        "model name\t: Test CPU 1234\n"
        "cpu MHz\t\t: 2400.500\n"
        "physical id\t: 0\n"
        "core id\t\t: 0\n"
        "cpu cores\t: 2\n"
        "\n"
        "processor\t: 1\n"
        "model name\t: Test CPU 1234\n"
        "cpu MHz\t\t: 2500.000\n"
        "physical id\t: 0\n"
        "core id\t\t: 0\n"
        "cpu cores\t: 2\n"
        "\n"
        "processor\t: 2\n"
        "physical id\t: 0\n"
        "core id\t\t: 1\n"
        "cpu cores\t: 2\n";

    const CpuInfo info = parseCpuInfo(sample);
    check(info.model_name == "Test CPU 1234", "cpu model parsed");
    check(info.frequency_mhz == 2400.5, "cpu frequency uses first logical cpu");
    check(info.threads == 3, "cpu logical thread count");
    check(info.cores == 2, "cpu unique physical core count");
}

void testCpuFallback() {
    const std::string sample =
        "processor\t: 0\n"
        "model name\t: ARM CPU\n"
        "processor\t: 1\n";

    const CpuInfo info = parseCpuInfo(sample);
    check(info.cores == 2, "cpu core fallback without physical ids");
    check(info.threads == 2, "cpu thread count without physical ids");
    check(info.frequency_mhz == 0.0, "cpu missing frequency stays zero");
}

void testMemoryParsing() {
    const std::string sample =
        "MemTotal:       16384000 kB\n"
        "MemFree:         1000000 kB\n"
        "MemAvailable:    8192000 kB\n";

    const MemInfo info = parseMemInfo(sample);
    check(info.total_gb == 15, "memory total in GiB");
    check(info.used_gb == 7, "memory used in GiB");
    check(approximately(info.usage_percent, 50.0), "memory usage percentage");
}

void testMemoryEmpty() {
    const MemInfo info = parseMemInfo("");
    check(info.total_gb == 0, "empty memory total is zero");
    check(info.used_gb == 0, "empty memory used is zero");
    check(approximately(info.usage_percent, 0.0), "empty memory percentage is zero");
}

void testDiskParsing() {
    struct statvfs stats {};
    stats.f_blocks = 1000000;
    stats.f_bfree = 200000;
    stats.f_bavail = 150000;
    stats.f_frsize = 4096;
    stats.f_bsize = 4096;

    const DiskInfo info = diskInfoFromStatvfs("/", stats);
    check(info.mount_point == "/", "disk mount point");
    check(info.total_gb == 3, "disk total in GiB");
    check(info.free_gb == 0, "disk available in GiB");
    check(approximately(info.usage_percent, 80.0), "disk usage percentage");
}

void testJsonEscape() {
    check(jsonEscape("a\"b\\c") == "a\\\"b\\\\c", "json escapes quote and backslash");
    check(jsonEscape("line\nbreak") == "line\\nbreak", "json escapes newline");
    check(jsonEscape(std::string(1, '\x01')) == "\\u0001", "json escapes control char");
}

void testFormatJson() {
    CpuInfo cpu{"Test CPU", 6, 12, 3200.0};
    MemInfo mem{16, 8, 50.0};
    std::vector<DiskInfo> disks{{"/", 100, 40, 60.0}};
    std::vector<GpuTemp> gpus{{"amdgpu", "temp1", 45.5, "ok"}};

    const std::string json = formatJson(cpu, mem, disks, gpus);
    check(json.find("\"model\":\"Test CPU\"") != std::string::npos, "json cpu model");
    check(json.find("\"cores\":6") != std::string::npos, "json cpu cores");
    check(json.find("\"usage_percent\":50.0") != std::string::npos, "json memory percent");
    check(json.find("\"mount\":\"/\"") != std::string::npos, "json disk mount");
    check(json.find("\"sensor\":\"temp1\"") != std::string::npos, "json gpu sensor");
    check(json.front() == '{' && json.back() == '}', "json object boundaries");
}

void testFormatSummary() {
    CpuInfo cpu{"Test CPU", 6, 12, 3200.0};
    MemInfo mem{16, 8, 50.0};
    std::vector<DiskInfo> disks{{"/", 100, 40, 60.0}};
    std::vector<GpuTemp> gpus;

    const std::string summary = formatSummary(cpu, mem, disks, gpus);
    check(summary.find("CPU: Test CPU") != std::string::npos, "summary cpu model");
    check(summary.find("3200.0 MHz") != std::string::npos, "summary cpu frequency");
    check(summary.find("6 physical, 12 logical") != std::string::npos, "summary core counts");
    check(summary.find("Disk /: 100G total, 40G free (60.0%)") != std::string::npos,
          "summary disk line");
    check(summary.find("Temp ") == std::string::npos, "summary omits temperatures when empty");
}

}  // namespace

int main() {
    testCpuParsing();
    testCpuFallback();
    testMemoryParsing();
    testMemoryEmpty();
    testDiskParsing();
    testJsonEscape();
    testFormatJson();
    testFormatSummary();

    if (g_failures > 0) {
        std::cerr << g_failures << " test(s) failed\n";
        return 1;
    }
    std::cout << "All tests passed\n";
    return 0;
}

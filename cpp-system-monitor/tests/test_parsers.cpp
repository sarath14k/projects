#include "sysmon_parsers.hpp"
#include "system_monitor.hpp"

#include <gtest/gtest.h>
#include <string>

TEST(CpuParsing, ReadsModelFrequencyThreadsAndUniqueCores) {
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
    EXPECT_EQ(info.model_name, "Test CPU 1234");
    EXPECT_DOUBLE_EQ(info.frequency_mhz, 2400.5);
    EXPECT_EQ(info.threads, 3);
    EXPECT_EQ(info.cores, 2);
}

TEST(CpuParsing, FallsBackToProcessorCountWhenCoreIdsAreMissing) {
    const std::string sample =
        "processor\t: 0\n"
        "model name\t: ARM CPU\n"
        "processor\t: 1\n";

    const CpuInfo info = parseCpuInfo(sample);
    EXPECT_EQ(info.cores, 2);
    EXPECT_EQ(info.threads, 2);
    EXPECT_DOUBLE_EQ(info.frequency_mhz, 0.0);
}

TEST(CpuParsing, FallsBackToCpuCoresFieldWhenCoreIdsAreMissing) {
    const std::string sample =
        "processor\t: 0\n"
        "model name\t: Test CPU\n"
        "cpu cores\t: 4\n"
        "processor\t: 1\n"
        "model name\t: Test CPU\n"
        "cpu cores\t: 4\n";

    const CpuInfo info = parseCpuInfo(sample);
    EXPECT_EQ(info.cores, 4);
    EXPECT_EQ(info.threads, 2);
}

TEST(CpuParsing, MalformedNumbersAreIgnored) {
    const std::string sample =
        "processor\t: 0\n"
        "model name\t: Bad Values CPU\n"
        "cpu MHz\t\t: not-a-number\n"
        "cpu cores\t: nope\n";

    const CpuInfo info = parseCpuInfo(sample);
    EXPECT_EQ(info.model_name, "Bad Values CPU");
    EXPECT_DOUBLE_EQ(info.frequency_mhz, 0.0);
    EXPECT_EQ(info.cores, 1);
    EXPECT_EQ(info.threads, 1);
}

TEST(MemoryParsing, ReadsTotalsAndCalculatesUsage) {
    const std::string sample =
        "MemTotal:       16384000 kB\n"
        "MemFree:         1000000 kB\n"
        "MemAvailable:    8192000 kB\n";

    const MemInfo info = parseMemInfo(sample);
    EXPECT_EQ(info.total_gb, 15);
    EXPECT_EQ(info.used_gb, 7);
    EXPECT_NEAR(info.usage_percent, 50.0, 0.01);
}

TEST(MemoryParsing, EmptyInputProducesZeroValues) {
    const MemInfo info = parseMemInfo("");
    EXPECT_EQ(info.total_gb, 0);
    EXPECT_EQ(info.used_gb, 0);
    EXPECT_NEAR(info.usage_percent, 0.0, 0.01);
}

TEST(MemoryParsing, MalformedValuesAreIgnored) {
    const MemInfo missing_unit = parseMemInfo("MemTotal: 1048576\n");
    EXPECT_EQ(missing_unit.total_gb, 0);
    EXPECT_EQ(missing_unit.used_gb, 0);
    EXPECT_NEAR(missing_unit.usage_percent, 0.0, 0.01);

    const MemInfo malformed_available =
        parseMemInfo("MemTotal: 1048576 kB\nMemAvailable: bogus kB\n");
    EXPECT_EQ(malformed_available.total_gb, 1);
    EXPECT_EQ(malformed_available.used_gb, 1);
    EXPECT_NEAR(malformed_available.usage_percent, 100.0, 0.01);
}

TEST(DiskParsing, ConvertsStatvfsValuesToDiskInfo) {
    struct statvfs stats {};
    stats.f_blocks = 1000000;
    stats.f_bfree = 200000;
    stats.f_bavail = 150000;
    stats.f_frsize = 4096;
    stats.f_bsize = 4096;

    const DiskInfo info = diskInfoFromStatvfs("/", stats);
    EXPECT_EQ(info.mount_point, "/");
    EXPECT_EQ(info.total_gb, 3);
    EXPECT_EQ(info.free_gb, 0);
    EXPECT_NEAR(info.usage_percent, 80.0, 0.01);
}

TEST(DiskParsing, ZeroTotalDoesNotDivideByZero) {
    struct statvfs stats {};
    const DiskInfo info = diskInfoFromStatvfs("/empty", stats);
    EXPECT_EQ(info.mount_point, "/empty");
    EXPECT_EQ(info.total_gb, 0);
    EXPECT_EQ(info.free_gb, 0);
    EXPECT_NEAR(info.usage_percent, 0.0, 0.01);
}

TEST(DiskParsing, UsesBlockSizeWhenFragmentSizeIsZero) {
    struct statvfs stats {};
    stats.f_blocks = 262144;
    stats.f_bfree = 131072;
    stats.f_bavail = 65536;
    stats.f_frsize = 0;
    stats.f_bsize = 4096;

    const DiskInfo info = diskInfoFromStatvfs("/bsize", stats);
    EXPECT_EQ(info.mount_point, "/bsize");
    EXPECT_EQ(info.total_gb, 1);
    EXPECT_EQ(info.free_gb, 0);
    EXPECT_NEAR(info.usage_percent, 50.0, 0.01);
}

TEST(JsonEscape, EscapesQuotesBackslashesNewlinesAndControlCharacters) {
    EXPECT_EQ(jsonEscape("a\"b\\c"), "a\\\"b\\\\c");
    EXPECT_EQ(jsonEscape("line\nbreak"), "line\\nbreak");
    EXPECT_EQ(jsonEscape(std::string(1, '\x01')), "\\u0001");
}

TEST(FormatJson, IncludesCpuMemoryDiskAndGpuFields) {
    CpuInfo cpu{"Test CPU", 6, 12, 3200.0};
    MemInfo mem{16, 8, 50.0};
    std::vector<DiskInfo> disks{{"/", 100, 40, 60.0}};
    std::vector<GpuTemp> gpus{{"amdgpu", "temp1", 45.5, "ok"}};

    const std::string json = formatJson(cpu, mem, disks, gpus);
    EXPECT_NE(json.find("\"model\":\"Test CPU\""), std::string::npos);
    EXPECT_NE(json.find("\"cores\":6"), std::string::npos);
    EXPECT_NE(json.find("\"usage_percent\":50.0"), std::string::npos);
    EXPECT_NE(json.find("\"mount\":\"/\""), std::string::npos);
    EXPECT_NE(json.find("\"sensor\":\"temp1\""), std::string::npos);
    ASSERT_FALSE(json.empty());
    EXPECT_EQ(json.front(), '{');
    EXPECT_EQ(json.back(), '}');
}

TEST(FormatSummary, FormatsCpuAndDiskAndOmitsEmptyTemperatures) {
    CpuInfo cpu{"Test CPU", 6, 12, 3200.0};
    MemInfo mem{16, 8, 50.0};
    std::vector<DiskInfo> disks{{"/", 100, 40, 60.0}};
    std::vector<GpuTemp> gpus;

    const std::string summary = formatSummary(cpu, mem, disks, gpus);
    EXPECT_NE(summary.find("CPU: Test CPU"), std::string::npos);
    EXPECT_NE(summary.find("3200.0 MHz"), std::string::npos);
    EXPECT_NE(summary.find("6 physical, 12 logical"), std::string::npos);
    EXPECT_NE(summary.find("Disk /: 100G total, 40G free (60.0%)"), std::string::npos);
    EXPECT_EQ(summary.find("Temp "), std::string::npos);
}

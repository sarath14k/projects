#include "sysmon_parsers.hpp"
#include "system_monitor.hpp"

#include <gtest/gtest.h>
#include <string>
#include <vector>

// JSON string escaping handles special and control characters.
TEST(JsonEscape, EscapesQuotesBackslashesNewlinesAndControlCharacters) {
    EXPECT_EQ(jsonEscape("a\"b\\c"), "a\\\"b\\\\c");
    EXPECT_EQ(jsonEscape("line\nbreak"), "line\\nbreak");
    EXPECT_EQ(jsonEscape(std::string(1, '\x01')), "\\u0001");
}

// JSON output includes all sections and valid object boundaries.
TEST(FormatJson, IncludesCpuMemoryDiskAndTemperatureFields) {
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

// Text output renders CPU/disk lines and skips empty temperature lists.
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

#include "sysmon_parsers.hpp"

#include <gtest/gtest.h>
#include <string>

// Verify kB to GiB conversion and percentage from MemTotal/MemAvailable.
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

// Empty meminfo input yields an all-zero snapshot.
TEST(MemoryParsing, EmptyInputProducesZeroValues) {
    const MemInfo info = parseMemInfo("");
    EXPECT_EQ(info.total_gb, 0);
    EXPECT_EQ(info.used_gb, 0);
    EXPECT_NEAR(info.usage_percent, 0.0, 0.01);
}

// Missing units and non-numeric fields are treated as unavailable.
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

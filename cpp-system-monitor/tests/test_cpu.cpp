#include "sysmon_parsers.hpp"

#include <gtest/gtest.h>
#include <string>

// Verify model, first-CPU frequency, logical count, and unique core pairs.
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

// Without physical/core ids, logical processor count is used as core count.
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

// The cpu cores field is the fallback when core ids are absent.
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

// Invalid numeric fields must not throw or corrupt other parsed values.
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

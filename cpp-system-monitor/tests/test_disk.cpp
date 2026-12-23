#include "sysmon_parsers.hpp"

#include <gtest/gtest.h>

// Verify GiB totals, available space, and usage percentage.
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

// A zero-sized filesystem must report 0% without NaN.
TEST(DiskParsing, ZeroTotalDoesNotDivideByZero) {
    struct statvfs stats {};
    const DiskInfo info = diskInfoFromStatvfs("/empty", stats);
    EXPECT_EQ(info.mount_point, "/empty");
    EXPECT_EQ(info.total_gb, 0);
    EXPECT_EQ(info.free_gb, 0);
    EXPECT_NEAR(info.usage_percent, 0.0, 0.01);
}

// f_bsize is used if f_frsize is zero.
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

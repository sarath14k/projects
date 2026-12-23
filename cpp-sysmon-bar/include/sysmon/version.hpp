#pragma once

// CMake defines SYSMON_BAR_VERSION from the project version; the fallback keeps
// the headers usable when compiled outside CMake.
#ifndef SYSMON_BAR_VERSION
#define SYSMON_BAR_VERSION "1.0.0"
#endif

namespace sysmon {
inline constexpr const char* kVersion = SYSMON_BAR_VERSION;
}  // namespace sysmon

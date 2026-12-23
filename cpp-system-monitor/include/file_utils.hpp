#pragma once

#include <optional>
#include <string>

namespace sysmon {

// Read a complete file, or return an empty string if it cannot be opened.
std::string readFile(const std::string& path);

// Read a single numeric value from a file, or std::nullopt on failure.
std::optional<double> readNumberFile(const std::string& path);

}  // namespace sysmon

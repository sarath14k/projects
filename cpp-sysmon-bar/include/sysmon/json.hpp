#pragma once

#include <string>
#include <string_view>

#include "sysmon/types.hpp"

namespace sysmon {

// Escape a string for embedding inside JSON double quotes. Handles quotes,
// backslashes and all control characters (U+0000..U+001F).
std::string json_escape(std::string_view input);

// Serialize a snapshot as one compact JSON object (no trailing newline).
// Non-finite numeric values are written as 0 so the output is always valid JSON.
std::string serialize_snapshot(const Snapshot& snapshot);

}  // namespace sysmon

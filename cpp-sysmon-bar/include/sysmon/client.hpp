#pragma once

#include <string>

namespace sysmon {

// Connect to the daemon socket, print the received JSON line to stdout and
// return 0. On failure prints a clear error to stderr and returns non-zero.
int fetch_snapshot(const std::string& socket_path);

}  // namespace sysmon

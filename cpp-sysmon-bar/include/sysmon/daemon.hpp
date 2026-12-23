#pragma once

#include <string>
#include <vector>

namespace sysmon {

// Run the Unix-domain socket daemon. Listens on socket_path, writes one JSON
// line per connection and refreshes metrics about once per second. Handles
// SIGINT/SIGTERM by cleaning up the socket and returning 0. Returns non-zero
// after printing a diagnostic to stderr on setup/runtime failure.
int serve_daemon(const std::string& socket_path, const std::vector<std::string>& disk_mounts);

}  // namespace sysmon

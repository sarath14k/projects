#pragma once

#include <sys/socket.h>
#include <sys/un.h>

#include <string>

namespace sysmon {

// Return the explicitly requested path, or:
//   $XDG_RUNTIME_DIR/sysmon-bar.sock  (when XDG_RUNTIME_DIR is set and non-empty)
//   /tmp/sysmon-bar-<uid>.sock        (otherwise)
std::string resolve_socket_path(const std::string& requested);

// Fill a sockaddr_un for a filesystem Unix socket path. Fails with a readable
// error if the path is empty or does not fit in sun_path.
bool make_unix_address(const std::string& path, sockaddr_un& address, std::string& error);

}  // namespace sysmon

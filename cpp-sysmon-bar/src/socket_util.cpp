#include "sysmon/socket_util.hpp"

#include <sys/socket.h>
#include <sys/types.h>
#include <unistd.h>

#include <cstdlib>
#include <cstring>
#include <string>

namespace sysmon {

std::string resolve_socket_path(const std::string& requested)
{
    if (!requested.empty()) {
        return requested;
    }

    // Prefer the per-user runtime directory when the session provides one.
    const char* runtime_dir = std::getenv("XDG_RUNTIME_DIR");
    if (runtime_dir != nullptr && runtime_dir[0] != '\0') {
        std::string path(runtime_dir);
        if (path.back() != '/') {
            path.push_back('/');
        }
        path += "sysmon-bar.sock";
        return path;
    }

    // Fallback outside a logged-in session: /tmp/sysmon-bar-<uid>.sock.
    return "/tmp/sysmon-bar-" + std::to_string(static_cast<unsigned long long>(::getuid())) + ".sock";
}

bool make_unix_address(const std::string& path, sockaddr_un& address, std::string& error)
{
    if (path.empty()) {
        error = "socket path is empty";
        return false;
    }
    if (path.size() >= sizeof(address.sun_path)) {
        error = "socket path is too long (" + std::to_string(path.size())
            + " bytes; maximum is " + std::to_string(sizeof(address.sun_path) - 1) + "): " + path;
        return false;
    }

    std::memset(&address, 0, sizeof(address));
    address.sun_family = AF_UNIX;
    // The address was zeroed, so sun_path is NUL-terminated after the copy.
    std::memcpy(address.sun_path, path.c_str(), path.size());
    return true;
}

}  // namespace sysmon

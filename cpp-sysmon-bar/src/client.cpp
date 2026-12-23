#include "sysmon/client.hpp"

#include "sysmon/socket_util.hpp"

#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>

#include <cerrno>
#include <cstddef>
#include <cstring>
#include <iostream>
#include <string>

namespace sysmon {
namespace {

// Responses are tiny JSON lines; refuse absurdly large streams from a bad peer.
constexpr std::size_t kMaxResponseBytes = 1024 * 1024;
constexpr int kReceiveTimeoutSeconds = 10;

}  // namespace

int fetch_snapshot(const std::string& socket_path)
{
    sockaddr_un address {};
    std::string error;
    if (!make_unix_address(socket_path, address, error)) {
        std::cerr << "sysmon-bar: " << error << '\n';
        return 1;
    }

    const int fd = ::socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) {
        std::cerr << "sysmon-bar: cannot create socket: " << std::strerror(errno) << '\n';
        return 1;
    }

    // Close the descriptor on every error path after this point.
    auto fail = [fd](const std::string& message) {
        ::close(fd);
        std::cerr << "sysmon-bar: " << message << '\n';
        return 1;
    };

    // Bound how long a wedged daemon can keep the client waiting.
    struct timeval timeout {};
    timeout.tv_sec = kReceiveTimeoutSeconds;
    timeout.tv_usec = 0;
    if (::setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) != 0) {
        return fail(std::string("cannot set receive timeout: ") + std::strerror(errno));
    }

    const socklen_t address_length = static_cast<socklen_t>(
        offsetof(sockaddr_un, sun_path) + socket_path.size() + 1);
    if (::connect(fd, reinterpret_cast<const sockaddr*>(&address), address_length) != 0) {
        return fail("cannot connect to " + socket_path + ": " + std::strerror(errno)
            + " (is 'sysmon-bar --serve' running?)");
    }

    // Read until the daemon closes the connection after its single JSON line.
    std::string response;
    char buffer[4096];
    for (;;) {
        const ssize_t count = ::recv(fd, buffer, sizeof(buffer), 0);
        if (count > 0) {
            response.append(buffer, static_cast<std::size_t>(count));
            if (response.size() > kMaxResponseBytes) {
                return fail("response from daemon at " + socket_path + " is too large");
            }
            continue;
        }
        if (count == 0) {
            break;
        }
        if (errno == EINTR) {
            continue;
        }
        const int receive_errno = errno;
        if (receive_errno == EAGAIN || receive_errno == EWOULDBLOCK) {
            return fail("timed out waiting for a response from " + socket_path);
        }
        return fail("error reading from " + socket_path + ": " + std::strerror(receive_errno));
    }
    ::close(fd);

    if (response.empty()) {
        std::cerr << "sysmon-bar: daemon at " << socket_path << " returned an empty response\n";
        return 1;
    }

    // Pass the line through unchanged, adding only a final newline if missing.
    std::cout.write(response.data(), static_cast<std::streamsize>(response.size()));
    if (response.back() != '\n') {
        std::cout.put('\n');
    }
    std::cout.flush();
    if (!std::cout) {
        std::cerr << "sysmon-bar: failed to write snapshot to stdout\n";
        return 1;
    }
    return 0;
}

}  // namespace sysmon

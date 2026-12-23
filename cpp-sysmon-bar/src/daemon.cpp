#include "sysmon/daemon.hpp"

#include "sysmon/json.hpp"
#include "sysmon/metrics.hpp"
#include "sysmon/socket_util.hpp"

#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/un.h>
#include <unistd.h>

#include <array>
#include <cerrno>
#include <chrono>
#include <cstddef>
#include <cstring>
#include <iostream>
#include <limits>
#include <string>
#include <utility>
#include <vector>

#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif

namespace sysmon {
namespace {

// Self-pipe wakeup state shared with the async-signal-safe handler.
volatile sig_atomic_t g_stop_requested = 0;
int g_signal_write_fd = -1;

// SIGINT/SIGTERM handler: record the request and wake poll() via the self-pipe.
extern "C" void handle_stop_signal(int)
{
    const int saved_errno = errno;
    g_stop_requested = 1;
    if (g_signal_write_fd >= 0) {
        const char byte = 1;
        const ssize_t ignored = ::write(g_signal_write_fd, &byte, 1);
        (void)ignored;  // A full pipe already guarantees a wakeup is pending.
    }
    errno = saved_errno;
}

// Minimal RAII wrapper around a file descriptor.
class ScopedFd {
public:
    ScopedFd() = default;
    explicit ScopedFd(int fd) : fd_(fd) {}
    ~ScopedFd() { reset(); }

    ScopedFd(const ScopedFd&) = delete;
    ScopedFd& operator=(const ScopedFd&) = delete;

    int get() const { return fd_; }

    void reset(int fd = -1)
    {
        if (fd_ >= 0) {
            ::close(fd_);
        }
        fd_ = fd;
    }

private:
    int fd_ = -1;
};

bool set_cloexec(int fd)
{
    const int flags = ::fcntl(fd, F_GETFD);
    if (flags < 0) {
        return false;
    }
    return ::fcntl(fd, F_SETFD, flags | FD_CLOEXEC) == 0;
}

bool set_nonblocking(int fd)
{
    const int flags = ::fcntl(fd, F_GETFL);
    if (flags < 0) {
        return false;
    }
    return ::fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0;
}

socklen_t unix_address_length(const std::string& path)
{
    return static_cast<socklen_t>(offsetof(sockaddr_un, sun_path) + path.size() + 1);
}

int report_error(const std::string& message)
{
    std::cerr << "sysmon-bar: " << message << '\n';
    return 1;
}

// Installs SIGINT/SIGTERM handlers and owns the non-blocking self-pipe.
// The destructor restores the previous handlers and closes the pipe.
class SignalGuard {
public:
    SignalGuard() = default;
    ~SignalGuard() { restore(); }

    SignalGuard(const SignalGuard&) = delete;
    SignalGuard& operator=(const SignalGuard&) = delete;

    bool install(std::string& error)
    {
        g_stop_requested = 0;

        if (::pipe(pipe_fds_.data()) != 0) {
            pipe_fds_ = {-1, -1};
            error = std::string("cannot create signal pipe: ") + std::strerror(errno);
            return false;
        }

        // The read end feeds poll(); the write end is used by the handler.
        for (const int fd : pipe_fds_) {
            if (!set_nonblocking(fd) || !set_cloexec(fd)) {
                error = std::string("cannot configure signal pipe: ") + std::strerror(errno);
                close_pipe();
                return false;
            }
        }
        g_signal_write_fd = pipe_fds_[1];

        struct sigaction action {};
        action.sa_handler = handle_stop_signal;
        sigemptyset(&action.sa_mask);
        action.sa_flags = 0;  // no SA_RESTART: let blocking calls wake up

        if (::sigaction(SIGINT, &action, &old_int_) != 0) {
            error = std::string("cannot install SIGINT handler: ") + std::strerror(errno);
            restore();
            return false;
        }
        int_installed_ = true;

        if (::sigaction(SIGTERM, &action, &old_term_) != 0) {
            error = std::string("cannot install SIGTERM handler: ") + std::strerror(errno);
            restore();
            return false;
        }
        term_installed_ = true;
        return true;
    }

    int read_fd() const { return pipe_fds_[0]; }

    void restore()
    {
        if (term_installed_) {
            (void)::sigaction(SIGTERM, &old_term_, nullptr);
            term_installed_ = false;
        }
        if (int_installed_) {
            (void)::sigaction(SIGINT, &old_int_, nullptr);
            int_installed_ = false;
        }
        g_stop_requested = 0;
        g_signal_write_fd = -1;
        close_pipe();
    }

private:
    void close_pipe()
    {
        for (int& fd : pipe_fds_) {
            if (fd >= 0) {
                ::close(fd);
                fd = -1;
            }
        }
    }

    std::array<int, 2> pipe_fds_ = {-1, -1};
    struct sigaction old_int_ {};
    struct sigaction old_term_ {};
    bool int_installed_ = false;
    bool term_installed_ = false;
};

// Removes the socket file when the daemon leaves scope, but only after bind()
// succeeded (so a pre-existing path is never touched if startup fails).
class SocketPathGuard {
public:
    explicit SocketPathGuard(std::string path) : path_(std::move(path)) {}
    ~SocketPathGuard()
    {
        if (active_) {
            (void)::unlink(path_.c_str());
        }
    }

    SocketPathGuard(const SocketPathGuard&) = delete;
    SocketPathGuard& operator=(const SocketPathGuard&) = delete;

    void activate() { active_ = true; }

private:
    std::string path_;
    bool active_ = false;
};

// Check an existing path before binding. A live daemon is an error; a stale
// socket (connect returns ECONNREFUSED) is unlinked; other file types are
// left alone so a mistyped --socket path cannot delete user data.
int prepare_socket_path(const std::string& path, const sockaddr_un& address, std::string& error)
{
    struct stat info {};
    if (::lstat(path.c_str(), &info) != 0) {
        if (errno == ENOENT) {
            return 0;
        }
        error = "cannot inspect socket path '" + path + "': " + std::strerror(errno);
        return -1;
    }

    if (!S_ISSOCK(info.st_mode)) {
        error = "refusing to overwrite non-socket path '" + path + "'";
        return -1;
    }

    ScopedFd probe(::socket(AF_UNIX, SOCK_STREAM, 0));
    if (probe.get() < 0) {
        error = std::string("cannot create probe socket: ") + std::strerror(errno);
        return -1;
    }
    if (!set_cloexec(probe.get())) {
        error = std::string("cannot configure probe socket: ") + std::strerror(errno);
        return -1;
    }

    if (::connect(probe.get(), reinterpret_cast<const sockaddr*>(&address),
            unix_address_length(path)) == 0) {
        error = "another daemon is already listening on '" + path + "'";
        return -1;
    }

    const int connect_errno = errno;
    if (connect_errno != ECONNREFUSED && connect_errno != ENOENT) {
        error = "cannot check existing socket '" + path + "': " + std::strerror(connect_errno);
        return -1;
    }

    // Stale socket: remove it so bind() can create a fresh one.
    if (::unlink(path.c_str()) != 0 && errno != ENOENT) {
        error = "cannot remove stale socket '" + path + "': " + std::strerror(errno);
        return -1;
    }
    return 0;
}

// Write the complete payload, retrying on EINTR and partial writes.
bool send_all(int fd, const std::string& payload)
{
    const char* data = payload.data();
    std::size_t remaining = payload.size();
    while (remaining > 0) {
        const ssize_t written = ::send(fd, data, remaining, MSG_NOSIGNAL);
        if (written < 0) {
            if (errno == EINTR) {
                continue;
            }
            return false;
        }
        if (written == 0) {
            return false;
        }
        data += written;
        remaining -= static_cast<std::size_t>(written);
    }
    return true;
}

// Accept every pending client, send it the latest snapshot line and close it.
void accept_and_reply(int listen_fd, const std::string& payload)
{
    for (;;) {
        const int client_fd = ::accept(listen_fd, nullptr, nullptr);
        if (client_fd < 0) {
            if (errno == EINTR) {
                continue;
            }
            if (errno == EAGAIN || errno == EWOULDBLOCK) {
                break;  // all queued connections handled
            }
            std::cerr << "sysmon-bar: accept failed: " << std::strerror(errno) << '\n';
            break;
        }

        ScopedFd client(client_fd);
        // A client closing early is normal; it just makes send_all() fail.
        (void)send_all(client.get(), payload);
    }
}

}  // namespace

int serve_daemon(const std::string& socket_path, const std::vector<std::string>& disk_mounts)
{
    sockaddr_un address {};
    std::string error;
    if (!make_unix_address(socket_path, address, error)) {
        return report_error(error);
    }
    const socklen_t address_length = unix_address_length(socket_path);

    // Install signal handling first so every later exit path removes the socket.
    SignalGuard signals;
    if (!signals.install(error)) {
        return report_error(error);
    }

    if (prepare_socket_path(socket_path, address, error) != 0) {
        return report_error(error);
    }

    ScopedFd listen_fd(::socket(AF_UNIX, SOCK_STREAM, 0));
    if (listen_fd.get() < 0) {
        return report_error(std::string("cannot create listening socket: ") + std::strerror(errno));
    }
    if (!set_cloexec(listen_fd.get())) {
        return report_error(std::string("cannot configure listening socket: ") + std::strerror(errno));
    }

    // From successful bind() onward, always unlink the socket path on exit.
    SocketPathGuard socket_cleanup(socket_path);
    {
        // Restrict permissions from the moment the socket inode is created,
        // eliminating the brief window before chmod() below.
        const mode_t previous_umask = ::umask(0077);
        const int bind_result = ::bind(listen_fd.get(),
            reinterpret_cast<const sockaddr*>(&address), address_length);
        const int bind_errno = errno;
        ::umask(previous_umask);
        if (bind_result != 0) {
            return report_error("cannot bind '" + socket_path + "': " + std::strerror(bind_errno));
        }
    }
    socket_cleanup.activate();

    // Owner read/write only, regardless of the caller's umask.
    if (::chmod(socket_path.c_str(), S_IRUSR | S_IWUSR) != 0) {
        return report_error("cannot chmod '" + socket_path + "': " + std::strerror(errno));
    }
    if (::listen(listen_fd.get(), 16) != 0) {
        return report_error("cannot listen on '" + socket_path + "': " + std::strerror(errno));
    }
    if (!set_nonblocking(listen_fd.get())) {
        return report_error(std::string("cannot make listening socket non-blocking: ")
            + std::strerror(errno));
    }

    // A signal may have arrived during setup; leave cleanly via the guard.
    if (g_stop_requested != 0) {
        return 0;
    }

    // Build the initial snapshot (~100 ms CPU sample). This also stores the
    // CPU baseline used by every periodic collect() call below.
    MetricsCollector collector(disk_mounts);
    Snapshot snapshot = collector.collect_once();
    std::string payload = serialize_snapshot(snapshot);
    payload.push_back('\n');

    using Clock = std::chrono::steady_clock;
    constexpr auto kRefreshInterval = std::chrono::seconds(1);
    Clock::time_point next_refresh = Clock::now() + kRefreshInterval;

    // Main event loop: poll for signals, client connections and refresh timers.
    while (g_stop_requested == 0) {
        const Clock::time_point now = Clock::now();
        int timeout_ms = 0;
        if (now < next_refresh) {
            const auto remaining = std::chrono::duration_cast<std::chrono::milliseconds>(
                next_refresh - now).count();
            if (remaining < 1) {
                timeout_ms = 1;
            } else if (remaining > std::numeric_limits<int>::max()) {
                timeout_ms = std::numeric_limits<int>::max();
            } else {
                timeout_ms = static_cast<int>(remaining);
            }
        }

        struct pollfd fds[2];
        fds[0].fd = signals.read_fd();
        fds[0].events = POLLIN;
        fds[0].revents = 0;
        fds[1].fd = listen_fd.get();
        fds[1].events = POLLIN;
        fds[1].revents = 0;

        const int poll_result = ::poll(fds, 2, timeout_ms);
        if (poll_result < 0) {
            if (errno == EINTR) {
                continue;  // signal handler sets g_stop_requested
            }
            return report_error(std::string("poll failed: ") + std::strerror(errno));
        }

        if (g_stop_requested != 0) {
            break;
        }

        // Drain the self-pipe so it does not stay readable.
        if ((fds[0].revents & POLLIN) != 0) {
            char drain[32];
            for (;;) {
                const ssize_t got = ::read(fds[0].fd, drain, sizeof(drain));
                if (got > 0) {
                    continue;
                }
                if (got < 0 && errno == EINTR) {
                    continue;
                }
                break;
            }
        }

        if ((fds[1].revents & (POLLERR | POLLHUP | POLLNVAL)) != 0) {
            return report_error("listening socket failed while polling");
        }

        // Refresh before answering if the timer is due, so clients never get a
        // snapshot that was about to be replaced.
        const Clock::time_point after_poll = Clock::now();
        if (after_poll >= next_refresh) {
            snapshot = collector.collect();
            payload = serialize_snapshot(snapshot);
            payload.push_back('\n');
            next_refresh = after_poll + kRefreshInterval;
        }

        if ((fds[1].revents & POLLIN) != 0) {
            accept_and_reply(listen_fd.get(), payload);
        }
    }

    // SocketPathGuard unlinks the socket and SignalGuard restores handlers.
    return 0;
}

}  // namespace sysmon

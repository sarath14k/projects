#include "system_monitor.hpp"

#include <chrono>
#include <csignal>
#include <cstdlib>
#include <iostream>
#include <string>
#include <thread>
#include <vector>
#include <unistd.h>

namespace {

constexpr const char* kVersion = "1.1.0";

// Set by the signal handler to request a clean exit from --watch.
volatile std::sig_atomic_t g_stop = 0;

void handleSignal(int /*signal*/) {
    g_stop = 1;
}

// Parsed command-line options for one run.
struct Options {
    bool json{false};               // --json
    bool watch{false};              // --watch
    double interval{2.0};           // seconds between watch refreshes
    std::vector<std::string> mounts; // --disk entries (default: "/")
    bool include_temps{true};       // --no-temps disables sensor scan
};

void printUsage(std::ostream& out) {
    out << "Usage: cpp-system-monitor [OPTIONS]\n"
        << "\n"
        << "Show CPU, memory, disk, and GPU temperature information.\n"
        << "\n"
        << "Options:\n"
        << "  --json            Print a single-line JSON snapshot\n"
        << "  --watch [SEC]     Refresh continuously (default interval: 2 seconds)\n"
        << "  --disk MOUNT      Report disk usage for MOUNT (repeatable, default: /)\n"
        << "  --no-temps        Skip temperature sensor scanning\n"
        << "  -h, --help        Show this help message\n"
        << "  --version         Show version information\n";
}

bool startsWith(const std::string& value, const std::string& prefix) {
    // Check whether value begins with the given prefix.
    return value.rfind(prefix, 0) == 0;
}

bool parsePositiveDouble(const std::string& text, double& result) {
    // Parse a full string as a double and require it to be strictly positive.
    try {
        size_t consumed = 0;
        const double value = std::stod(text, &consumed);
        if (consumed != text.size() || value <= 0.0) {
            return false;
        }
        result = value;
        return true;
    } catch (...) {
        return false;
    }
}

std::string collectOutput(const SystemMonitor& monitor, const Options& options) {
    // Read CPU and memory once per snapshot.
    const CpuInfo cpu = monitor.readCpuInfo();
    const MemInfo mem = monitor.readMemInfo();

    // Collect disk stats for every requested mount; warn once when not watching.
    std::vector<DiskInfo> disks;
    for (const auto& mount : options.mounts) {
        if (auto disk = monitor.readDiskInfo(mount)) {
            disks.push_back(*disk);
        } else if (!options.watch) {
            std::cerr << "warning: unable to read disk statistics for " << mount << "\n";
        }
    }

    // Temperature sensors are optional and may be disabled with --no-temps.
    std::vector<GpuTemp> gpus;
    if (options.include_temps) {
        gpus = monitor.readGpuTemps();
    }

    // Render either compact JSON or the human-readable tree.
    if (options.json) {
        return formatJson(cpu, mem, disks, gpus);
    }
    return formatSummary(cpu, mem, disks, gpus);
}

}  // namespace

int main(int argc, char** argv) {
    Options options;

    // Parse arguments left to right; errors exit with status 2.
    for (int i = 1; i < argc; ++i) {
        const std::string arg = argv[i];
        if (arg == "-h" || arg == "--help") {
            printUsage(std::cout);
            return 0;
        }
        if (arg == "--version") {
            std::cout << "cpp-system-monitor " << kVersion << "\n";
            return 0;
        }
        if (arg == "--json") {
            options.json = true;
        } else if (arg == "--no-temps") {
            options.include_temps = false;
        } else if (arg == "--watch" || startsWith(arg, "--watch=")) {
            options.watch = true;
            // Accept both "--watch 1.5" and "--watch=1.5"; bare --watch keeps 2s.
            std::string value;
            if (startsWith(arg, "--watch=")) {
                value = arg.substr(8);
            } else if (i + 1 < argc && argv[i + 1][0] != '-') {
                value = argv[++i];
            }
            if (!value.empty() &&
                !parsePositiveDouble(value, options.interval)) {
                std::cerr << "error: invalid watch interval: " << value << "\n";
                return 2;
            }
        } else if (arg == "--disk") {
            if (i + 1 >= argc) {
                std::cerr << "error: --disk requires a mount point\n";
                return 2;
            }
            options.mounts.push_back(argv[++i]);
        } else if (startsWith(arg, "--disk=")) {
            options.mounts.push_back(arg.substr(7));
        } else {
            std::cerr << "error: unknown argument: " << arg << "\n";
            printUsage(std::cerr);
            return 2;
        }
    }

    // Default to root filesystem when no --disk option was provided.
    if (options.mounts.empty()) {
        options.mounts.push_back("/");
    }

    SystemMonitor monitor;

    // One-shot mode prints a single snapshot and exits.
    if (!options.watch) {
        std::cout << collectOutput(monitor, options) << "\n";
        return 0;
    }

    // Watch mode: install handlers so Ctrl-C/SIGTERM exit cleanly.
    std::signal(SIGINT, handleSignal);
    std::signal(SIGTERM, handleSignal);

    // Only clear the screen and hide the cursor when attached to a terminal.
    const bool interactive = isatty(STDOUT_FILENO) != 0;
    if (interactive) {
        // Hide the cursor while refreshing; show it again before exiting.
        std::cout << "\033[?25l";
    }

    const auto interval = std::chrono::duration<double>(options.interval);
    while (g_stop == 0) {
        // Redraw from the top-left corner each iteration on a terminal.
        if (interactive) {
            std::cout << "\033[H\033[2J";
        }
        std::cout << collectOutput(monitor, options) << "\n" << std::flush;
        if (g_stop != 0) {
            break;
        }

        // Sleep in short slices so a signal is noticed promptly.
        const auto deadline = std::chrono::steady_clock::now() + interval;
        while (g_stop == 0 && std::chrono::steady_clock::now() < deadline) {
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        }
    }

    // Restore the terminal cursor before leaving watch mode.
    if (interactive) {
        std::cout << "\033[?25h";
    }
    return 0;
}

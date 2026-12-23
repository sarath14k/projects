#include "sysmon/cli.hpp"

#include "sysmon/version.hpp"

#include <string>
#include <utility>
#include <vector>

namespace sysmon {
namespace {

CliResult make_error(std::string message)
{
    CliResult result;
    result.action = CliAction::Error;
    result.exit_code = 2;
    result.output = std::move(message);
    return result;
}

CliResult make_print_and_exit(std::string text)
{
    CliResult result;
    result.action = CliAction::PrintAndExit;
    result.exit_code = 0;
    result.output = std::move(text);
    return result;
}

}  // namespace

std::string version_text()
{
    return std::string("sysmon-bar ") + kVersion + "\n";
}

std::string help_text()
{
    return
        "Usage: sysmon-bar [OPTIONS]\n"
        "\n"
        "Print or serve a single-line JSON system monitor snapshot.\n"
        "\n"
        "Modes:\n"
        "  --once                 Print one snapshot to stdout and exit (default)\n"
        "  --serve                Run a Unix-domain socket daemon\n"
        "  --client               Fetch one snapshot from a running daemon\n"
        "\n"
        "Options:\n"
        "  --socket PATH          Socket path for --serve/--client\n"
        "                         (default: $XDG_RUNTIME_DIR/sysmon-bar.sock,\n"
        "                          or /tmp/sysmon-bar-<uid>.sock)\n"
        "  --disk MOUNT           Filesystem to report; repeatable (default: /)\n"
        "  --help, -h             Show this help and exit\n"
        "  --version, -V          Show version and exit\n"
        "\n"
        "Examples:\n"
        "  sysmon-bar\n"
        "  sysmon-bar --once --disk / --disk /home\n"
        "  sysmon-bar --serve --socket /tmp/sysmon-bar.sock --disk /\n"
        "  sysmon-bar --client --socket /tmp/sysmon-bar.sock\n";
}

CliResult parse_cli(const std::vector<std::string>& args)
{
    CliResult result;
    Options options;

    bool mode_selected = false;
    bool socket_selected = false;
    bool disk_selected = false;

    for (std::size_t i = 0; i < args.size(); ++i) {
        const std::string& argument = args[i];

        // Help and version print immediately, regardless of other mode flags.
        if (argument == "--help" || argument == "-h") {
            return make_print_and_exit(help_text());
        }
        if (argument == "--version" || argument == "-V") {
            return make_print_and_exit(version_text());
        }

        // Modes are mutually exclusive; no flag means "--once".
        if (argument == "--once" || argument == "--serve" || argument == "--client") {
            if (mode_selected) {
                return make_error("only one of --once, --serve, or --client may be specified");
            }
            mode_selected = true;
            if (argument == "--serve") {
                options.mode = Mode::Serve;
            } else if (argument == "--client") {
                options.mode = Mode::Client;
            } else {
                options.mode = Mode::Once;
            }
            continue;
        }

        // --disk MOUNT or --disk=MOUNT; repeatable, order preserved.
        if (argument == "--disk" || argument.rfind("--disk=", 0) == 0) {
            std::string value;
            if (argument == "--disk") {
                if (i + 1 >= args.size()) {
                    return make_error("--disk requires a MOUNT argument");
                }
                value = args[++i];
            } else {
                value = argument.substr(7);  // length of "--disk="
            }
            if (value.empty()) {
                return make_error("--disk requires a non-empty MOUNT argument");
            }
            options.disks.push_back(std::move(value));
            disk_selected = true;
            continue;
        }

        // --socket PATH or --socket=PATH; at most once.
        if (argument == "--socket" || argument.rfind("--socket=", 0) == 0) {
            if (socket_selected) {
                return make_error("--socket may only be specified once");
            }
            std::string value;
            if (argument == "--socket") {
                if (i + 1 >= args.size()) {
                    return make_error("--socket requires a PATH argument");
                }
                value = args[++i];
            } else {
                value = argument.substr(9);  // length of "--socket="
            }
            if (value.empty()) {
                return make_error("--socket requires a non-empty PATH argument");
            }
            options.socket_path = std::move(value);
            socket_selected = true;
            continue;
        }

        // Anything else (including stray positional arguments) is an error.
        return make_error("unknown argument: " + argument);
    }

    // Cross-option validation.
    if (socket_selected && options.mode == Mode::Once) {
        return make_error("--socket is only valid with --serve or --client");
    }
    if (disk_selected && options.mode == Mode::Client) {
        return make_error("--disk is not valid with --client");
    }

    // Default filesystem for modes that collect local metrics.
    if (options.mode != Mode::Client && options.disks.empty()) {
        options.disks.push_back("/");
    }

    result.options = std::move(options);
    return result;
}

}  // namespace sysmon

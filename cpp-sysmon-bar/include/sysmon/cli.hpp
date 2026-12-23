#pragma once

#include <string>
#include <vector>

namespace sysmon {

// Operating mode selected on the command line.
enum class Mode {
    Once,
    Serve,
    Client,
};

// Parsed command-line options.
struct Options {
    Mode mode = Mode::Once;
    std::vector<std::string> disks;  // Mount points to report (Once/Serve only)
    std::string socket_path;         // Empty means "use the default path"
};

// What main() should do after parsing.
enum class CliAction {
    Run,
    PrintAndExit,  // Print output to stdout and exit with exit_code (help/version)
    Error,         // Print output to stderr and exit with exit_code
};

struct CliResult {
    CliAction action = CliAction::Run;
    int exit_code = 0;
    std::string output;
    Options options;
};

// Parse arguments excluding argv[0].
CliResult parse_cli(const std::vector<std::string>& args);

// Help and version text, including the trailing newline.
std::string help_text();
std::string version_text();

}  // namespace sysmon

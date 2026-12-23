#include "sysmon/cli.hpp"
#include "sysmon/client.hpp"
#include "sysmon/daemon.hpp"
#include "sysmon/json.hpp"
#include "sysmon/metrics.hpp"
#include "sysmon/socket_util.hpp"

#include <iostream>
#include <string>
#include <vector>

int main(int argc, char* argv[])
{
    // parse_cli() works on arguments without argv[0].
    std::vector<std::string> args;
    if (argc > 1) {
        args.reserve(static_cast<std::size_t>(argc - 1));
        for (int i = 1; i < argc; ++i) {
            args.emplace_back(argv[i]);
        }
    }

    const sysmon::CliResult cli = sysmon::parse_cli(args);
    if (cli.action == sysmon::CliAction::PrintAndExit) {
        std::cout << cli.output;
        std::cout.flush();
        return cli.exit_code;
    }
    if (cli.action == sysmon::CliAction::Error) {
        std::cerr << "sysmon-bar: " << cli.output << '\n'
                  << "Try 'sysmon-bar --help' for usage.\n";
        return cli.exit_code;
    }

    switch (cli.options.mode) {
    case sysmon::Mode::Once: {
        // One-shot snapshot with its own ~100 ms CPU sample.
        sysmon::MetricsCollector collector(cli.options.disks);
        const sysmon::Snapshot snapshot = collector.collect_once();
        std::cout << sysmon::serialize_snapshot(snapshot) << '\n';
        std::cout.flush();
        if (!std::cout) {
            std::cerr << "sysmon-bar: failed to write snapshot to stdout\n";
            return 1;
        }
        return 0;
    }
    case sysmon::Mode::Serve:
        return sysmon::serve_daemon(sysmon::resolve_socket_path(cli.options.socket_path),
            cli.options.disks);
    case sysmon::Mode::Client:
        return sysmon::fetch_snapshot(sysmon::resolve_socket_path(cli.options.socket_path));
    }

    return 0;  // unreachable: all enum values are handled
}

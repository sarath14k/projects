// Lightweight self-contained tests for sysmon-bar's core logic.
// No external test framework is used, keeping the project dependency-free.

#include "sysmon/cli.hpp"
#include "sysmon/json.hpp"
#include "sysmon/metrics.hpp"
#include "sysmon/socket_util.hpp"
#include "sysmon/types.hpp"

#include <sys/un.h>

#include <unistd.h>

#include <cmath>
#include <cstddef>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <string>
#include <vector>

namespace {

int g_failures = 0;

void check(bool condition, const char* expression, int line)
{
    if (!condition) {
        std::cerr << "FAIL line " << line << ": " << expression << '\n';
        ++g_failures;
    }
}

#define CHECK(expression) check((expression), #expression, __LINE__)

void test_json_escaping()
{
    using sysmon::json_escape;

    CHECK(json_escape("") == "");
    CHECK(json_escape("plain text") == "plain text");
    CHECK(json_escape("a\"b\\c\n\t\r\b\f\x01\x1f")
        == "a\\\"b\\\\c\\n\\t\\r\\b\\f\\u0001\\u001f");
    // Valid UTF-8 bytes must pass through untouched.
    CHECK(json_escape("caf\xc3\xa9") == "caf\xc3\xa9");
}

void test_serialization()
{
    using sysmon::DiskStats;
    using sysmon::Snapshot;
    using sysmon::Temperature;

    Snapshot snapshot;
    snapshot.cpu.usage_percent = 12.34;
    snapshot.cpu.load1 = 0.5;
    snapshot.cpu.load5 = 0.25;
    snapshot.cpu.load15 = 0.1;
    snapshot.memory.total_mb = 1024.5;
    snapshot.memory.used_mb = 512.25;
    snapshot.memory.usage_percent = 50.0;
    snapshot.temperatures.push_back(Temperature {"sensor \"x\"\\y\n", "temp1", 81.26, "hot"});
    snapshot.temperatures.push_back(Temperature {"k10temp", "temp3", 75.0, "warm"});
    snapshot.disks.push_back(DiskStats {"/mnt/a\"b", 100.0, 40.5, 59.5});
    snapshot.uptime_seconds = 1234.5;
    snapshot.timestamp = 1700000000;

    const std::string expected =
        "{\"cpu\":{\"usage_percent\":12.34,\"load1\":0.50,\"load5\":0.25,\"load15\":0.10},"
        "\"memory\":{\"total_mb\":1024.50,\"used_mb\":512.25,\"usage_percent\":50.00},"
        "\"temperatures\":["
        "{\"label\":\"sensor \\\"x\\\"\\\\y\\n\",\"sensor\":\"temp1\",\"value_c\":81.3,\"status\":\"hot\"},"
        "{\"label\":\"k10temp\",\"sensor\":\"temp3\",\"value_c\":75.0,\"status\":\"warm\"}],"
        "\"disks\":[{\"mount\":\"/mnt/a\\\"b\",\"total_gb\":100.00,\"free_gb\":40.50,"
        "\"usage_percent\":59.50}],"
        "\"uptime_seconds\":1234.50,\"timestamp\":1700000000}";

    const std::string actual = sysmon::serialize_snapshot(snapshot);
    CHECK(actual == expected);
    CHECK(actual.find('\n') == std::string::npos);

    // Non-finite values must never leak "nan"/"inf" into JSON.
    Snapshot odd;
    odd.cpu.usage_percent = std::numeric_limits<double>::quiet_NaN();
    odd.memory.used_mb = std::numeric_limits<double>::infinity();
    const std::string odd_json = sysmon::serialize_snapshot(odd);
    CHECK(odd_json.find("nan") == std::string::npos);
    CHECK(odd_json.find("inf") == std::string::npos);
    CHECK(odd_json.find("\"temperatures\":[]") != std::string::npos);
    CHECK(odd_json.find("\"disks\":[]") != std::string::npos);
    CHECK(odd_json.find("\"used_mb\":0.00") != std::string::npos);
}

void test_cli_parsing()
{
    using sysmon::CliAction;
    using sysmon::Mode;
    using sysmon::parse_cli;
    using std::vector;
    using std::string;

    // No arguments: one-shot mode with the default disk.
    const auto defaults = parse_cli({});
    CHECK(defaults.action == CliAction::Run);
    CHECK(defaults.options.mode == Mode::Once);
    CHECK(defaults.options.disks == vector<string> {"/"});
    CHECK(defaults.options.socket_path.empty());

    // Daemon flags: --socket=..., --disk and --disk=... preserve order.
    const auto serve = parse_cli({"--serve", "--socket=/tmp/test.sock", "--disk", "/",
        "--disk=/home", "--disk", "/boot"});
    CHECK(serve.action == CliAction::Run);
    CHECK(serve.options.mode == Mode::Serve);
    CHECK(serve.options.socket_path == "/tmp/test.sock");
    CHECK((serve.options.disks == vector<string> {"/", "/home", "/boot"}));

    // Client mode does not collect local metrics, so its disk list stays empty.
    const auto client = parse_cli({"--client", "--socket", "/tmp/test.sock"});
    CHECK(client.action == CliAction::Run);
    CHECK(client.options.mode == Mode::Client);
    CHECK(client.options.socket_path == "/tmp/test.sock");
    CHECK(client.options.disks.empty());

    const auto once = parse_cli({"--once", "--disk", "/home"});
    CHECK(once.action == CliAction::Run);
    CHECK(once.options.mode == Mode::Once);
    CHECK(once.options.disks == vector<string> {"/home"});

    // Help and version print and exit successfully.
    const auto help = parse_cli({"--help"});
    CHECK(help.action == CliAction::PrintAndExit);
    CHECK(help.exit_code == 0);
    CHECK(help.output.find("Usage: sysmon-bar") != string::npos);

    const auto version = parse_cli({"--version"});
    CHECK(version.action == CliAction::PrintAndExit);
    CHECK(version.exit_code == 0);
    CHECK(version.output == "sysmon-bar 1.0.0\n");

    // Error cases return exit code 2 with a message.
    const std::vector<vector<string>> bad_invocations = {
        {"--serve", "--client"},
        {"--once", "--serve"},
        {"--client", "--client"},
        {"--bogus"},
        {"stray"},
        {"--client", "--disk", "/"},
        {"--socket", "/tmp/test.sock"},
        {"--socket"},
        {"--socket="},
        {"--disk"},
        {"--disk="},
        {"--serve", "--socket", "/tmp/a", "--socket", "/tmp/b"},
    };
    for (const auto& args : bad_invocations) {
        const auto parsed = parse_cli(args);
        CHECK(parsed.action == CliAction::Error);
        CHECK(parsed.exit_code == 2);
        CHECK(!parsed.output.empty());
    }
}

void test_socket_utilities()
{
    using sysmon::make_unix_address;
    using sysmon::resolve_socket_path;

    // Explicit paths win and are copied into sockaddr_un.
    CHECK(resolve_socket_path("/tmp/explicit.sock") == "/tmp/explicit.sock");

    sockaddr_un address {};
    std::string error;
    CHECK(make_unix_address("/tmp/explicit.sock", address, error));
    CHECK(address.sun_family == AF_UNIX);
    CHECK(std::string(address.sun_path) == "/tmp/explicit.sock");

    // $XDG_RUNTIME_DIR is preferred when set (with or without a trailing slash).
    CHECK(::setenv("XDG_RUNTIME_DIR", "/tmp/sysmon-test-runtime", 1) == 0);
    CHECK(resolve_socket_path("") == "/tmp/sysmon-test-runtime/sysmon-bar.sock");
    CHECK(::setenv("XDG_RUNTIME_DIR", "/tmp/sysmon-test-runtime/", 1) == 0);
    CHECK(resolve_socket_path("") == "/tmp/sysmon-test-runtime/sysmon-bar.sock");

    // Without it, the fallback is /tmp/sysmon-bar-<uid>.sock.
    CHECK(::unsetenv("XDG_RUNTIME_DIR") == 0);
    const std::string fallback = "/tmp/sysmon-bar-"
        + std::to_string(static_cast<unsigned long long>(::getuid())) + ".sock";
    CHECK(resolve_socket_path("") == fallback);
    CHECK(resolve_socket_path("").size() < sizeof(address.sun_path));

    // Empty and oversized paths are rejected gracefully.
    CHECK(!make_unix_address("", address, error));
    CHECK(!error.empty());
    const std::string oversized(sizeof(address.sun_path), 'x');
    CHECK(!make_unix_address(oversized, address, error));
    CHECK(error.find("too long") != std::string::npos);
}

void test_live_collection()
{
    using sysmon::MetricsCollector;
    using sysmon::Snapshot;
    using sysmon::Temperature;
    using std::string;

    // Seeded periodic collection (the daemon path).
    MetricsCollector collector({"/"});
    CHECK(collector.seed_cpu());
    const Snapshot periodic = collector.collect();

    // One-shot collection (the --once path) takes its own ~100 ms sample.
    const Snapshot once = collector.collect_once();

    const Snapshot* samples[] = {&periodic, &once};
    for (const Snapshot* sample : samples) {
        CHECK(std::isfinite(sample->cpu.usage_percent));
        CHECK(sample->cpu.usage_percent >= 0.0 && sample->cpu.usage_percent <= 100.0);
        CHECK(std::isfinite(sample->cpu.load1));
        CHECK(std::isfinite(sample->cpu.load5));
        CHECK(std::isfinite(sample->cpu.load15));
        CHECK(sample->cpu.load1 >= 0.0 && sample->cpu.load5 >= 0.0 && sample->cpu.load15 >= 0.0);

        CHECK(sample->memory.total_mb > 0.0);
        CHECK(sample->memory.used_mb >= 0.0);
        CHECK(sample->memory.used_mb <= sample->memory.total_mb);
        CHECK(sample->memory.usage_percent >= 0.0 && sample->memory.usage_percent <= 100.0);

        CHECK(sample->uptime_seconds > 0.0);
        CHECK(sample->timestamp > 0);

        CHECK(!sample->disks.empty());
        if (!sample->disks.empty()) {
            CHECK(sample->disks.front().mount == "/");
            CHECK(sample->disks.front().total_gb > 0.0);
            CHECK(sample->disks.front().free_gb >= 0.0);
            CHECK(sample->disks.front().usage_percent >= 0.0
                && sample->disks.front().usage_percent <= 100.0);
        }

        for (const Temperature& reading : sample->temperatures) {
            CHECK(!reading.label.empty());
            CHECK(!reading.sensor.empty());
            CHECK(std::isfinite(reading.value_c));
            const bool known_status = reading.status == "ok" || reading.status == "warm"
                || reading.status == "hot";
            CHECK(known_status);
            // Thresholds apply to the raw reading: >= 80 must be hot, and
            // anything >= 70 must at least be warm.
            if (reading.value_c >= 80.0) {
                CHECK(reading.status == "hot");
            } else if (reading.value_c >= 70.0) {
                CHECK(reading.status != "ok");
            }
        }
    }

    // An unreadable mount is skipped instead of producing a bogus entry.
    MetricsCollector missing({"/definitely/not/a/mount", "/"});
    const Snapshot filtered = missing.collect_once();
    CHECK(filtered.disks.size() == 1);
    if (filtered.disks.size() == 1) {
        CHECK(filtered.disks.front().mount == "/");
    }
}

}  // namespace

int main()
{
    test_json_escaping();
    test_serialization();
    test_cli_parsing();
    test_socket_utilities();
    test_live_collection();

    if (g_failures != 0) {
        std::cerr << g_failures << " check(s) failed\n";
        return 1;
    }
    std::cout << "all sysmon-bar tests passed\n";
    return 0;
}

# cpp-sysmon-bar

A small, dependency-free Linux system monitor daemon for desktop bars such as
pikabar / Quickshell on Hyprland.

`sysmon-bar` collects CPU, memory, temperatures, disk usage and uptime, then
emits them as a single-line JSON object. It can run one-shot (`--once`), as a
Unix-domain socket daemon (`--serve`), or query a running daemon (`--client`).

- C++17 + POSIX + the standard library only. No external dependencies.
- CMake build, `-Wall -Wextra -pedantic` clean.
- Socket permissions are `0600`; stale sockets are cleaned up; `SIGINT` and
  `SIGTERM` shut the daemon down cleanly and remove the socket.

## Requirements

- Linux (`/proc`, `/sys/class/hwmon`, `statvfs(3)`, Unix-domain sockets)
- CMake >= 3.16 and a C++17 compiler (tested with GCC 16 / CMake 4.3)

## Build

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
ctest --test-dir build --output-on-failure
```

The executable is `build/sysmon-bar`. To install it:

```sh
cmake --install build --prefix ~/.local   # installs ~/.local/bin/sysmon-bar
```

## Usage

```text
Usage: sysmon-bar [OPTIONS]

Modes:
  --once                 Print one snapshot to stdout and exit (default)
  --serve                Run a Unix-domain socket daemon
  --client               Fetch one snapshot from a running daemon

Options:
  --socket PATH          Socket path for --serve/--client
                         (default: $XDG_RUNTIME_DIR/sysmon-bar.sock,
                          or /tmp/sysmon-bar-<uid>.sock)
  --disk MOUNT           Filesystem to report; repeatable (default: /)
  --help, -h             Show this help and exit
  --version, -V          Show version and exit
```

### One-shot

```sh
./build/sysmon-bar --once
./build/sysmon-bar --once --disk / --disk /home --disk /var
```

Prints one JSON line to stdout and exits `0`. The CPU usage in this mode is
measured over roughly 100 ms, so the command takes a little over 0.1 s.

### Daemon

```sh
# Uses $XDG_RUNTIME_DIR/sysmon-bar.sock, or /tmp/sysmon-bar-<uid>.sock if unset.
./build/sysmon-bar --serve --disk / --disk /home

# Or pick an explicit socket path.
./build/sysmon-bar --serve --socket /tmp/opencode/sysmon-bar.sock
```

On startup the daemon:

1. Checks the socket path. A non-socket path is never overwritten. If an
   existing socket still has a listener, startup fails with an error. If the
   socket is stale (`connect(2)` returns `ECONNREFUSED`), it is unlinked.
2. Creates, binds and listens on the socket. It is created under a restrictive
   umask and then explicitly `chmod(2)`ed to `0600`.
3. Takes an initial snapshot (about 100 ms CPU sample), then refreshes metrics
   every ~1 s. The CPU delta for each refresh is measured against the previous
   sample.
4. On each accepted connection, writes the latest cached snapshot as one JSON
   line and closes the connection. No request bytes are required.

On `SIGINT` or `SIGTERM` the daemon leaves its poll loop, unlinks the socket
(only if it successfully bound it) and exits `0`. A self-pipe is used so the
signal wakes `poll(2)` immediately. Connections are handled one at a time;
since snapshots are small, this is effectively instantaneous.

### Client

```sh
./build/sysmon-bar --client
./build/sysmon-bar --client --socket /tmp/opencode/sysmon-bar.sock
```

Connects to the daemon, prints the received JSON line to stdout and exits `0`.
If the socket is missing, nobody is listening, the path is too long, or the
response times out, it prints a clear error to stderr and exits `1`. Command
line usage errors exit `2`.

> `--serve` and `--client` must resolve to the same socket path. If the bar is
> not started with the same `XDG_RUNTIME_DIR` as the daemon, pass an explicit
> `--socket` to both.

## JSON output

Real output is always a **single line** ending in `\n`. Pretty-printed example:

```json
{
  "cpu": {
    "usage_percent": 12.34,
    "load1": 0.50,
    "load5": 0.25,
    "load15": 0.10
  },
  "memory": {
    "total_mb": 15587.30,
    "used_mb": 4777.80,
    "usage_percent": 30.65
  },
  "temperatures": [
    {"label": "k10temp", "sensor": "temp1", "value_c": 47.1, "status": "ok"},
    {"label": "nvme", "sensor": "temp1", "value_c": 81.0, "status": "hot"}
  ],
  "disks": [
    {"mount": "/", "total_gb": 931.51, "free_gb": 500.25, "usage_percent": 46.30}
  ],
  "uptime_seconds": 12786.49,
  "timestamp": 1790000000
}
```

### Fields

| Field | Type | Notes |
| --- | --- | --- |
| `cpu.usage_percent` | number (0–100) | Busy CPU time (`total - idle - iowait`) over the sampling delta, from the aggregate `cpu` line in `/proc/stat`. `--once` uses a ~100 ms sample; the daemon uses the delta since its previous refresh. |
| `cpu.load1`, `load5`, `load15` | number | First three values of `/proc/loadavg`. |
| `memory.total_mb` | number | `MemTotal` from `/proc/meminfo`, in MiB (kB / 1024). |
| `memory.used_mb` | number | `MemTotal - MemAvailable`, in MiB. |
| `memory.usage_percent` | number (0–100) | `used / total * 100`. |
| `temperatures` | array | Zero or more readable `temp*_input` files under `/sys/class/hwmon/hwmon*`. |
| `temperatures[].label` | string | Contents of the hwmon `name` file (e.g. `k10temp`, `nvme`); falls back to the `hwmonN` directory name. |
| `temperatures[].sensor` | string | Input name without `_input`, e.g. `temp1`, `temp2`. |
| `temperatures[].value_c` | number | Millidegrees converted to °C, printed with one decimal. |
| `temperatures[].status` | string | `hot` if the raw reading is `>= 80` °C or `>= tempN_max`; otherwise `warm` if `>= 70` °C; otherwise `ok`. If `tempN_max` is missing/unreadable, only the 80 °C rule and warm threshold apply. |
| `disks` | array | One entry per readable `--disk` mount, in the order given. Invalid or unreadable mounts are omitted. |
| `disks[].mount` | string | The mount path exactly as supplied. |
| `disks[].total_gb` | number | `f_blocks * f_frsize` in GiB (1024³ bytes). |
| `disks[].free_gb` | number | `f_bavail * f_frsize` in GiB (space available to unprivileged users, like `df`'s Avail). |
| `disks[].usage_percent` | number (0–100) | `(total - free) / total * 100` using the `free_gb` definition above. |
| `uptime_seconds` | number | First value of `/proc/uptime`. |
| `timestamp` | integer | Unix epoch time in seconds when the snapshot was collected. |

Additional details:

- Temperatures are sorted by `label`, then numerically by sensor (`temp2`
  before `temp10`), so bar output does not jump around.
- Strings are properly JSON-escaped (quotes, backslashes and control
  characters are handled).
- Unreadable `/proc` files, missing sensors or unreadable sysfs attributes are
  skipped or fall back to zero; collection never aborts because of them.
- Non-finite numbers are serialized as `0.00` so the output is always valid JSON.
- Number formatting uses a fixed number of decimals: CPU/memory/disk/uptime two
  decimals, temperatures one decimal. The temperature status thresholds are
  evaluated on the unrounded reading.
- `--client` returns the daemon's most recent snapshot, so it can be up to about
  one refresh interval (~1 s) old.

## pikabar / Quickshell integration

Start the daemon once with Hyprland (`~/.config/hypr/hyprland.conf`):

```ini
# Adjust the binary path and disks to match your system.
exec-once = /usr/local/bin/sysmon-bar --serve --disk / --disk /home
```

Then add a small Quickshell widget to a pikabar bar. It polls the daemon once
per second with `sysmon-bar --client`, parses the JSON line and exposes the
latest snapshot to your bar layout. No shell pipeline or `jq` is needed.

```qml
// SysmonBar.qml — drop into your pikabar/Quickshell widgets and add it to the bar.
import QtQuick
import Quickshell
import Quickshell.Io

Item {
    id: root

    // Use an absolute path if the bar's PATH does not include the install dir.
    readonly property string binary: "/usr/local/bin/sysmon-bar"

    // Leave empty to use the default socket, or force the same path on both sides.
    readonly property string socketPath: ""

    property var stats: ({})

    implicitWidth: label.implicitWidth
    implicitHeight: label.implicitHeight

    Timer {
        interval: 1000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            if (!client.running) {
                client.running = true
            }
        }
    }

    Process {
        id: client
        command: root.socketPath.length > 0
            ? [root.binary, "--client", "--socket", root.socketPath]
            : [root.binary, "--client"]

        stdout: StdioCollector {
            onStreamFinished: {
                const raw = text.trim()
                if (raw.length === 0) {
                    return
                }
                try {
                    root.stats = JSON.parse(raw)
                } catch (error) {
                    console.warn("sysmon-bar: invalid JSON:", error)
                }
            }
        }

        stderr: StdioCollector {
            onStreamFinished: {
                const message = text.trim()
                if (message.length > 0) {
                    console.warn(message)
                }
            }
        }
    }

    Text {
        id: label
        color: "#cdd6f4"

        text: {
            const s = root.stats
            if (!s || !s.cpu || !s.memory) {
                return "sysmon: waiting…"
            }

            const temps = s.temperatures || []
            const temp = temps.find(t => t.status === "hot")
                || temps.find(t => t.status === "warm")
                || temps[0]

            let parts = [
                "CPU " + s.cpu.usage_percent.toFixed(0) + "%",
                "MEM " + s.memory.usage_percent.toFixed(0) + "%",
            ]
            if (temp) {
                parts.push(temp.label + " " + temp.sensor + " " + temp.value_c.toFixed(1) + "°C")
            }
            return parts.join("  ")
        }
    }
}
```

Notes for the integration:

- Keep the `--client` arguments in both the daemon and the QML identical when
  using a custom `--socket`.
- `Process` is non-blocking in Quickshell: the timer starts a new client only
  after the previous one has exited. Because the daemon answers from a cached
  snapshot, each client completes in milliseconds.
- `stats.temperatures` may be empty (for example in a VM without hwmon
  sensors); the example handles that by simply omitting the temperature.
- If you do not want a background daemon, you can instead run
  `["/usr/local/bin/sysmon-bar", "--once"]`. It takes ~100 ms per refresh and
  samples CPU anew each time; the daemon mode is cheaper and recommended for a
  bar that polls every second.

## Tests

CTest registers:

- `unit` — JSON escaping/serialization, CLI parsing, socket path handling and
  live metric collection (including a skipped invalid mount).
- `cli_once` — the built binary returns success in `--once` mode.
- `cli_help`, `cli_version` — help/version output and exit status.

Run them with:

```sh
ctest --test-dir build --output-on-failure
```

Manual verification used during development:

```sh
./build/sysmon-bar --once | python3 -m json.tool
./build/sysmon-bar --help
./build/sysmon-bar --version

./build/sysmon-bar --serve --socket /tmp/opencode/sysmon-bar.sock &
daemon_pid=$!
./build/sysmon-bar --client --socket /tmp/opencode/sysmon-bar.sock | python3 -m json.tool
./build/sysmon-bar --client --socket /tmp/opencode/sysmon-bar.sock | python3 -m json.tool
kill -TERM "$daemon_pid"
wait "$daemon_pid"
test ! -e /tmp/opencode/sysmon-bar.sock
```

## Project layout

```text
CMakeLists.txt
include/sysmon/   public headers (types, metrics, json, cli, daemon, client, socket_util, version)
src/              implementations + main.cpp
tests/            dependency-free C++ test binary
README.md
```

## Caveats

- Linux-only by design: it reads `/proc` and `/sys/class/hwmon`, uses
  `statvfs(3)`, Unix-domain sockets and `MSG_NOSIGNAL` (with a fallback if the
  macro is unavailable).
- Only the metrics in the schema are reported. There is no GPU utilization,
  network, fan or per-core CPU data.
- `total_mb`/`used_mb` are MiB and `total_gb`/`free_gb` are GiB, although the
  JSON field names use the shorter `mb`/`gb` suffixes.
- The daemon serves one connection at a time without a request protocol. It is
  intended for local, single-user bar use; socket permissions restrict access
  to the owning user.
- Temperature labels come from the hwmon `name` attribute as specified, so
  several sensors of one chip share the same label and are distinguished by
  `sensor` (for example `nvme`/`temp1` and `nvme`/`temp2`).

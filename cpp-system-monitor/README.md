# cpp-system-monitor

A small Linux system-monitor CLI written in C++17. It reads CPU and memory
details from `/proc`, filesystem statistics with `statvfs()`, and temperature
sensors from `/sys/class/hwmon`, then prints a human-readable summary or
single-line JSON.

## Build and test

```bash
cmake -S . -B build
cmake --build build
ctest --test-dir build --output-on-failure
```

The parser tests use GoogleTest. CMake uses an installed GoogleTest package if
available; otherwise, it fetches the pinned v1.14.0 source during configuration.

Install to `/usr/local/bin` (optional):

```bash
sudo cmake --install build
```

## Usage

```text
Usage: cpp-system-monitor [OPTIONS]

Options:
  --json            Print a single-line JSON snapshot
  --watch [SEC]     Refresh continuously (default interval: 2 seconds)
  --disk MOUNT      Report disk usage for MOUNT (repeatable, default: /)
  --no-temps        Skip temperature sensor scanning
  -h, --help        Show this help message
  --version         Show version information
```

Examples:

```bash
./build/cpp-system-monitor
./build/cpp-system-monitor --json
./build/cpp-system-monitor --watch 1
./build/cpp-system-monitor --disk / --disk /home
timeout 2 ./build/cpp-system-monitor --watch 0.25 --json
```

Example output:

```text
▲ System Monitor
├─ CPU: AMD Ryzen 5 7600 6-Core Processor
│  Freq: 4938.5 MHz
│  Cores: 6 physical, 12 logical
├─ RAM: 4/15 GB (30.5%)
├─ Disk /: 913G total, 859G free (4.9%)
├─ Temp temp1 (amdgpu): 54.0°C [ok]
└─ Type: 64-bit system
```

JSON output (single line):

```json
{"cpu":{"model":"AMD Ryzen 5 7600 6-Core Processor","cores":6,"threads":12,"frequency_mhz":4938.1},"memory":{"total_gb":15,"used_gb":4,"usage_percent":30.5},"disks":[{"mount":"/","total_gb":913,"free_gb":859,"usage_percent":4.9}],"temperatures":[{"label":"amdgpu","sensor":"temp1","value":54.0,"status":"ok"}],"arch":"64-bit"}
```

## Project layout

- `include/system_monitor.hpp` — structs, `SystemMonitor` class, formatting and
  JSON escaping API.
- `include/sysmon_parsers.hpp` — pure parsing helpers (`parseCpuInfo`,
  `parseMemInfo`, `diskInfoFromStatvfs`).
- `src/cpu_parser.cpp`, `src/memory_parser.cpp`, `src/disk_parser.cpp` — pure
  parser implementations.
- `src/system_monitor.cpp` — `/proc` and `statvfs()` readers.
- `src/temperature.cpp` — `/sys/class/hwmon` temperature scanning.
- `src/format.cpp` — text summary, JSON output, and JSON escaping.
- `include/file_utils.hpp`, `src/file_utils.cpp` — internal file-reading helpers.
- `src/main.cpp` — CLI argument parsing, watch loop, signal handling.
- `tests/test_cpu.cpp`, `tests/test_memory.cpp`, `tests/test_disk.cpp`,
  `tests/test_format.cpp` — GoogleTest suites registered with CTest.

## Notes and limitations

- CPU core count uses unique `physical id`/`core id` pairs, falling back to the
  `cpu cores` field or logical processor count.
- CPU frequency is read from the first logical CPU in `/proc/cpuinfo` and can
  vary with load.
- Memory and disk sizes are stored in whole GiB, so displayed sizes are rounded
  down.
- Temperature entries cover all `/sys/class/hwmon` sensors (GPU, CPU, NVMe,
  ACPI, network), not only GPUs.
- In `--watch` mode the screen is cleared only when stdout is a terminal;
  Ctrl-C exits cleanly.

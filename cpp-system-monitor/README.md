# cpp-system-monitor

A small Linux system-monitor demo written in C++17. The program reads CPU and
memory details from `/proc`, filesystem statistics with `statvfs()`, and prints
a short summary.

## `src/main.cpp` line-by-line explanation

Blank lines separate sections and have no effect on the program.

### Includes and data structures

- **Line 1:** Includes console input/output support; `std::cout` is used below.
- **Line 2:** Includes stream formatting tools such as `std::fixed` and `std::setprecision`.
- **Line 3:** Includes `std::string`.
- **Line 4:** Includes file input streams for reading `/proc` files.
- **Line 5:** Includes stream iterators used to read a complete file.
- **Line 6:** Includes string-stream facilities; it is currently unused.
- **Line 7:** Includes `std::optional`, used to represent disk lookup success or failure.
- **Line 8:** Includes Linux filesystem-statistics declarations for `statvfs()`.
- **Line 10:** Comment identifying the data-structure section.
- **Line 11:** Declares `CpuInfo`, the type that groups CPU data.
- **Line 12:** Holds the CPU model name.
- **Line 13:** Holds a physical-core count; it currently remains zero because counting is not implemented.
- **Line 14:** Holds a thread count; it currently remains zero because counting is not implemented.
- **Line 15:** Holds CPU frequency in MHz, defaulting to zero if it cannot be parsed.
- **Line 16:** Ends `CpuInfo`.
- **Line 18:** Declares `MemInfo`, the type that groups memory data.
- **Line 19:** Holds total RAM in whole GiB (despite the output label saying `GB`).
- **Line 20:** Holds used RAM in whole GiB.
- **Line 21:** Holds memory usage as a percentage.
- **Line 22:** Ends `MemInfo`.
- **Line 24:** Declares `DiskInfo`, the type that groups disk data.
- **Line 25:** Holds the mount-point path.
- **Line 26:** Holds total filesystem capacity in whole GiB.
- **Line 27:** Holds available space in whole GiB.
- **Line 28:** Holds filesystem usage as a percentage.
- **Line 29:** Ends `DiskInfo`.

### `readFile()`

- **Line 31:** Comment marking the file-reading helper.
- **Line 32:** Defines a file-local helper that accepts a path and returns its contents as a string.
- **Line 33:** Opens the path for reading.
- **Line 34:** Uses a conditional expression: if the file opened, constructs a string from its beginning to end; otherwise, returns an empty string.
- **Line 35:** Ends `readFile()`.

### `getCpuInfo()`

- **Line 37:** Comment marking the CPU implementation.
- **Line 38:** Declares a function that returns collected CPU information.
- **Line 39:** Creates a `CpuInfo` object with its default values.
- **Line 40:** Reads `/proc/cpuinfo` into a string.
- **Line 42:** Searches for the first `model name` entry.
- **Line 43:** Continues only if that entry exists.
- **Line 44:** Finds the colon and moves two characters forward, expecting the colon and following space.
- **Line 45:** Finds the end of that line.
- **Line 46:** Continues only if a line ending was found.
- **Line 47:** Copies the model-name text into `info.model_name`.
- **Lines 48-49:** Loops while the model name begins with whitespace that this code explicitly recognizes: a space or tab.
- **Line 50:** Erases one leading whitespace character.
- **Lines 51-53:** Close the loop and the nested `if` statements.
- **Line 55:** Comment noting that physical-core counting is not implemented.
- **Line 56:** Explicitly leaves the core count at zero.
- **Lines 57-58:** Comments noting that counting processor entries would only approximate logical threads, while physical-core counting requires checking core identifiers.
- **Line 60:** Searches the CPU data for the first `cpu MHz` field.
- **Line 61:** Continues if the field is present.
- **Line 62:** Finds the colon that separates the field name from its value.
- **Line 63:** Finds the end of the field's line.
- **Line 64:** Continues only if both delimiters were found.
- **Line 65:** Comment explaining that the value is per logical CPU and this implementation uses the first one.
- **Line 66:** Converts the text after the colon to a floating-point number and stores it in MHz.
- **Lines 67-68:** Close the conditional blocks.
- **Line 70:** Returns the collected CPU details.
- **Line 71:** Ends `getCpuInfo()`.

### `getMemInfo()`

- **Line 73:** Comment marking the memory implementation.
- **Line 74:** Declares a function returning memory information.
- **Line 75:** Creates a default `MemInfo`.
- **Line 76:** Reads `/proc/meminfo`.
- **Lines 78-79:** Declare total and available memory values in kilobytes; zero is the initial value.
- **Line 81:** Searches for the `MemTotal:` field.
- **Line 82:** Continues if the field was found.
- **Line 83:** Sets `start` to the character after the 9-character field name.
- **Line 84:** Finds the `" kB"` suffix to identify the end of the number.
- **Line 85:** Continues if that suffix exists.
- **Line 86:** Converts the numeric text to `long` and saves total memory in kilobytes.
- **Lines 87-88:** Close the nested checks.
- **Line 90:** Searches for `MemAvailable:`.
- **Line 91:** Continues if the field was found.
- **Line 92:** Sets `start` to the character after the 13-character field name.
- **Line 93:** Finds the `" kB"` suffix.
- **Line 94:** Continues if the suffix exists.
- **Line 95:** Parses available memory in kilobytes.
- **Lines 96-97:** Close the nested checks.
- **Line 99:** Calculates memory results only if a positive total was read.
- **Line 100:** Comment explaining why subtraction is done before converting units.
- **Line 101:** Subtracts available from total in kilobytes, guarding against a negative result.
- **Line 102:** Defines the number of kibibytes in one gibibyte.
- **Line 103:** Converts total RAM to whole GiB.
- **Line 104:** Converts used RAM to whole GiB.
- **Line 105:** Calculates the percentage from the more precise kilobyte values.
- **Line 106:** Ends the total-memory check.
- **Line 108:** Returns the memory information.
- **Line 109:** Ends `getMemInfo()`.

### `getDiskInfo()`

- **Line 111:** Comment marking the disk implementation.
- **Line 112:** Defines a function that accepts a mount path and returns either disk information or `std::nullopt`.
- **Line 113:** Initializes the result with the mount path and zero measurements.
- **Line 114:** Declares a `statvfs` result structure and zero-initializes it.
- **Line 115:** Queries filesystem statistics for the requested mount point; nonzero means failure.
- **Line 116:** Returns `std::nullopt` on query failure.
- **Line 117:** Ends the failure check.
- **Line 119:** Chooses the fragment size when available, otherwise the filesystem block size.
- **Line 120:** Calculates total bytes from the total block count.
- **Line 121:** Calculates bytes available to ordinary users.
- **Line 122:** Comment distinguishes generally free blocks from blocks available to unprivileged users; some free blocks can be reserved.
- **Lines 123-125:** Calculates used bytes from total blocks minus all free blocks, guarding against underflow.
- **Line 126:** Defines the number of bytes in one GiB.
- **Line 128:** Converts filesystem capacity to whole GiB.
- **Line 129:** Converts available space to whole GiB.
- **Line 130:** Checks that the filesystem has a positive total size.
- **Line 131:** Calculates the percentage of blocks in use.
- **Line 132:** Ends the size check.
- **Line 133:** Returns the populated disk result.
- **Line 134:** Ends `getDiskInfo()`.

### `main()`

- **Line 136:** Comment marking the program entry point section.
- **Line 137:** Defines `main()`, where execution begins.
- **Line 138:** Gets CPU information.
- **Line 139:** Gets memory information.
- **Line 140:** Gets disk information for the root mount `/`.
- **Line 142:** Prints the monitor heading.
- **Line 143:** Prints up to the first 30 characters of the CPU model name.
- **Line 144:** Prints CPU frequency with one digit after the decimal point.
- **Line 145:** Starts the RAM output and enables fixed-point formatting with one decimal digit.
- **Line 146:** Prints used and total memory.
- **Line 147:** Prints the memory usage percentage and ends the line.
- **Line 148:** Checks whether disk information was successfully returned.
- **Line 149:** Prints the total disk size and starts the available-space value.
- **Line 150:** Prints available disk space and usage percentage.
- **Line 151:** Starts the alternative branch for disk lookup failure.
- **Line 152:** Prints an error message when disk statistics could not be read.
- **Line 153:** Ends the disk success/failure branch.
- **Line 154:** Prints architecture based on pointer size: 8 bytes is reported as 64-bit, otherwise 32-bit.
- **Line 156:** Returns zero to indicate successful program completion.
- **Line 157:** Ends `main()`.

## Other project files

### `CMakeLists.txt`

- **Line 1:** Requires CMake version 3.14 or newer.
- **Line 2:** Sets the project name, version, and C++ as its language.
- **Line 4:** Selects the C++17 standard.
- **Line 5:** Requires C++17 rather than allowing an older compiler default.
- **Line 7:** Creates the `cpp-system-monitor` executable from `src/main.cpp`.
- **Lines 9-12:** Adds the project's `include/` directory to the target's include paths.
- **Line 14:** Enables common warning flags for GCC and Clang.
- **Line 16:** Installs the executable under `/usr/local/bin`.

### `include/system_monitor.hpp`

- **Line 1:** `#pragma once` prevents repeated inclusion of this header.
- **Lines 3-7:** Include standard-library types used by the declarations.
- **Lines 9-14:** Define a GPU-temperature record with a label, sensor name, value, and status.
- **Lines 16-21:** Define CPU information fields.
- **Lines 23-27:** Define memory information fields.
- **Lines 29-34:** Define disk information fields.
- **Lines 36-45:** Declare the `SystemMonitor` class and its methods; these methods are not implemented or used by the current `main.cpp`.

## Build and run

```bash
cmake -S . -B build
cmake --build build
./build/cpp-system-monitor
```

## Current limitations

- CPU core and thread counts are not calculated and remain zero.
- CPU frequency is read from the first logical CPU entry and can vary with processor load.
- Memory and disk sizes are stored as whole GiB, so displayed sizes are rounded down.
- `SystemMonitor` in the header is a declaration only and is not connected to the executable.

#include "sysmon/json.hpp"

#include <cmath>
#include <iomanip>
#include <locale>
#include <sstream>
#include <string>
#include <string_view>

namespace sysmon {
namespace {

// Format a finite double with a fixed number of decimals in the C locale.
// JSON cannot represent NaN/Infinity, so anything non-finite becomes zero.
std::string fixed_number(double value, int precision)
{
    if (!std::isfinite(value)) {
        value = 0.0;
    }
    std::ostringstream output;
    output.imbue(std::locale::classic());
    output << std::fixed << std::setprecision(precision) << value;
    return output.str();
}

}  // namespace

std::string json_escape(std::string_view input)
{
    std::string output;
    output.reserve(input.size() + 8);

    for (const char character : input) {
        const unsigned char byte = static_cast<unsigned char>(character);
        switch (byte) {
        case '"':
            output += "\\\"";
            break;
        case '\\':
            output += "\\\\";
            break;
        case '\b':
            output += "\\b";
            break;
        case '\f':
            output += "\\f";
            break;
        case '\n':
            output += "\\n";
            break;
        case '\r':
            output += "\\r";
            break;
        case '\t':
            output += "\\t";
            break;
        default:
            if (byte < 0x20) {
                // Remaining control characters use the \u00XX escape.
                constexpr char kHexDigits[] = "0123456789abcdef";
                output += "\\u00";
                output.push_back(kHexDigits[(byte >> 4) & 0x0f]);
                output.push_back(kHexDigits[byte & 0x0f]);
            } else {
                // Printable ASCII and UTF-8 bytes pass through unchanged.
                output.push_back(character);
            }
            break;
        }
    }

    return output;
}

std::string serialize_snapshot(const Snapshot& snapshot)
{
    std::ostringstream out;
    out.imbue(std::locale::classic());

    // Top-level object, CPU and memory blocks.
    out << "{\"cpu\":{\"usage_percent\":" << fixed_number(snapshot.cpu.usage_percent, 2)
        << ",\"load1\":" << fixed_number(snapshot.cpu.load1, 2)
        << ",\"load5\":" << fixed_number(snapshot.cpu.load5, 2)
        << ",\"load15\":" << fixed_number(snapshot.cpu.load15, 2)
        << "},\"memory\":{\"total_mb\":" << fixed_number(snapshot.memory.total_mb, 2)
        << ",\"used_mb\":" << fixed_number(snapshot.memory.used_mb, 2)
        << ",\"usage_percent\":" << fixed_number(snapshot.memory.usage_percent, 2)
        << "},\"temperatures\":[";

    // Temperature array.
    for (std::size_t i = 0; i < snapshot.temperatures.size(); ++i) {
        if (i != 0) {
            out << ',';
        }
        const Temperature& reading = snapshot.temperatures[i];
        out << "{\"label\":\"" << json_escape(reading.label)
            << "\",\"sensor\":\"" << json_escape(reading.sensor)
            << "\",\"value_c\":" << fixed_number(reading.value_c, 1)
            << ",\"status\":\"" << json_escape(reading.status) << "\"}";
    }

    out << "],\"disks\":[";

    // Disk array.
    for (std::size_t i = 0; i < snapshot.disks.size(); ++i) {
        if (i != 0) {
            out << ',';
        }
        const DiskStats& disk = snapshot.disks[i];
        out << "{\"mount\":\"" << json_escape(disk.mount)
            << "\",\"total_gb\":" << fixed_number(disk.total_gb, 2)
            << ",\"free_gb\":" << fixed_number(disk.free_gb, 2)
            << ",\"usage_percent\":" << fixed_number(disk.usage_percent, 2) << '}';
    }

    // Remaining scalar fields.
    out << "],\"uptime_seconds\":" << fixed_number(snapshot.uptime_seconds, 2)
        << ",\"timestamp\":" << snapshot.timestamp << '}';

    return out.str();
}

}  // namespace sysmon

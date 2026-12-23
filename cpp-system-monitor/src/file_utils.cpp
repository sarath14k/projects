#include "file_utils.hpp"

#include <fstream>
#include <iterator>

namespace sysmon {

std::string readFile(const std::string& path) {
    // Open the path as a regular file; missing or unreadable files yield "".
    std::ifstream stream(path);
    if (!stream.is_open()) {
        return "";
    }
    // Stream iterators copy the complete file contents into the string.
    return std::string(std::istreambuf_iterator<char>(stream), {});
}

std::optional<double> readNumberFile(const std::string& path) {
    // Read the whole file first so we can treat empty content as failure.
    const std::string content = readFile(path);
    if (content.empty()) {
        return std::nullopt;
    }
    try {
        // sysfs numeric files are ASCII numbers with a trailing newline.
        return std::stod(content);
    } catch (...) {
        // Invalid or out-of-range content is reported as unavailable.
        return std::nullopt;
    }
}

}  // namespace sysmon

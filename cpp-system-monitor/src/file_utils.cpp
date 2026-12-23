#include "file_utils.hpp"

#include <fstream>
#include <iterator>

namespace sysmon {

std::string readFile(const std::string& path) {
    std::ifstream stream(path);
    if (!stream.is_open()) {
        return "";
    }
    return std::string(std::istreambuf_iterator<char>(stream), {});
}

std::optional<double> readNumberFile(const std::string& path) {
    const std::string content = readFile(path);
    if (content.empty()) {
        return std::nullopt;
    }
    try {
        return std::stod(content);
    } catch (...) {
        return std::nullopt;
    }
}

}  // namespace sysmon

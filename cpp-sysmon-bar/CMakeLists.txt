cmake_minimum_required(VERSION 3.16)

project(cpp-sysmon-bar
    VERSION 1.0.0
    DESCRIPTION "Lightweight Linux system monitor snapshot daemon for desktop bars"
    LANGUAGES CXX
)

# C++17, no compiler-specific language extensions, warnings on for all targets.
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(SYSMON_WARNING_FLAGS -Wall -Wextra -pedantic)

# Shared core: metrics collection, JSON serialization, CLI parsing and client/socket helpers.
add_library(sysmon_core STATIC
    src/cli.cpp
    src/client.cpp
    src/json.cpp
    src/metrics.cpp
    src/socket_util.cpp
)
target_include_directories(sysmon_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_compile_options(sysmon_core PRIVATE ${SYSMON_WARNING_FLAGS})
target_compile_definitions(sysmon_core PUBLIC SYSMON_BAR_VERSION="${PROJECT_VERSION}")

# Main executable: one-shot mode, socket daemon and client entry point.
add_executable(sysmon-bar
    src/daemon.cpp
    src/main.cpp
)
target_link_libraries(sysmon-bar PRIVATE sysmon_core)
target_compile_options(sysmon-bar PRIVATE ${SYSMON_WARNING_FLAGS})

# Optional: `cmake --install build --prefix ~/.local` installs bin/sysmon-bar.
install(TARGETS sysmon-bar RUNTIME DESTINATION bin)

# Lightweight unit tests plus CLI smoke tests.
include(CTest)
if(BUILD_TESTING)
    add_executable(sysmon_tests tests/test_main.cpp)
    target_link_libraries(sysmon_tests PRIVATE sysmon_core)
    target_compile_options(sysmon_tests PRIVATE ${SYSMON_WARNING_FLAGS})

    add_test(NAME unit COMMAND sysmon_tests)
    add_test(NAME cli_once COMMAND $<TARGET_FILE:sysmon-bar> --once)
    add_test(NAME cli_help COMMAND $<TARGET_FILE:sysmon-bar> --help)
    set_tests_properties(cli_help PROPERTIES PASS_REGULAR_EXPRESSION "Usage: sysmon-bar")

    add_test(NAME cli_version COMMAND $<TARGET_FILE:sysmon-bar> --version)
    set_tests_properties(cli_version PROPERTIES PASS_REGULAR_EXPRESSION "sysmon-bar ${PROJECT_VERSION}")
endif()

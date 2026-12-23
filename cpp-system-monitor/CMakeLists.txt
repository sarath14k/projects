cmake_minimum_required(VERSION 3.14)
project(cpp-system-monitor VERSION 1.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(sysmon_core STATIC
  src/parsers.cpp
  src/system_monitor.cpp
)

target_include_directories(sysmon_core PUBLIC
  ${CMAKE_CURRENT_SOURCE_DIR}/include
)

target_compile_options(sysmon_core PRIVATE -Wall -Wextra -pedantic)

add_executable(cpp-system-monitor src/main.cpp)

target_link_libraries(cpp-system-monitor PRIVATE sysmon_core)
target_compile_options(cpp-system-monitor PRIVATE -Wall -Wextra -pedantic)

include(CTest)
if(BUILD_TESTING)
  add_executable(sysmon_tests tests/test_parsers.cpp)
  target_link_libraries(sysmon_tests PRIVATE sysmon_core)
  target_compile_options(sysmon_tests PRIVATE -Wall -Wextra -pedantic)
  add_test(NAME sysmon_tests COMMAND sysmon_tests)
endif()

install(TARGETS cpp-system-monitor DESTINATION /usr/local/bin)

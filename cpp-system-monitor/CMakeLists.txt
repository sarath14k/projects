cmake_minimum_required(VERSION 3.14)
project(cpp-system-monitor VERSION 1.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(sysmon_core STATIC
  src/cpu_parser.cpp
  src/disk_parser.cpp
  src/file_utils.cpp
  src/format.cpp
  src/memory_parser.cpp
  src/system_monitor.cpp
  src/temperature.cpp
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
  find_package(GTest QUIET)
  if(TARGET GTest::gtest_main)
    set(SYSMON_GTEST_MAIN GTest::gtest_main)
  elseif(TARGET GTest::Main)
    set(SYSMON_GTEST_MAIN GTest::Main)
  else()
    include(FetchContent)
    set(BUILD_GMOCK OFF CACHE BOOL "" FORCE)
    FetchContent_Declare(
      googletest
      GIT_REPOSITORY https://github.com/google/googletest.git
      GIT_TAG v1.14.0
      GIT_SHALLOW TRUE
    )
    FetchContent_MakeAvailable(googletest)
    set(SYSMON_GTEST_MAIN gtest_main)
  endif()

  add_executable(sysmon_tests
    tests/test_cpu.cpp
    tests/test_disk.cpp
    tests/test_format.cpp
    tests/test_memory.cpp
  )
  target_link_libraries(sysmon_tests PRIVATE sysmon_core ${SYSMON_GTEST_MAIN})
  target_compile_options(sysmon_tests PRIVATE -Wall -Wextra -pedantic)
  include(GoogleTest)
  gtest_discover_tests(sysmon_tests)
endif()

install(TARGETS cpp-system-monitor DESTINATION /usr/local/bin)

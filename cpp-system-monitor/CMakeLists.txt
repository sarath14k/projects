cmake_minimum_required(VERSION 3.14)
project(cpp-system-monitor VERSION 1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_executable(cpp-system-monitor src/main.cpp)

target_include_directories(cpp-system-monitor PRIVATE
  $<BUILD_INTERFACE:${CMAKE_SOURCE_DIR}/include>
  $<INSTALL_INTERFACE:include>
)

target_compile_options(cpp-system-monitor PRIVATE -Wall -Wextra -pedantic)

install(TARGETS cpp-system-monitor DESTINATION /usr/local/bin)

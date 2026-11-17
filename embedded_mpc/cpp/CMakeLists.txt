cmake_minimum_required(VERSION 3.15)
project(embedded_mpc_sil CXX)

set(CMAKE_CXX_STANDARD 11)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()
add_compile_options(-O2 -Wall -Wextra)

include_directories(${CMAKE_SOURCE_DIR}/include ${CMAKE_SOURCE_DIR}/../tests)

# The MPC library (identical source will later be cross-compiled for the STM32).
add_library(mpc STATIC src/mpc.cpp)
target_include_directories(mpc PUBLIC ${CMAKE_SOURCE_DIR}/include)

# Shared library so the Python plant can drive the REAL C++ controller (SIL),
# the same interface later used over USB-serial for PIL.
add_library(mpc_shared SHARED src/mpc.cpp)
set_target_properties(mpc_shared PROPERTIES OUTPUT_NAME mpc)
target_include_directories(mpc_shared PUBLIC ${CMAKE_SOURCE_DIR}/include)

# SIL test: C++ vs Python oracle vectors.
add_executable(test_oracle tests/test_oracle.cpp)
target_link_libraries(test_oracle mpc)

enable_testing()
add_test(NAME oracle_match COMMAND test_oracle)

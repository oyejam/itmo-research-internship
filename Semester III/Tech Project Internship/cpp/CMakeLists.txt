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
target_compile_definitions(mpc_shared PRIVATE MPC_COUNT)   # host-side operation counters
target_include_directories(mpc_shared PUBLIC ${CMAKE_SOURCE_DIR}/include)
if(WIN32)
  # self-contained DLL so Python's ctypes does not need the MinGW runtime on PATH
  target_link_options(mpc_shared PRIVATE -static -static-libgcc -static-libstdc++)
endif()

# Structured, factor-updating solver in double and single precision.
foreach(PREC 64 32)
  if(PREC EQUAL 64)
    set(REALT double)
  else()
    set(REALT float)
  endif()
  add_library(mpcf${PREC} SHARED src/mpc_fast.cpp)
  target_compile_definitions(mpcf${PREC} PRIVATE MPC_REAL=${REALT})
  target_include_directories(mpcf${PREC} PUBLIC ${CMAKE_SOURCE_DIR}/include)
  if(WIN32)
    target_link_options(mpcf${PREC} PRIVATE -static -static-libgcc -static-libstdc++)
  endif()
endforeach()

add_executable(test_fast tests/test_fast.cpp src/mpc.cpp src/mpc_fast.cpp)
target_compile_definitions(test_fast PRIVATE MPC_REAL=double)

# SIL test: C++ vs Python oracle vectors.
add_executable(test_oracle tests/test_oracle.cpp)
target_link_libraries(test_oracle mpc)

enable_testing()
add_test(NAME oracle_match COMMAND test_oracle)

cmake_minimum_required(VERSION 3.22)
project(sloreba C CXX)

set(RUBBERBAND ${CMAKE_CURRENT_SOURCE_DIR}/../../../../rubberband)
set(PATCH ${CMAKE_CURRENT_SOURCE_DIR}/../../../../tools/rubberband.patch)
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${PATCH})
execute_process(COMMAND ${CMAKE_COMMAND} -E compare_files ${PATCH} ${RUBBERBAND}/rubberband.patch
        RESULT_VARIABLE other OUTPUT_QUIET ERROR_QUIET)
if(other)
    message(FATAL_ERROR "Run: python android/tools/fetch_rubberband.py")
endif()

# Rubber Band as the computer uses it, in double precision, with its slowest parts replaced by fast.h.
# FAST is the sum of 1 (same bits), 2 (what comes after its decisions) and 4 (what comes before them); without it
# this is the original, which tools/stretch_test.py compares with.
add_library(rubberband STATIC ${RUBBERBAND}/single/RubberBandSingle.cpp)
target_include_directories(rubberband PUBLIC ${RUBBERBAND} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})
target_compile_definitions(rubberband PRIVATE ALREADY_CONFIGURED USE_BQRESAMPLER=1 NO_TIMING=1 NO_THREADING=1
        NO_THREAD_CHECKS=1 USE_BUILTIN_FFT=1 FAST=7)

add_library(sloreba SHARED jni.cpp engine.cpp effects.cpp stretch.cpp)
target_link_libraries(sloreba PRIVATE rubberband)
target_compile_options(sloreba PRIVATE -Wall -Wextra)

# Always fast, in test versions too: a slow build of this is what makes music stutter.
foreach(part rubberband sloreba)
    target_compile_features(${part} PRIVATE cxx_std_17)
    target_compile_options(${part} PRIVATE -O3 -fvisibility=hidden -ffunction-sections -fdata-sections)
endforeach()
target_link_options(sloreba PRIVATE -Wl,--gc-sections)

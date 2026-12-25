cmake_minimum_required(VERSION 3.22)
project(sloreba C CXX)

set(RUBBERBAND ${CMAKE_CURRENT_SOURCE_DIR}/../../../../rubberband)
if(NOT EXISTS ${RUBBERBAND}/single/RubberBandSingle.cpp)
    message(FATAL_ERROR "Run: python android/tools/fetch_rubberband.py")
endif()

# Rubber Band with KISS FFT and vector code for sines: measured on a phone, the lightest of its options.
# One of its files asks for a header by the name it has elsewhere.
file(WRITE ${CMAKE_CURRENT_BINARY_DIR}/shim/system/sysutils.h "#include \"common/sysutils.h\"\n")
add_library(rubberband STATIC
        ${RUBBERBAND}/single/RubberBandSingle.cpp
        ${RUBBERBAND}/src/common/VectorOpsComplex.cpp
        ${RUBBERBAND}/src/ext/kissfft/kiss_fft.c
        ${RUBBERBAND}/src/ext/kissfft/kiss_fftr.c)
target_include_directories(rubberband PUBLIC ${RUBBERBAND}
        PRIVATE ${RUBBERBAND}/src ${RUBBERBAND}/src/ext ${RUBBERBAND}/src/ext/kissfft ${CMAKE_CURRENT_BINARY_DIR}/shim)
target_compile_definitions(rubberband PRIVATE ALREADY_CONFIGURED USE_BQRESAMPLER=1 NO_TIMING=1 NO_THREADING=1
        NO_THREAD_CHECKS=1 USE_POMMIER_MATHFUN=1 HAVE_KISSFFT=1)

add_library(sloreba SHARED jni.cpp engine.cpp effects.cpp stretch.cpp)
target_link_libraries(sloreba PRIVATE rubberband)
target_compile_options(sloreba PRIVATE -Wall -Wextra)

# Always fast, in test versions too: a slow build of this is what makes music stutter.
foreach(part rubberband sloreba)
    target_compile_features(${part} PRIVATE cxx_std_17)
    target_compile_options(${part} PRIVATE -O3 -fvisibility=hidden -ffunction-sections -fdata-sections)
endforeach()
target_link_options(sloreba PRIVATE -Wl,--gc-sections)

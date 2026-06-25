cmake_minimum_required(VERSION 3.18 FATAL_ERROR)

project(TORCH_SPEL CXX C)

# USE_TEST is ON for test builds (-t, WITH_COVERAGE=ON) and OFF for release builds (-r)
if(DEFINED WITH_COVERAGE)
    option(USE_TEST "Build and run unit tests" ${WITH_COVERAGE})
else()
    option(USE_TEST "Build and run unit tests" ON)
endif()

set(LIBRARY_NAME cmmdc_hw)
set(CMAKE_CXX_VISIBILITY_PRESET default)
set(CMAKE_BUILD_WITH_INSTALL_RPATH False)
set(CMAKE_BUILD_TYPE "")

# SPEL root path - can be overridden with -DSPEL_ROOT=/path/to/spel
if(NOT DEFINED SPEL_ROOT)
    set(SPEL_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../..")
endif()

# NDC API path - can be overridden with -DNDC_API_PATH=/path/to/ndc-api
set(NDC_API_PATH "${CMAKE_CURRENT_SOURCE_DIR}/ndc-api" CACHE PATH "Path to NDC API directory")

add_library(${LIBRARY_NAME} SHARED
            ${CMAKE_CURRENT_SOURCE_DIR}/csrc/compute.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/cmmdc_hw_backend.cpp)

# Define SPEL_ROOT as a compile definition
target_compile_definitions(${LIBRARY_NAME} PRIVATE
    SPEL_ROOT="${SPEL_ROOT}"
)

target_include_directories(${LIBRARY_NAME} PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}
    "${CMAKE_CURRENT_SOURCE_DIR}/csrc"
    "${CMAKE_CURRENT_SOURCE_DIR}/../.."
    "${NDC_API_PATH}/include"
)

# Add NDC library directory to link search path
link_directories("${NDC_API_PATH}/build")

# Link NDC library and math library
target_link_libraries(${LIBRARY_NAME} PUBLIC
    m
    "${NDC_API_PATH}/build/libndc.so"
)

# Add rpath for NDC library
set_target_properties(${LIBRARY_NAME} PROPERTIES
    INSTALL_RPATH "${NDC_API_PATH}/build"
    BUILD_RPATH "${NDC_API_PATH}/build"
)

# Add kernels subdirectory
add_subdirectory(kernels)


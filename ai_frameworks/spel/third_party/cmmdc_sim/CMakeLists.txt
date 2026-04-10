cmake_minimum_required(VERSION 3.18 FATAL_ERROR)

project(TORCH_SPEL CXX C)

option(USE_TEST "Build and run unit tests" OFF)

set(LIBRARY_NAME cmmdc_sim)
set(CMAKE_CXX_VISIBILITY_PRESET default)

add_library(${LIBRARY_NAME} SHARED
            ${CMAKE_CURRENT_SOURCE_DIR}/csrc/device.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/csrc/memory.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/csrc/compute.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/cmmdc_sim_backend.cpp)

target_include_directories(${LIBRARY_NAME} PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}
    "${CMAKE_CURRENT_SOURCE_DIR}/csrc"
    "${CMAKE_CURRENT_SOURCE_DIR}/../.."
)

if(USE_TEST)
    enable_testing()

    # Use centralized gtest setup from repo root
    if(NOT TARGET gtest)
        include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/GTestTargets.cmake)
    endif()

    set(LIBRARY_TEST ndc_ut)

    file(GLOB_RECURSE TEST_FILES
        "${CMAKE_CURRENT_SOURCE_DIR}/tests/*.cpp"
    )

    add_executable(${LIBRARY_TEST} ${TEST_FILES})
    target_link_libraries(${LIBRARY_TEST}
        PRIVATE
        ${LIBRARY_NAME}
        gtest
        gtest_main
    )

    add_test(NAME ndc_ut_all COMMAND ${LIBRARY_TEST})
    add_custom_command(TARGET ${LIBRARY_TEST}
                POST_BUILD
                COMMAND ${CMAKE_CTEST_COMMAND} -C Release --output-on-failure --verbose)
endif()

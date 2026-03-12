cmake_minimum_required(VERSION 3.18 FATAL_ERROR)

project(TORCH_SPEL CXX C)


set(LIBRARY_NAME cmmdcsim)
set(LIBRARY_TEST ndc_ut)
set(CMAKE_CXX_VISIBILITY_PRESET default)
set(CMAKE_BUILD_TYPE "")

add_library(${LIBRARY_NAME} SHARED
            ${CMAKE_CURRENT_SOURCE_DIR}/csrc/device.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/csrc/memory.cpp)

target_include_directories(${LIBRARY_NAME} PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})

install(TARGETS ${LIBRARY_NAME}
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_LIBDIR}
)

enable_testing()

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

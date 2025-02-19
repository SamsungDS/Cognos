cmake_minimum_required(VERSION 3.7) 

include(FindPackageHandleStandardArgs)
project(testras) # Project name

add_executable(testras main.cpp config.json) 

find_path(nlohmann_INCLUDE_DIR NAMES "nlohmann/json.hpp")
if(NOT nlohmann_INCLUDE_DIR)
    message(FATAL_ERROR "error: Cannot find ${nlohmann_INCLUDE_DIR}/nlohmann/json.hpp")
endif()

find_package_handle_standard_args( nlohmann REQUIRED_VARS nlohmann_INCLUDE_DIR)

target_link_libraries(testras numa) # Link library to target

install(FILES config.json DESTINATION ${CMAKE_BINARY_DIR} )
install(FILES testras DESTINATION ${CMAKE_BINARY_DIR} )

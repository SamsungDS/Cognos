cmake_minimum_required(VERSION 3.18 FATAL_ERROR)
project(torch_spel_tests CXX C)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_EXTENSIONS OFF)

add_compile_options(-O0 -g --coverage)
add_link_options(--coverage)

# ── Find PyTorch ──────────────────────────────────────────────────────────
set(Torch_DIR ${PYTORCH_INSTALL_DIR}/share/cmake/Torch)
find_package(Torch REQUIRED)

# ── Acquire GTest via centralized setup ───────────────────────────────────
include(${TORCH_SPEL_ROOT}/cmake/GTestTargets.cmake)

# ── Import pre-built libtorch_spel.so ──────────────────────────────────
# TORCH_SPEL_LIB_DIR is passed by build.sh, pointing to the lib/
# directory produced by pip install (e.g. <repo>/torch_spel/lib/).
if(NOT DEFINED TORCH_SPEL_LIB_DIR)
    message(FATAL_ERROR "TORCH_SPEL_LIB_DIR must be set to the directory containing libtorch_spel.so")
endif()

add_library(torch_spel SHARED IMPORTED)
set_target_properties(torch_spel PROPERTIES
    IMPORTED_LOCATION "${TORCH_SPEL_LIB_DIR}/libtorch_spel.so"
)

# ── Test executable ───────────────────────────────────────────────────────
# These tests link against the pre-built library; only exported symbols
# (SPEL_EXPORT) are reachable.
set(TEST_SOURCES
    "${CMAKE_CURRENT_SOURCE_DIR}/test_spel_init.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/test_spel_registry.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/test_spel_functions.cpp"
)

add_executable(torch_spel_tests ${TEST_SOURCES})

target_link_libraries(torch_spel_tests PRIVATE
    torch_spel
    torch_cpu_library
    gtest
    gtest_main
)

# TORCH_SPEL_ROOT is the repo root, for #include <csrc/...> and
# #include <include/...> style paths.
target_include_directories(torch_spel_tests PRIVATE
    ${TORCH_SPEL_ROOT}
    ${CMAKE_CURRENT_SOURCE_DIR}
)

# ── Source-compiled tests (compile .cpp directly for non-exported code) ───
# The allocator classes are not exported from libtorch_spel.so, so we
# compile the source files directly into the test executable.
# TODO: remove any backend libs once SpelStream and SpelException are implemented
# We can use the mock backend once it is done to do the allocator tests
set(ALLOCATOR_RUNTIME_SOURCES
    ${TORCH_SPEL_ROOT}/csrc/runtime/SpelDeviceAllocator.cpp
    ${TORCH_SPEL_ROOT}/csrc/runtime/SpelFunctions.cpp
    ${TORCH_SPEL_ROOT}/csrc/runtime/SpelException.cpp
    ${TORCH_SPEL_ROOT}/csrc/SpelRegistry.cpp
    ${TORCH_SPEL_ROOT}/csrc/SpelBackendInit.cpp
)

# ── Import pre-built libopenreg.so ───────────────────────────────────────
add_library(torch_spel_test_runtime STATIC ${ALLOCATOR_RUNTIME_SOURCES})

target_link_libraries(torch_spel_test_runtime PUBLIC
    torch_cpu_library
)

target_include_directories(torch_spel_test_runtime PUBLIC
    ${TORCH_SPEL_ROOT}
    ${TORCH_SPEL_ROOT}/csrc
    ${TORCH_SPEL_ROOT}/third_party/openreg
)

add_executable(torch_spel_allocator_tests
    ${CMAKE_CURRENT_SOURCE_DIR}/test_spel_allocator.cpp
)

target_link_libraries(torch_spel_allocator_tests PRIVATE
    torch_spel_test_runtime
    gtest
    gtest_main
)

target_include_directories(torch_spel_allocator_tests PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}
)

# ── CTest registration ───────────────────────────────────────────────────
include(GoogleTest)
enable_testing()
gtest_discover_tests(torch_spel_tests)
gtest_discover_tests(torch_spel_allocator_tests)

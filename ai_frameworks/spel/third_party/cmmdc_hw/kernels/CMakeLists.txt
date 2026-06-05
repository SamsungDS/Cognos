cmake_minimum_required(VERSION 3.18)

# Set cross-compiler for ARM64
set(CMAKE_C_COMPILER aarch64-linux-gnu-gcc)
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)

# GEMM executable
add_executable(gemm_main gemm_fp32.c utils.c)

# Set C standard
set_property(TARGET gemm_main PROPERTY C_STANDARD 11)
set_property(TARGET gemm_main PROPERTY C_STANDARD_REQUIRED ON)

# Compiler flags matching the working example
target_compile_options(gemm_main PRIVATE
    -O3
    -mcpu=neoverse-v2
    -ffast-math
    -fopenmp
)

# Linker flags for static linking and stripping
target_link_options(gemm_main PRIVATE
    -static
    -s
)

# Link libraries (OpenMP and math)
target_link_libraries(gemm_main PRIVATE
    m
    -lgomp
)

# Install the executable
install(TARGETS gemm_main
    RUNTIME DESTINATION bin
)
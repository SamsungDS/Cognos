cmake_minimum_required(VERSION 3.18)

# Set cross-compiler for ARM64
set(CMAKE_C_COMPILER aarch64-linux-gnu-gcc)
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)

# Define kernel sources and their names
set(KERNEL_SOURCES
    "gemm_fp32.c"
    "mul_fp32.c"
    "div_fp32.c"
)

# Common compiler flags
set(COMMON_COMPILE_OPTIONS
    -O3
    -mcpu=neoverse-v2
    -ffast-math
    -fopenmp
)

# Common linker flags
set(COMMON_LINK_OPTIONS
    -static
    -s
)

# Common link libraries
set(COMMON_LINK_LIBRARIES
    m
    -lgomp
)

# Build each kernel executable
foreach(kernel_source ${KERNEL_SOURCES})
    # Extract kernel name from source file (remove .c extension)
    get_filename_component(kernel_name ${kernel_source} NAME_WE)
    # Replace _fp32 with _main for executable name
    string(REPLACE "_fp32" "_main" exec_name ${kernel_name})
    
    # Create executable
    add_executable(${exec_name} ${kernel_source} utils.c)
    
    # Set C standard
    set_property(TARGET ${exec_name} PROPERTY C_STANDARD 11)
    set_property(TARGET ${exec_name} PROPERTY C_STANDARD_REQUIRED ON)
    
    # Apply compiler flags
    target_compile_options(${exec_name} PRIVATE ${COMMON_COMPILE_OPTIONS})
    
    # Apply linker flags
    target_link_options(${exec_name} PRIVATE ${COMMON_LINK_OPTIONS})
    
    # Link libraries
    target_link_libraries(${exec_name} PRIVATE ${COMMON_LINK_LIBRARIES})
    
    # Install the executable beside libcmmdc_hw.so so the backend can locate it
    # at runtime via dladdr (see cmmdc_hw_backend.cpp).
    install(TARGETS ${exec_name}
        RUNTIME DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmmdc_kernels
    )
endforeach()
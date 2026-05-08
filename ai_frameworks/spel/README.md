# Samsung PyTorch Extension Library (SPEL)

## Description

SPEL is a framework for integrating new devices easily, without needing extensive knowledge of PyTorch internals and out-of-tree integration. Initial code based on Pytorch's Openreg extension, an example implementation of an out-of-tree backend. Initial commit taken from the v2.10.0 tag which is the latest as of 2/12/2026: https://github.com/pytorch/pytorch/tree/v2.10.0/test/cpp_extensions/open_registration_extension/torch_openreg

### Supported OS List

- Ubuntu 24.04

## Build

Clone this repo and install the dependencies using the dependency install script. Then use the build script to generate a release wheel or install directly to the system in editable mode.

```bash
sudo ./scripts/dependencies/install.sh

./scripts/build.sh -h

# Release wheel
./scripts/build.sh -r

# Or install directly to the venv set up by install.sh and run UTs
./scripts/build.sh -t
```
### Demo

Run the Qwen3-0.6B inference demo on a SPEL device. Model weights are downloaded automatically on first run if not already present.

```bash
# Run on the default SPEL device
./scripts/build.sh --demo

# Run on a specific named backend
./scripts/build.sh --demo spel_cmmdc_sim

# Build, run tests, run the demo
./scripts/build.sh --run-tests --demo spel_cmmdc_sim
```

### Install
To install the generated wheel or to try the SPEL backend manually, activate the venv first then install the wheel or make changes.
```bash
source /usr/local/svk/spel/venv/bin/activate
# If release was generated
pip install dist/*.whl
```

## Python API

When `torch_spel` is installed, it registers itself as a PyTorch autoload entry point. This means `torch.spel` is available immediately after `import torch` — no explicit `import torch_spel` required.

### Checking availability

```python
import torch

torch.spel.is_available()   # True if SPEL is installed
torch.spel.device_count()   # Total number of registered SPEL devices
torch.spel.current_device() # Index of the currently active SPEL device
```

### Querying registered backends

`get_backend_mapping()` returns a dict mapping every global device index to its backend name. `get_backend_name(index)` looks up a single index.

```python
import torch

# {device_index: backend_name} for all registered devices
mapping = torch.spel.get_backend_mapping()
print(mapping)
# {0: 'spel_cmmdc_sim'}

# Look up a single device
name = torch.spel.get_backend_name(0)
print(name)
# 'spel_cmmdc_sim'
```

### Selecting a device

```python
import torch

torch.spel.set_device(0)          # Set active device by index

# Or use the context manager for a temporary switch
with torch.spel.device(0):
    t = torch.zeros(4, device="spel")
```

## Implementing a SPEL Backend

To integrate a new device with SPEL, you must implement a backend that conforms to the `include/spel_backend_interface.h` specification. This section describes the required structure, CMake configuration, and registration process.

### Backend Interface Overview

The backend interface is defined in `include/spel_backend_interface.h`. A backend must implement:

1. **Device Operations** (`SpelDeviceOps`) - Device management functions
2. **Memory Operations** (`SpelMemoryOps`) - Memory allocation and data movement
3. **Compute Operations** (`SpelComputeOps`) - Optional tensor operations for acceleration

See `include/spel_backend_interface.h` for the complete interface specification.

### Required File Structure

A backend directory (e.g., `third_party/my_backend/`) should have the following structure:

```
third_party/my_backend/
├── CMakeLists.txt              # Build configuration (required)
├── my_backend.cpp              # Backend implementation with registration (required)
├── csrc/
│   ├── device.cpp              # Device operations (optional, can be in main file)
│   ├── memory.cpp              # Memory operations (optional, can be in main file)
│   └── compute.cpp             # Compute operations (optional)
└── include/                    # Backend-specific headers (optional)
    └── my_backend_internal.h
```

### Backend Implementation

The main backend file (e.g., `my_backend.cpp`) must:

1. Include the SPEL backend interface header
2. Implement all required operations
3. Define a `SpelBackendDescriptor` static variable
4. Export the backend using the `SPEL_EXPORT_BACKEND` macro

**Example Backend Implementation:**

```cpp
#include <include/spel_backend_interface.h>

// Initialization
static SpelStatus my_backend_init(void) {
    // Initialize your hardware/driver
    return SPEL_STATUS_SUCCESS;
}

// Device operations
static SpelStatus my_backend_device_count(int* count) {
    *count = /* number of devices */;
    return SPEL_STATUS_SUCCESS;
}

static SpelStatus my_backend_set_device(int device_index) {
    // Set current device
    return SPEL_STATUS_SUCCESS;
}

static SpelStatus my_backend_get_device(int* device_index) {
    *device_index = /* current device */;
    return SPEL_STATUS_SUCCESS;
}

static SpelStatus my_backend_get_device_properties(SpelDeviceProperties* prop) {
    // Fill in device properties
    std::strncpy(prop->name, "My Device", sizeof(prop->name) - 1);
    prop->total_memory = /* total memory in bytes */;
    prop->free_mem = /* free memory in bytes */;
    // ... fill other required fields
    return SPEL_STATUS_SUCCESS;
}

// Memory operations
static SpelStatus my_backend_malloc(void** ptr, size_t nbytes) {
    // Allocate device memory
    return SPEL_STATUS_SUCCESS;
}

static SpelStatus my_backend_free(void* ptr) {
    // Free device memory
    return SPEL_STATUS_SUCCESS;
}

static SpelStatus my_backend_memcpy(
    void* dst, const void* src, size_t nbytes, int direction) {
    // Copy data between host/device memory
    return SPEL_STATUS_SUCCESS;
}

static SpelStatus my_backend_memset(void* ptr, float value, int64_t count) {
    // Set memory to a float value
    return SPEL_STATUS_SUCCESS;
}

static SpelStatus my_backend_fill(
    void* ptr, size_t num_elems, const void* scalar_value, SpelDtype dtype) {
    // Fill memory with typed scalar value
    return SPEL_STATUS_SUCCESS;
}

// Backend descriptor
static SpelBackendDescriptor descriptor = {
    .backend_name = "spel_my_backend",
    .version = 1,
    .init = my_backend_init,
    .shutdown = nullptr,
    .device_ops = {
        .spel_device_count = my_backend_device_count,
        .spel_set_device = my_backend_set_device,
        .spel_get_device = my_backend_get_device,
        .spel_get_device_properties = my_backend_get_device_properties,
    },
    .memory_ops = {
        .spel_malloc = my_backend_malloc,
        .spel_free = my_backend_free,
        .spel_memcpy = my_backend_memcpy,
        .spel_memset = my_backend_memset,
        .spel_fill = my_backend_fill,
    },
    .compute_ops = {
        // Set to NULL or implement optional compute ops
        .matmul = nullptr,
        .add = nullptr,
        .mul = nullptr,
        .mm = nullptr,
        .mean = nullptr,
        .cat = nullptr,
        .div_ = nullptr,
    },
};

// Export the backend - MUST match the directory name
SPEL_EXPORT_BACKEND(my_backend)
```

### CMake Configuration

Each backend must have a `CMakeLists.txt` that builds a shared library. The library name **must match the directory name** for proper registration.

**Example CMakeLists.txt:**

```cmake
cmake_minimum_required(VERSION 3.18 FATAL_ERROR)

project(my_backend CXX C)

# Library name MUST match the directory name
set(LIBRARY_NAME my_backend)

# Set visibility to default so SPEL_EXPORT symbols are exported
set(CMAKE_CXX_VISIBILITY_PRESET default)

# Build the shared library
add_library(${LIBRARY_NAME} SHARED
    ${CMAKE_CURRENT_SOURCE_DIR}/csrc/device.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/csrc/memory.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/my_backend.cpp
)

# Include directories
target_include_directories(${LIBRARY_NAME} PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}
    "${CMAKE_CURRENT_SOURCE_DIR}/../.."
)

# Optional: Add tests
if(USE_TEST)
    enable_testing()
    if(NOT TARGET gtest)
        include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/GTestTargets.cmake)
    endif()

    file(GLOB_RECURSE TEST_FILES "${CMAKE_CURRENT_SOURCE_DIR}/tests/*.cpp")
    add_executable(${LIBRARY_NAME}_test ${TEST_FILES})
    target_link_libraries(${LIBRARY_NAME}_test PRIVATE ${LIBRARY_NAME} gtest gtest_main)
    add_test(NAME ${LIBRARY_NAME}_ut COMMAND ${LIBRARY_NAME}_test)
endif()
```

### Backend Registration

Backends are automatically discovered and registered by the SPEL framework:

1. **Discovery**: CMake scans `third_party/` for subdirectories containing `CMakeLists.txt`
2. **Build**: Each backend is built as a shared library with the same name as its directory
3. **Registration**: The `collect_all_backends()` function (auto-generated in `spel_generated_backend_init.cpp`) calls each backend's exported symbol
4. **Initialization**: `SpelRegistry` initializes all backends and builds a global device map

**Key Registration Requirements:**

- The backend directory name must match the library name in CMake
- The backend must export `spel_get_backend_<name>(void)` using `SPEL_EXPORT_BACKEND(name)`
- The `SPEL_EXPORT_BACKEND` macro name argument must match the directory name
- The backend's `SpelBackendDescriptor.backend_name` should be unique (e.g., `"spel_<name>"`)

### Mandatory vs Optional Operations

**Mandatory (must implement):**
- `spel_device_count` - Return number of devices
- `spel_set_device` - Set current device
- `spel_get_device` - Get current device
- `spel_get_device_properties` - Fill device properties struct
- `spel_malloc` - Allocate device memory
- `spel_free` - Free device memory
- `spel_memcpy` - Copy data between memory spaces
- `spel_memset` - Set memory to float value
- `spel_fill` - Fill memory with typed scalar

**Optional (can be NULL):**
- `init` - Backend initialization (called automatically)
- `shutdown` - Backend teardown
- All `compute_ops` - If NULL, framework falls back to CPU

### Naming Conventions

| Item | Convention | Example |
|------|------------|---------|
| Directory name | lowercase, underscores | `my_backend` |
| Library name | Must match directory | `my_backend` |
| Backend descriptor name | Unique identifier | `"spel_my_backend"` |
| Export macro argument | Must match directory | `SPEL_EXPORT_BACKEND(my_backend)` |
| Function symbols | `<backend>_function` | `my_backend_malloc` |

### Testing Your Backend

After adding your backend to `third_party/`, rebuild and test:

```bash
# Rebuild with new backend
./scripts/build.sh -r

# Run tests
./scripts/build.sh -t

# Verify backend registration
python -c "import torch_spel; torch_spel.initialize(); print(torch_spel.device_count())"
```

### Example Backends

See the following example implementations in this repository:

- `third_party/openreg/` - Reference implementation based on PyTorch's OpenReg
- `third_party/cmmdc_sim/` - CMMDC simulator backend demonstrating full implementation

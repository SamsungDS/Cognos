#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Pytorch Dtypes */
typedef enum {
  SPEL_DTYPE_FLOAT32 = 0,
  SPEL_DTYPE_FLOAT16 = 1,
  SPEL_DTYPE_BFLOAT16 = 2,
  SPEL_DTYPE_FLOAT64 = 3,
  SPEL_DTYPE_INT8 = 4,
  SPEL_DTYPE_INT16 = 5,
  SPEL_DTYPE_INT32 = 6,
  SPEL_DTYPE_INT64 = 7,
  SPEL_DTYPE_UINT8 = 8,
  SPEL_DTYPE_BOOL = 9,
} SpelDtype;

/* Potential error codes */
typedef enum {
  SPEL_STATUS_SUCCESS = 0,
  SPEL_STATUS_FAILURE = 1,
  SPEL_STATUS_NOT_IMPLEMENTED = 2,
  SPEL_STATUS_OUT_OF_MEMORY = 3,
  SPEL_STATUS_DEVICE_ERROR = 4,
} SpelStatus;

typedef enum {
  SPEL_MEMCPY_H2D,
  SPEL_MEMCPY_D2H,
  SPEL_MEMCPY_D2D
} SpelMemcpyKind;

// Reference:
// https://docs.nvidia.com/cuda/cuda-runtime-api/structcudaDeviceProp.html
/* Mandatory for backends to implement */
typedef struct {
  // Device name
  char name[256];

  // Memory
  size_t total_memory; // in bytes
  size_t free_mem; // in bytes

  // Compute
  int multiprocessor_count; // num of compute units
  int max_threads_per_multiprocessor;
  int max_threads_per_block; // thread limit for a block
  int warp_size; // SIMD size

  // Register file
  int regs_per_multiprocessor; // registers per compute unit
  int regs_per_block; // max registers per block

  // Topology
  bool is_integrated; // true if shared memory with host
  int numa_node;

  int clock_rate;

  // For inductor
  int max_blocks_per_mp; // Used to calculate occupancy to decide where kernel
                         // launch occurs

  // ... May require more fields in the future
} SpelDeviceProperties;

/**
 * @brief Device management operations for PyTorch integration.
 *
 * These operations are mandatory for all SPEL backends to implement. They
 * provide the fundamental device management primitives that PyTorch requires
 * for device discovery, context management, and device introspection.
 *
 * @note PyTorch uses these operations for:
 *       - Device enumeration (torch.device_count())
 *       - Context switching (torch.set_device())
 *       - Current device tracking (torch.current_device())
 *       - Device information queries (torch.cuda.get_device_properties())
 */
typedef struct {
  /**
   * @brief Returns the number of devices available.
   *
   * Queries the backend for the total number of devices present in the system.
   * This is called during PyTorch initialization to determine the device range.
   *
   * @param[out] count Pointer to receive the device count. Must be non-NULL.
   *                   On success, *count is set to the number of available
   * devices. A return value of 0 indicates no devices are available.
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Query succeeded
   *         - SPEL_STATUS_FAILURE: Error querying device count
   *
   * @note PyTorch calls this during backend initialization to:
   *       - Determine valid device indices (0 to count-1)
   *       - Populate device iteration ranges
   *       - Validate device index arguments in other operations
   *
   * @example
   *   int count;
   *   backend->device_ops.spel_device_count(&count);
   *   // PyTorch will now know it can use devices 0 through count-1
   */
  SpelStatus (*spel_device_count)(int* count);

  /**
   * @brief Sets the current device for subsequent operations.
   *
   * Establishes the active device context for all following memory and compute
   * operations. This is a thread-local setting that affects malloc, memcpy,
   * and kernel launches until changed.
   *
   * @param[in] device_index Index of the device to make current. Must be in
   *                         the range [0, device_count - 1].
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Device context switched successfully
   *         - SPEL_STATUS_FAILURE: Invalid device_index or context switch error
   *         - SPEL_STATUS_DEVICE_ERROR: Device is unavailable or in error state
   *
   * @note PyTorch calls this operation when:
   *       - User calls torch.set_device(index)
   *       - A tensor is moved to a different device (.to(device))
   *       - Entering a torch.device() context manager
   *
   * @warning All subsequent operations (malloc, memcpy, kernel launch) will
   *          target this device until spel_set_device is called again.
   *          Currently, thread-local state must be maintained by the backend.
   */
  SpelStatus (*spel_set_device)(int device_index);

  /**
   * @brief Queries the currently active device index.
   *
   * Returns the index of the device that is currently selected for operations
   * in the calling thread.
   *
   * @param[out] device_index Pointer to receive the current device index.
   *                          Must be non-NULL. On success, *device_index
   *                          contains the index of the current device.
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Query succeeded
   *         - SPEL_STATUS_FAILURE: Error querying current device
   *
   * @note PyTorch calls this when:
   *       - User queries torch.current_device()
   *       - Creating a tensor without explicit device specification
   *       - Querying tensor.device property
   *
   * @warning Must return the thread-local device context set by
   * spel_set_device. Each thread maintains its own current device state.
   */
  SpelStatus (*spel_get_device)(int* device_index);

  /**
   * @brief Retrieves detailed properties of the current device.
   *
   * Populates a SpelDeviceProperties structure with hardware capabilities and
   * resource information for the currently selected device.
   *
   * @param[out] prop Pointer to a SpelDeviceProperties structure to be filled.
   *                  Must be non-NULL. The backend writes device properties
   *                  to this structure.
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Properties retrieved successfully
   *         - SPEL_STATUS_FAILURE: Error querying device properties
   *         - SPEL_STATUS_DEVICE_ERROR: Current device is unavailable
   *
   * @note PyTorch uses device properties for:
   *       - Kernel occupancy calculations and launch configuration
   *       - Inductor compiler decisions (block sizes, thread counts)
   *       - Memory allocation strategy selection
   *       - Displaying device info in torch.cuda.get_device_properties()
   *       - Determining supported features (FP16, BF16, etc.)
   *       - Still in discussion if we are using the inductor for torch.compile,
   *          will update when it is decided
   *
   * @warning The SpelDeviceProperties structure is queried by PyTorch's
   *          Inductor compiler to make optimization decisions. Accurate
   *          values for multiprocessor_count, max_threads_per_block, and
   *          warp_size are critical for performance.
   */
  SpelStatus (*spel_get_device_properties)(SpelDeviceProperties* prop);
} SpelDeviceOps;

/**
 * @brief Memory operations for device memory management.
 *
 * These operations are mandatory for all SPEL backends to implement. They
 * provide the fundamental memory management primitives required for tensor
 * allocation, deallocation, and data movement.
 */
typedef struct {
  /**
   * @brief Allocates memory on the device.
   *
   * Allocates nbytes bytes of device memory and returns a pointer
   * to the allocated memory. The allocated memory is uninitialized.
   *
   * @param[out] ptr Pointer to receive the device memory address. Must be
   *                 non-NULL. On success, *ptr is set to the allocated memory.
   *                 On failure, *ptr should be set to NULL.
   * @param[in] nbytes Number of bytes to allocate.
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Allocation succeeded
   *         - SPEL_STATUS_OUT_OF_MEMORY: Insufficient device memory
   *         - SPEL_STATUS_FAILURE: Other allocation error
   *
   * @note The returned pointer must be accessible from the currently
   *       selected device (as set by spel_set_device).
   */
  SpelStatus (*spel_malloc)(void** ptr, size_t nbytes);

  /**
   * @brief Frees memory previously allocated on the device.
   *
   * Deallocates memory that was previously allocated with spel_malloc.
   * After this call, the pointer must not be used.
   *
   * @param[in] ptr Pointer to device memory to free. If NULL, the function
   *                returns immediately without error.
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Free succeeded
   *         - SPEL_STATUS_FAILURE: Error freeing memory (e.g., invalid pointer)
   *
   * @note The pointer must have been allocated on the currently selected
   *       device. Behavior is undefined if ptr was not allocated via
   *       spel_malloc or has already been freed.
   */
  SpelStatus (*spel_free)(void* ptr);

  /**
   * @brief Copies memory between host and device.
   *
   * Copies nbytes bytes of data from source to destination. Copy direction
   * based on direction parameter
   *
   * @param[out] dst Destination pointer for the copy operation.
   * @param[in] src Source pointer for the copy operation.
   * @param[in] nbytes Number of bytes to copy. Must be greater than 0.
   * @param[in] direction Direction of the copy operation. Common values:
   *                      - 0: Host to Device (H2D)
   *                      - 1: Device to Host (D2H)
   *                      - 2: Device to Device (D2D)
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Copy succeeded
   *         - SPEL_STATUS_FAILURE: Copy error (e.g., invalid pointers)
   *         - SPEL_STATUS_NOT_IMPLEMENTED: Direction not supported
   *
   */
  SpelStatus (*spel_memcpy)(
      void* dst,
      const void* src,
      size_t nbytes,
      SpelMemcpyKind direction);

  /**
   * @brief Fills device memory with a floating-point value.
   *
   * Writes the given float value to count consecutive float elements
   * starting at ptr. This is optimized for 32-bit floating-point values
   * and is typically used for zero-initialization or simple fills.
   *
   * @param[in] ptr Pointer to device memory to fill. Must be non-NULL.
   * @param[in] value The float value to write to each element.
   * @param[in] count Number of float elements to write. The total number
   *                  of bytes written is count * sizeof(float).
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Fill succeeded
   *         - SPEL_STATUS_FAILURE: Fill error (e.g., invalid pointer)
   *
   * @note This operation is specifically for float (32-bit) values.
   *       For other dtypes, use spel_fill instead. This is commonly
   *       used for zero-initialization (value = 0.0f).
   */
  SpelStatus (*spel_memset)(void* ptr, float value, int64_t count);

  /**
   * @brief Fills device memory with a typed scalar value.
   *
   * Writes the scalar value to num_elems elements of the specified dtype
   * starting at ptr. This operation supports various dtypes and is
   * used when spel_memset is insufficient (e.g., for int16, bfloat16, etc.).
   *
   * @param[in] ptr Pointer to device memory to fill. Must be non-NULL.
   * @param[in] num_elems Number of elements to fill, not bytes.
   * @param[in] scalar_value Host-side pointer to a single scalar value of
   *                         the specified dtype. The backend reads this
   *                         value and replicates it to all elements.
   * @param[in] dtype The data type of the elements being filled. Determines
   *                  the size and interpretation of scalar_value.
   *
   * @return SpelStatus
   *         - SPEL_STATUS_SUCCESS: Fill succeeded
   *         - SPEL_STATUS_FAILURE: Fill error (e.g., invalid pointer)
   *
   * @note scalar_value must point to memory on the host containing a
   *       single value of the specified dtype. For example, if dtype is
   *       SPEL_DTYPE_FLOAT32, scalar_value should point to a float.
   *       If dtype is SPEL_DTYPE_INT64, scalar_value should point to
   *       an int64_t.
   */
  SpelStatus (*spel_fill)(
      void* ptr,
      size_t num_elems,
      const void* scalar_value,
      SpelDtype dtype);
} SpelMemoryOps;

/* Tensor descriptor which contains ptr and metadata from tensor */
typedef struct {
  void* data; /* device pointer to raw data          */
  SpelDtype dtype;
  int64_t ndim; /* number of tensor dimensions         */
  const int64_t* shape; /* array of length ndim                */
  const int64_t* strides; /* array of length ndim (element-based)*/
  size_t storage_offset; /* in elements                         */
  size_t nbytes; /* total storage size in bytes         */
  int is_contiguous; /* 1 if tensor is contiguous, 0 otherwise */
} SpelTensorDesc;

/**
 * List of ops that can be implemented by a backend. If a backend does not
 * implement an op, make the function pointer NULL. The framework will check
 * this and fallback to CPU for any NULL ops. Functionally, no ops need to be
 * implemented but the device should implement ops that are critical to
 * performance.
 */
typedef struct {
  /* GEMM */
  SpelStatus (*matmul)(
      const SpelTensorDesc* a,
      const SpelTensorDesc* b,
      SpelTensorDesc* out);
  /* Elementwise */
  SpelStatus (*add)(
      const SpelTensorDesc* a,
      const SpelTensorDesc* b,
      SpelTensorDesc* out);
  SpelStatus (*mul)(
      const SpelTensorDesc* a,
      const SpelTensorDesc* b,
      SpelTensorDesc* out);
  /* Linear algebra */
  SpelStatus (*mm)(
      const SpelTensorDesc* a,
      const SpelTensorDesc* b,
      SpelTensorDesc* out);
  /* Reduction */
  SpelStatus (*mean)(
      const SpelTensorDesc* input,
      const int64_t* dims,
      int64_t ndims,
      int keepdim,
      SpelTensorDesc* out);
  /* Concatentation */
  SpelStatus (*cat)(
      const SpelTensorDesc* const* inputs,
      int64_t num_inputs,
      int64_t dim,
      SpelTensorDesc* out);
  /* In-place ops */
  SpelStatus (*div_)(SpelTensorDesc* self, const SpelTensorDesc* other);
} SpelComputeOps;

/* Deferred device-timing contract. Pure C, no torch headers.
 *
 * Optional: a backend either implements ALL fields or leaves the whole struct
 * zero/NULL. All-NULL => the framework uses host-clock degraded mode for this
 * backend. A PARTIALLY filled struct is rejected at registration (treated like
 * a missing mandatory API).
 *
 * Timing uses CUDA-event semantics: an event marks a position in the device's
 * execution order, and elapsed time is resolved later against timestamps the
 * device itself wrote at kernel-body boundaries.
 *
 * NOTE: there is intentionally no synchronize op here. A synchronize() API
 * should be added once we have backends that support async execution, we should
 * add that information as part of the design document before integrating fully
 */
typedef struct {
  /* 0 => framework uses host-clock degraded mode for this local device. */
  int (*prof_supported)(int local_device);

  /* Toggled at profiler session start/stop so backends only pay
   * stamping/collection cost while profiling is active. */
  void (*prof_set_enabled)(int local_device, int enabled);

  /* Allocate/free an opaque event handle for the given local device. */
  void* (*event_create)(int local_device);
  void (*event_destroy)(void* ev);

  /* Mark a position in the device's execution order. Conceptually stamped by
   * the DEVICE when execution reaches it. MUST be cheap and non-blocking. */
  void (*event_record)(void* ev, int local_device);

  /* Device-clock ns between the device's observation of the two markers;
   * body-only for bracketed kernels. Returns 0 for host-only spans (no device
   * work between markers). Negative return = error (e.g. dropped ring records).
   * Both events must be on the same device. MAY block (readback/sync). */
  int64_t (*event_elapsed_ns)(const void* start, const void* end);
} SpelProfilerOps;

/* Mandatory for backends to implement */
typedef struct {
  const char* backend_name;
  int version; /* For future compatibility */

  /* Initialize the backend if needed */
  SpelStatus (*init)(void);
  /* Teardown if needed */
  SpelStatus (*shutdown)(void);

  SpelDeviceOps device_ops;
  SpelMemoryOps memory_ops;
  SpelComputeOps compute_ops;
  // TODO: Add stream

  SpelProfilerOps profiler_ops;
} SpelBackendDescriptor;

#define SPEL_EXPORT __attribute__((visibility("default")))

#ifdef __cplusplus
#define SPEL_EXPORT_BACKEND(name)                                        \
  extern "C" SPEL_EXPORT SpelBackendDescriptor* spel_get_backend_##name( \
      void) {                                                            \
    return &descriptor;                                                  \
  }
#else
#define SPEL_EXPORT_BACKEND(name)                                    \
  SPEL_EXPORT SpelBackendDescriptor* spel_get_backend_##name(void) { \
    return &descriptor;                                              \
  }
#endif

#ifdef __cplusplus
}
#endif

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

/* Mandatory for backends to implement */
typedef struct {
  // Num devices available
  SpelStatus (*spel_device_count)(int* count);
  // Set the current device
  SpelStatus (*spel_set_device)(int device_index);
  // Get the current device
  SpelStatus (*spel_get_device)(int* device_index);
  // Get the device properties
  SpelStatus (*spel_get_device_properties)(SpelDeviceProperties* prop);
} SpelDeviceOps;

/* Mandatory for backends to implement */
typedef struct {
  // Allocate nbytes on the given device and return the pointer to device memory
  SpelStatus (*spel_malloc)(void** ptr, size_t nbytes);
  // Free the memory on device_index
  SpelStatus (*spel_free)(void* ptr);
  // Copy nbytes from src to dst; direction can be an enum for d2d, h2d, d2h
  SpelStatus (*spel_memcpy)(
      void* dst,
      const void* src,
      size_t nbytes,
      SpelMemcpyKind direction);
  // Fills count*sizeof(float) bytes with value at memory pointed to by ptr
  // This only supports 32 bit dtype, use fill for any value that is not 0
  SpelStatus (*spel_memset)(void* ptr, float value, int64_t count);
  // Fill num_elems*SpelDtype with scalar_value at memory pointed to by ptr
  // To support memsetting different dtypes, backends must implement this for
  // their hardware. scalar_value is a host-side pointer to a single element of
  // SpelDtype.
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

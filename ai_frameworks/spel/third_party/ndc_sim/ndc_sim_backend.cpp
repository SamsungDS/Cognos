/* NDC simulator backend implementation for SPEL framework
 * This file wraps the existing ndc functions to implement
 * the SpelBackendDescriptor interface.
 */

#include <include/ndc.h>
#include <include/spel_backend_interface.h>
#include "logging.h"

#include <cstring>

/* Logging state - initialized from environment variable */
int ndc_sim_verbose = -1;

/* Initialization */
static SpelStatus ndc_sim_init(void) {
  ndc_sim_log_init();
  NDC_SIM_LOG_FUNC();
  NDCresult err = ndcInitPlatform();
  return (err == NDC_SUCCESS) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

/* Device operations implementation */
static SpelStatus ndc_sim_device_count(int* count) {
  NDC_SIM_LOG_FUNC();
  int ndc_count = 0;
  if (NDCresult err = ndcGetDeviceCount(&ndc_count); err == NDC_SUCCESS) {
    NDC_SIM_LOG("Got device_count=%d", ndc_count);
    *count = ndc_count;
    return SPEL_STATUS_SUCCESS;
  }
  return SPEL_STATUS_FAILURE;
}

static SpelStatus ndc_sim_set_device(int device_index) {
  NDC_SIM_LOG("device_index=%d", device_index);
  NDCresult err = ndcSetCurrentDevice(device_index);
  return (err == NDC_SUCCESS) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus ndc_sim_get_device(int* device_index) {
  if (!device_index) {
    return SPEL_STATUS_FAILURE;
  }
  *device_index = ndcGetCurrentDevice();
  NDC_SIM_LOG("device_index=%d", *device_index);
  return SPEL_STATUS_SUCCESS;
}

static SpelStatus ndc_sim_get_device_properties(SpelDeviceProperties* prop) {
  NDC_SIM_LOG_FUNC();
  if (!prop) {
    return SPEL_STATUS_FAILURE;
  }

  // Fill in properties for NDC simulator
  std::strncpy(prop->name, "NDC Simulator", sizeof(prop->name) - 1);
  prop->name[sizeof(prop->name) - 1] = '\0';

  // Memory - use system memory info via ndcMemGetInfo
  uint64_t total = 0;
  uint64_t free = 0;
  NDCresult err = ndcMemGetInfo(&total, &free);
  if (err == NDC_SUCCESS) {
    prop->total_memory = static_cast<size_t>(total);
    prop->free_mem = static_cast<size_t>(free);
  } else {
    // Default values if ndcMemGetInfo is not implemented
    prop->total_memory = 16ULL * 1024 * 1024 * 1024; // 16GB default
    prop->free_mem = prop->total_memory;
  }

  // Compute - simulator-based values
  prop->multiprocessor_count = 1;
  prop->max_threads_per_multiprocessor = 256;
  prop->max_threads_per_block = 256;
  prop->warp_size = 1;

  // Register file
  prop->regs_per_multiprocessor = 65536;
  prop->regs_per_block = 65536;

  // Topology - simulator uses host memory (integrated)
  prop->is_integrated = true;
  prop->numa_node = 0;

  prop->clock_rate = 2400000; // 2.4 GHz default

  // For inductor
  prop->max_blocks_per_mp = 1024;

  return SPEL_STATUS_SUCCESS;
}

/* Memory operations implementation */
static SpelStatus ndc_sim_malloc(void** ptr, size_t nbytes) {
  NDC_SIM_LOG("nbytes=%zu", nbytes);
  NDCresult err = ndcMemAlloc(ptr, nbytes);
  return (err == NDC_SUCCESS) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus ndc_sim_free(void* ptr) {
  NDC_SIM_LOG("ptr=%p", ptr);
  NDCresult err = ndcMemFree(ptr);
  return (err == NDC_SUCCESS) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus ndc_sim_memcpy(
    void* dst,
    const void* src,
    size_t nbytes,
    SpelMemcpyKind direction) {
  NDC_SIM_LOG(
      "dst=%p, src=%p, nbytes=%zu, direction=%d", dst, src, nbytes, direction);
  // For the simulator, we use standard memcpy since memory is host-accessible
  (void)direction; // Direction is not used for host memory
  std::memcpy(dst, src, nbytes);
  return SPEL_STATUS_SUCCESS;
}

static SpelStatus ndc_sim_memset(void* ptr, float value, int64_t count) {
  NDC_SIM_LOG("ptr=%p, value=%f, count=%ld", ptr, value, (long)count);
  // For the simulator, use standard memset for byte-level operations
  // Note: This only supports 32-bit float values as per the interface spec
  std::memset(ptr, static_cast<int>(value), static_cast<size_t>(count));
  return SPEL_STATUS_SUCCESS;
}

static SpelStatus ndc_sim_fill(
    void* ptr,
    size_t num_elems,
    const void* scalar_value,
    SpelDtype dtype) {
  NDC_SIM_LOG("ptr=%p, num_elems=%zu, dtype=%d", ptr, num_elems, dtype);
  // Fill memory with scalar value based on dtype
  // For the simulator, we can directly write to host memory
  switch (dtype) {
    case SPEL_DTYPE_FLOAT32: {
      float* dst = static_cast<float*>(ptr);
      const float* val = static_cast<const float*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_FLOAT16: {
      uint16_t* dst = static_cast<uint16_t*>(ptr);
      const uint16_t* val = static_cast<const uint16_t*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_BFLOAT16: {
      uint16_t* dst = static_cast<uint16_t*>(ptr);
      const uint16_t* val = static_cast<const uint16_t*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_FLOAT64: {
      double* dst = static_cast<double*>(ptr);
      const double* val = static_cast<const double*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_INT8: {
      int8_t* dst = static_cast<int8_t*>(ptr);
      const int8_t* val = static_cast<const int8_t*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_INT16: {
      int16_t* dst = static_cast<int16_t*>(ptr);
      const int16_t* val = static_cast<const int16_t*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_INT32: {
      int32_t* dst = static_cast<int32_t*>(ptr);
      const int32_t* val = static_cast<const int32_t*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_INT64: {
      int64_t* dst = static_cast<int64_t*>(ptr);
      const int64_t* val = static_cast<const int64_t*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_UINT8: {
      uint8_t* dst = static_cast<uint8_t*>(ptr);
      const uint8_t* val = static_cast<const uint8_t*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    case SPEL_DTYPE_BOOL: {
      bool* dst = static_cast<bool*>(ptr);
      const bool* val = static_cast<const bool*>(scalar_value);
      for (size_t i = 0; i < num_elems; i++) {
        dst[i] = *val;
      }
      break;
    }
    default:
      return SPEL_STATUS_FAILURE;
  }
  return SPEL_STATUS_SUCCESS;
}

/* Compute operations - all NOT IMPLEMENTED for ndc_sim (fallback to CPU) */
static SpelStatus ndc_sim_matmul(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  NDC_SIM_LOG_FUNC();
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus ndc_sim_add(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  NDC_SIM_LOG_FUNC();
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus ndc_sim_mul(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  NDC_SIM_LOG_FUNC();
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

extern SpelStatus ndc_sim_mm(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out);

static SpelStatus ndc_sim_mean(
    const SpelTensorDesc* input,
    const int64_t* dims,
    int64_t ndims,
    int keepdim,
    SpelTensorDesc* out) {
  NDC_SIM_LOG_FUNC();
  (void)input;
  (void)dims;
  (void)ndims;
  (void)keepdim;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus ndc_sim_cat(
    const SpelTensorDesc* const* inputs,
    int64_t num_inputs,
    int64_t dim,
    SpelTensorDesc* out) {
  NDC_SIM_LOG_FUNC();
  (void)inputs;
  (void)num_inputs;
  (void)dim;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus ndc_sim_div_(
    SpelTensorDesc* self,
    const SpelTensorDesc* other) {
  NDC_SIM_LOG_FUNC();
  (void)self;
  (void)other;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

/* Backend descriptor */
static SpelBackendDescriptor descriptor = {
    .backend_name = "spel_ndc_sim",
    .version = 1,

    .init = ndc_sim_init,
    .shutdown = nullptr, // No shutdown needed

    .device_ops =
        {
            .spel_device_count = ndc_sim_device_count,
            .spel_set_device = ndc_sim_set_device,
            .spel_get_device = ndc_sim_get_device,
            .spel_get_device_properties = ndc_sim_get_device_properties,
        },

    .memory_ops =
        {
            .spel_malloc = ndc_sim_malloc,
            .spel_free = ndc_sim_free,
            .spel_memcpy = ndc_sim_memcpy,
            .spel_memset = ndc_sim_memset,
            .spel_fill = ndc_sim_fill,
        },

    .compute_ops =
        {
            .matmul = ndc_sim_matmul,
            .add = ndc_sim_add,
            .mul = ndc_sim_mul,
            .mm = ndc_sim_mm,
            .mean = ndc_sim_mean,
            .cat = ndc_sim_cat,
            .div_ = ndc_sim_div_,
        },
};

/* Backend descriptor getter - called by generated registration code
 * Must be the same name as the backend directory name
 */
SPEL_EXPORT_BACKEND(ndc_sim)

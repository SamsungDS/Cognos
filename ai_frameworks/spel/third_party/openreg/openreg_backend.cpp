/* Openreg backend implementation for SPEL framework
 * This file wraps the existing openreg functions to implement
 * the SpelBackendDescriptor interface.
 */

#include <include/openreg.h>
#include <include/spel_backend_interface.h>

#include <cstring>

/* Device operations implementation */
static SpelStatus openreg_device_count(int* count) {
  orError_t err = orGetDeviceCount(count);
  return (err == orSuccess) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus openreg_set_device(int device_index) {
  orError_t err = orSetDevice(device_index);
  return (err == orSuccess) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus openreg_get_device(int* device_index) {
  orError_t err = orGetDevice(device_index);
  return (err == orSuccess) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus openreg_get_device_properties(SpelDeviceProperties* prop) {
  if (!prop) {
    return SPEL_STATUS_FAILURE;
  }

  // Fill in properties for openreg (CPU-based reference implementation)
  std::strncpy(prop->name, "Openreg CPU", sizeof(prop->name) - 1);
  prop->name[sizeof(prop->name) - 1] = '\0';

  // Memory - use system memory info
  prop->total_memory = 16ULL * 1024 * 1024 * 1024; // 16GB default
  prop->free_mem = prop->total_memory;

  // Compute - CPU-based values
  prop->multiprocessor_count = 1;
  prop->max_threads_per_multiprocessor = 256;
  prop->max_threads_per_block = 256;
  prop->warp_size = 1;

  // Register file
  prop->regs_per_multiprocessor = 65536;
  prop->regs_per_block = 65536;

  // Topology
  prop->is_integrated = true;
  prop->numa_node = 0;

  prop->clock_rate = 2400000; // 2.4 GHz

  // For inductor
  prop->max_blocks_per_mp = 1024;

  return SPEL_STATUS_SUCCESS;
}

/* Memory operations implementation */
static SpelStatus openreg_malloc(void** ptr, size_t nbytes) {
  orError_t err = orMalloc(ptr, nbytes);
  return (err == orSuccess) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus openreg_free(void* ptr) {
  orError_t err = orFree(ptr);
  return (err == orSuccess) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus openreg_memcpy(
    void* dst,
    const void* src,
    size_t nbytes,
    SpelMemcpyKind direction) {
  // SpelMemcpyKind and orMemcpyKind have different underlying values, so we
  // must translate explicitly rather than casting.
  orMemcpyKind kind;
  switch (direction) {
    case SPEL_MEMCPY_H2D:
      kind = orMemcpyHostToDevice;
      break;
    case SPEL_MEMCPY_D2H:
      kind = orMemcpyDeviceToHost;
      break;
    case SPEL_MEMCPY_D2D:
      kind = orMemcpyDeviceToDevice;
      break;
    default:
      return SPEL_STATUS_FAILURE;
  }
  orError_t err = orMemcpy(dst, src, nbytes, kind);
  return (err == orSuccess) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus openreg_memset(void* ptr, float value, int64_t count) {
  // Openreg doesn't have a direct memset, so we use memcpy with a filled buffer
  // This is a simple implementation - for production, a proper memset should be
  // added
  (void)ptr;
  (void)value;
  (void)count;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus openreg_fill(
    void* ptr,
    size_t num_elems,
    const void* scalar_value,
    SpelDtype dtype) {
  // Openreg doesn't have a fill operation
  (void)ptr;
  (void)num_elems;
  (void)scalar_value;
  (void)dtype;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

/* Compute operations - all NULL for openreg (fallback to CPU) */
static SpelStatus openreg_matmul(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus openreg_add(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus openreg_mul(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus openreg_mm(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus openreg_mean(
    const SpelTensorDesc* input,
    const int64_t* dims,
    int64_t ndims,
    int keepdim,
    SpelTensorDesc* out) {
  (void)input;
  (void)dims;
  (void)ndims;
  (void)keepdim;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus openreg_cat(
    const SpelTensorDesc* const* inputs,
    int64_t num_inputs,
    int64_t dim,
    SpelTensorDesc* out) {
  (void)inputs;
  (void)num_inputs;
  (void)dim;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus openreg_div_(
    SpelTensorDesc* self,
    const SpelTensorDesc* other) {
  (void)self;
  (void)other;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

/* Backend descriptor */
static SpelBackendDescriptor descriptor = {
    .backend_name = "spel_openreg",
    .version = 1,

    .init = nullptr, // No initialization needed
    .shutdown = nullptr, // No shutdown needed

    .device_ops =
        {
            .spel_device_count = openreg_device_count,
            .spel_set_device = openreg_set_device,
            .spel_get_device = openreg_get_device,
            .spel_get_device_properties = openreg_get_device_properties,
        },

    .memory_ops =
        {
            .spel_malloc = openreg_malloc,
            .spel_free = openreg_free,
            .spel_memcpy = openreg_memcpy,
            .spel_memset = openreg_memset,
            .spel_fill = openreg_fill,
        },

    .compute_ops =
        {
            .matmul = openreg_matmul,
            .add = openreg_add,
            .mul = openreg_mul,
            .mm = openreg_mm,
            .mean = openreg_mean,
            .cat = openreg_cat,
            .div_ = openreg_div_,
        },
};

/* Backend descriptor getter - called by generated registration code
 * Must be the same name as the backend directory name
 */
SPEL_EXPORT_BACKEND(openreg)

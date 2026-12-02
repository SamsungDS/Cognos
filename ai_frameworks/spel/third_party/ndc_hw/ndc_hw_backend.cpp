/* NDC hardware backend implementation for SPEL framework
 * This file wraps the existing ndc functions to implement
 * the SpelBackendDescriptor interface.
 */

#include <include/spel_backend_interface.h>
extern "C" {
#include <log.h>
}
#include <ndc.h>
#include "csrc/profiler.h"

#include <dirent.h>
#include <dlfcn.h>
#include <sys/stat.h>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <thread>

/* Logging state - initialized from environment variable */
int ndc_hw_verbose = -1;

// Forward declarations for functions defined in compute.cpp
extern SpelStatus ndc_hw_mm(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out);

extern SpelStatus ndc_hw_mul(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out);

extern SpelStatus ndc_hw_div_(
    SpelTensorDesc* self,
    const SpelTensorDesc* other);

// Current device index (thread_local for thread safety)
static thread_local int NDC_CUR_DEVICE = -1;

// Global NDC context, module, and function (initialized once)
NDCdevice g_dev;
NDCcontext g_ctx;
// Store separate module handles for each kernel to avoid conflicts
std::map<std::string, NDCmodule> g_kernel_modules;
std::map<std::string, NDCfunction> g_kernel_functions;
bool g_ndc_initialized = false;

/* Helper function to check if a file ends with a suffix */
static bool ends_with(const std::string& str, const std::string& suffix) {
  if (suffix.length() > str.length()) {
    return false;
  }
  return str.compare(str.length() - suffix.length(), suffix.length(), suffix) ==
      0;
}

/* Resolve the kernels directory relative to this shared library's location.
 * The kernel binaries are installed beside libndc_hw.so in a ndc_kernels/
 * subdirectory, so the lookup is relocatable and survives pip install. */
static std::string resolve_kernels_dir() {
  Dl_info info;
  // Use the address of this function to identify the containing .so.
  if (dladdr(reinterpret_cast<void*>(&resolve_kernels_dir), &info) == 0 ||
      info.dli_fname == nullptr) {
    ndcDebug("dladdr failed to resolve libndc_hw.so path\n");
    return std::string();
  }
  std::string so_path(info.dli_fname);
  std::string so_dir(".");
  if (size_t slash = so_path.find_last_of('/'); slash != std::string::npos) {
    so_dir = so_path.substr(0, slash);
  }
  return so_dir + "/ndc_kernels";
}

/* Helper function to load all kernel binaries ending with _main */
static SpelStatus load_kernel_binaries(const char* kernels_dir) {
  DIR* dir = opendir(kernels_dir);
  if (!dir) {
    ndcDebug("Failed to open kernels directory: %s\n", kernels_dir);
    return SPEL_STATUS_FAILURE;
  }

  struct dirent* entry;
  int loaded_count = 0;

  while ((entry = readdir(dir)) != nullptr) {
    // Skip . and ..
    if (strcmp(entry->d_name, ".") == 0 || strcmp(entry->d_name, "..") == 0) {
      continue;
    }

    std::string filename(entry->d_name);

    // Check if file ends with _main
    if (!ends_with(filename, "_main")) {
      continue;
    }

    // Construct full path
    std::string full_path = std::string(kernels_dir) + "/" + filename;

    // Check if it's a regular file
    struct stat statbuf;
    if (stat(full_path.c_str(), &statbuf) != 0 || !S_ISREG(statbuf.st_mode)) {
      continue;
    }

    ndcDebug("Loading kernel binary: %s\n", full_path.c_str());
    
    // Create a separate module handle for each kernel to avoid conflicts
    NDCmodule kernel_module = nullptr;
    NDCresult err = ndcCreateModule(g_ctx, &kernel_module);
    if (err != NDC_SUCCESS) {
      ndcDebug("Failed to create module for: %s\n", full_path.c_str());
      closedir(dir);
      return SPEL_STATUS_FAILURE;
    }
    
    // Load the kernel binary into the module
    err = ndcLoadModule(kernel_module, full_path.c_str());
    if (err != NDC_SUCCESS) {
      ndcDebug("Failed to load module: %s\n", full_path.c_str());
      closedir(dir);
      return SPEL_STATUS_FAILURE;
    }

    // Get the function from the module
    NDCfunction func = nullptr;
    err = ndcGetFunc(kernel_module, full_path.c_str(), &func);
    if (err != NDC_SUCCESS) {
      ndcDebug("Failed to get function from module: %s\n", full_path.c_str());
      closedir(dir);
      return SPEL_STATUS_FAILURE;
    }

    // Store the module and function in separate maps
    g_kernel_modules[filename] = kernel_module;
    g_kernel_functions[filename] = func;
    ndcDebug("Successfully loaded kernel: %s\n", filename.c_str());
    loaded_count++;
  }

  closedir(dir);
  ndcDebug("Loaded %d kernel binaries\n", loaded_count);

  return (loaded_count > 0) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

/* Initialization */
static SpelStatus ndc_hw_init(void) {
  // Default to ERROR-only; set NDC_HW_LOG_LEVEL=debug to restore verbose
  // output.
  const char* lvl = getenv("NDC_HW_LOG_LEVEL");
  if (lvl == nullptr || std::string(lvl) != "debug") {
    set_loglevel(LOG_LEVEL_ERROR);
  }
  ndcDebug("ndc_hw_init\n");
  NDCresult err = ndcInitPlatform();
  if (err != NDC_SUCCESS) {
    return SPEL_STATUS_FAILURE;
  }

  int dev_cnt = 0;
  err = ndcGetDeviceCount(&dev_cnt);
  if (err != NDC_SUCCESS) {
    return SPEL_STATUS_FAILURE;
  }
  ndcDebug("NDC device count: %d\n", dev_cnt);

  // Try to get device info for all available devices
  for (int i = 0; i < dev_cnt; i++) {
    NDCdevice tmp_dev;
    char dev_name[MAX_NAME_LEN];
    err = ndcGetDevice(&tmp_dev, i);
    if (err == NDC_SUCCESS) {
      err = ndcGetDeviceName(tmp_dev, dev_name, MAX_NAME_LEN);
      if (err == NDC_SUCCESS) {
        ndcDebug("Device[%d]: name='%s'\n", i, dev_name);
      } else {
        ndcDebug("Device[%d]: failed to get name\n", i);
      }
    }
  }

  err = ndcGetDevice(&g_dev, 0);
  if (err != NDC_SUCCESS) {
    return SPEL_STATUS_FAILURE;
  }

  char dev_name[MAX_NAME_LEN];
  err = ndcGetDeviceName(g_dev, dev_name, MAX_NAME_LEN);
  if (err == NDC_SUCCESS) {
    ndcDebug("Selected device[0]: name='%s'\n", dev_name);
  } else {
    ndcDebug("Failed to get device name for device[0]\n");
  }

  err = ndcCreateContext(&g_ctx, 0, g_dev);
  if (err != NDC_SUCCESS) {
    return SPEL_STATUS_FAILURE;
  }
  
  // Load all kernel binaries ending with _main, located beside this .so.
  std::string kernels_dir = resolve_kernels_dir();
  if (kernels_dir.empty()) {
    ndcDebug("Failed to resolve kernels directory\n");
    g_ndc_initialized = false;
    NDC_CUR_DEVICE = 0;
    return SPEL_STATUS_SUCCESS;  // Allow backend to load; HW matmul falls back to CPU
  }
  SpelStatus load_status = load_kernel_binaries(kernels_dir.c_str());
  if (load_status != SPEL_STATUS_SUCCESS) {
    ndcDebug("Failed to load any kernel binaries\n");
    g_ndc_initialized = false;
    NDC_CUR_DEVICE = 0;
    return SPEL_STATUS_SUCCESS; // Return success to allow backend to load, but
                                // mark as not initialized
  }

  // Get memory info (from kernel_transfer.cpp)
  uint64_t total, free;
  err = ndcMemGetInfo(&total, &free);
  if (err == NDC_SUCCESS) {
    ndcDebug("Memory: total=%lu, free=%lu\n", total, free);
  } else {
    ndcDebug("Failed to get memory info\n");
  }

  // Mark as initialized if at least one function was loaded
  g_ndc_initialized = !g_kernel_functions.empty();
  if (!g_ndc_initialized) {
    ndcDebug("No kernel functions loaded\n");
  }
  NDC_CUR_DEVICE = 0;
  return SPEL_STATUS_SUCCESS;
}

/* Current-device tracking. The NDC API has no current-device call, so the
 * backend keeps its own per-thread index. Not named ndc* so it can't clash
 * with functions in the NDC library. */
NDCresult ndc_hw_set_current_device(int dev_id) {
  ndcDebug("Setting current NDC device with dev_id=%d\n", dev_id);
  int dev_count = 0;
  NDCresult err = ndcGetDeviceCount(&dev_count);
  if (err != NDC_SUCCESS) {
    return err;
  }
  if (dev_id < 0 || dev_id >= dev_count) {
    return NDC_ERROR_UNKNOWN;
  }
  NDC_CUR_DEVICE = dev_id;
  return NDC_SUCCESS;
}

int ndc_hw_get_current_device() {
  ndcDebug("ndc_hw_get_current_device\n");
  return NDC_CUR_DEVICE;
}

/* Host-side copy and fill helpers.
 * The NDC API has no memcpy/memset calls. NDC memory is mapped into the host
 * address space, so these are plain host copies/stores followed by
 * ndcMemFlushCpuCache(), the same operations the NDC API fork this backend
 * was first built against provided as ndcMemcpy{HtoD,DtoH,DtoD} and
 * ndcMemsetD32. */
static void ndc_hw_copy_h2d(void* dst, const void* src, size_t nbytes) {
  std::memcpy(dst, src, nbytes);
  ndcMemFlushCpuCache(dst, nbytes);
}

static void ndc_hw_copy_d2h(void* dst, const void* src, size_t nbytes) {
  std::memcpy(dst, src, nbytes);
}

static void ndc_hw_copy_d2d(void* dst, const void* src, size_t nbytes) {
  std::memcpy(dst, src, nbytes);
  ndcMemFlushCpuCache(dst, nbytes);
}

static void ndc_hw_set_d32(void* dst, unsigned int value, size_t count) {
  unsigned int* p = static_cast<unsigned int*>(dst);
  for (size_t i = 0; i < count; i++) {
    p[i] = value;
  }
  ndcMemFlushCpuCache(dst, count * sizeof(unsigned int));
}

/* Device operations implementation */
static SpelStatus ndc_hw_device_count(int* count) {
  if (!count) {
    ndcDebug("ndc_hw_device_count: nullptr count parameter\n");
    return SPEL_STATUS_FAILURE;
  }
  int ndc_count = 0;
  if (NDCresult err = ndcGetDeviceCount(&ndc_count); err == NDC_SUCCESS) {
    ndcDebug("Got device_count=%d\n", ndc_count);
    *count = ndc_count;
    return SPEL_STATUS_SUCCESS;
  }
  return SPEL_STATUS_FAILURE;
}

static SpelStatus ndc_hw_set_device(int device_index) {
  ndcDebug("device_index=%d\n", device_index);
  NDCresult err = ndc_hw_set_current_device(device_index);
  return (err == NDC_SUCCESS) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus ndc_hw_get_device(int* device_index) {
  if (!device_index) {
    ndcDebug("ndc_hw_get_device: nullptr device_index parameter\n");
    return SPEL_STATUS_FAILURE;
  }
  *device_index = ndc_hw_get_current_device();
  ndcDebug("device_index=%d\n", *device_index);
  return SPEL_STATUS_SUCCESS;
}

static SpelStatus ndc_hw_get_device_properties(SpelDeviceProperties* prop) {
  if (!prop) {
    ndcDebug("ndc_hw_get_device_properties: nullptr prop parameter\n");
    return SPEL_STATUS_FAILURE;
  }
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

/* Memory operations implementation */
static SpelStatus ndc_hw_malloc(void** ptr, size_t nbytes) {
  if (!ptr) {
    ndcDebug("ndc_hw_malloc: nullptr ptr parameter\n");
    return SPEL_STATUS_FAILURE;
  }
  ndcDebug("nbytes=%zu\n", nbytes);
  NDCresult err = ndcMemAlloc(ptr, nbytes);
  return (err == NDC_SUCCESS) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus ndc_hw_free(void* ptr) {
  if (!ptr) {
    ndcDebug("ndc_hw_free: nullptr ptr parameter\n");
    return SPEL_STATUS_FAILURE;
  }
  ndcDebug("ptr=%p\n", ptr);
  NDCresult err = ndcMemFree(ptr);
  return (err == NDC_SUCCESS) ? SPEL_STATUS_SUCCESS : SPEL_STATUS_FAILURE;
}

static SpelStatus ndc_hw_memcpy(
    void* dst,
    const void* src,
    size_t nbytes,
    SpelMemcpyKind direction) {
  if (!dst || !src) {
    ndcDebug("ndc_hw_memcpy: nullptr detected (dst=%p, src=%p)\n", dst, src);
    return SPEL_STATUS_FAILURE;
  }
  ndcDebug(
      "ndc_hw_memcpy: dst=%p, src=%p, nbytes=%zu, direction=%d\n",
      dst,
      src,
      nbytes,
      direction);

  // Host copies plus cache flushes (see ndc_hw_copy_*)
  switch (direction) {
    case SPEL_MEMCPY_H2D: {
      // Host to Device copy
      ndcDebug("ndc_hw_memcpy: H2D\n");
      ndc_hw_copy_h2d(dst, src, nbytes);
      break;
    }
    case SPEL_MEMCPY_D2H: {
      // Device to Host copy
      ndcDebug("ndc_hw_memcpy: D2H\n");
      ndc_hw_copy_d2h(dst, src, nbytes);
      break;
    }
    case SPEL_MEMCPY_D2D: {
      // Device to Device copy
      ndcDebug("ndc_hw_memcpy: D2D\n");
      ndc_hw_copy_d2d(dst, src, nbytes);
      break;
    }
    default: {
      ndcDebug("ndc_hw_memcpy: Unknown direction %d\n", direction);
      return SPEL_STATUS_FAILURE;
    }
  }

  return SPEL_STATUS_SUCCESS;
}

static SpelStatus ndc_hw_memset(void* ptr, float value, int64_t count) {
  if (!ptr) {
    ndcDebug("ndc_hw_memset: nullptr ptr parameter\n");
    return SPEL_STATUS_FAILURE;
  }
  ndcDebug("ptr=%p, value=%f, count=%ld\n", ptr, value, (long)count);

  // Get device pointer from host pointer
  void* dptr = nullptr;
  NDCresult err = ndcMemGetDevicePointer(&dptr, ptr);
  if (err != NDC_SUCCESS) {
    ndcDebug("Failed to get device pointer for memset\n");
    return SPEL_STATUS_FAILURE;
  }

  // Set float32 values (see ndc_hw_set_d32)
  unsigned int uint_val = *reinterpret_cast<const unsigned int*>(&value);
  ndc_hw_set_d32(dptr, uint_val, static_cast<size_t>(count));

  // Flush CPU cache to ensure data is visible to device
  ndcMemFlushCpuCache(ptr, static_cast<size_t>(count) * sizeof(float));

  return SPEL_STATUS_SUCCESS;
}

static SpelStatus ndc_hw_fill(
    void* ptr,
    size_t num_elems,
    const void* scalar_value,
    SpelDtype dtype) {
  if (!ptr || !scalar_value) {
    ndcDebug(
        "ndc_hw_fill: nullptr detected (ptr=%p, scalar_value=%p)\n",
        ptr,
        scalar_value);
    return SPEL_STATUS_FAILURE;
  }
  ndcDebug("ptr=%p, num_elems=%zu, dtype=%d\n", ptr, num_elems, dtype);
  // Fill memory with scalar value based on dtype
  // Use NDC APIs for device memory operations
  switch (dtype) {
    case SPEL_DTYPE_FLOAT32: {
      // Get device pointer from host pointer
      void* dptr = nullptr;
      NDCresult err = ndcMemGetDevicePointer(&dptr, ptr);
      if (err != NDC_SUCCESS) {
        ndcDebug("Failed to get device pointer\n");
        return SPEL_STATUS_FAILURE;
      }

      // Set float32 values (see ndc_hw_set_d32)
      const float* val = static_cast<const float*>(scalar_value);
      unsigned int uint_val = *reinterpret_cast<const unsigned int*>(val);
      ndc_hw_set_d32(dptr, uint_val, num_elems);
      break;
    }
    case SPEL_DTYPE_FLOAT16: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    case SPEL_DTYPE_BFLOAT16: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    case SPEL_DTYPE_FLOAT64: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    case SPEL_DTYPE_INT8: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    case SPEL_DTYPE_INT16: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    case SPEL_DTYPE_INT32: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    case SPEL_DTYPE_INT64: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    case SPEL_DTYPE_UINT8: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    case SPEL_DTYPE_BOOL: {
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    default:
      return SPEL_STATUS_FAILURE;
  }
  return SPEL_STATUS_SUCCESS;
}

/* Compute operations - all NOT IMPLEMENTED for ndc_hw (fallback to CPU) */
static SpelStatus ndc_hw_matmul(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  if (!a || !b || !out) {
    ndcDebug(
        "ndc_hw_matmul: nullptr input detected (a=%p, b=%p, out=%p)\n",
        a,
        b,
        out);
    return SPEL_STATUS_FAILURE;
  }
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus ndc_hw_add(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  if (!a || !b || !out) {
    ndcDebug("ndc_hw_add: nullptr input detected (a=%p, b=%p, out=%p)\n", a, b, out);
    return SPEL_STATUS_FAILURE;
  }
  (void)a;
  (void)b;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}


static SpelStatus ndc_hw_mean(
    const SpelTensorDesc* input,
    const int64_t* dims,
    int64_t ndims,
    int keepdim,
    SpelTensorDesc* out) {
  if (!input || !out) {
    ndcDebug(
        "ndc_hw_mean: nullptr input detected (input=%p, out=%p)\n",
        input,
        out);
    return SPEL_STATUS_FAILURE;
  }
  (void)input;
  (void)dims;
  (void)ndims;
  (void)keepdim;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

static SpelStatus ndc_hw_cat(
    const SpelTensorDesc* const* inputs,
    int64_t num_inputs,
    int64_t dim,
    SpelTensorDesc* out) {
  if (!inputs || !out) {
    ndcDebug(
        "ndc_hw_cat: nullptr input detected (inputs=%p, out=%p)\n",
        inputs,
        out);
    return SPEL_STATUS_FAILURE;
  }
  (void)inputs;
  (void)num_inputs;
  (void)dim;
  (void)out;
  return SPEL_STATUS_NOT_IMPLEMENTED;
}

/* Backend descriptor */
static SpelBackendDescriptor descriptor = {
    .backend_name = "spel_ndc_hw",
    .version = 1,

    .init = ndc_hw_init,
    .shutdown = nullptr, // No shutdown needed

    .device_ops =
        {
            .spel_device_count = ndc_hw_device_count,
            .spel_set_device = ndc_hw_set_device,
            .spel_get_device = ndc_hw_get_device,
            .spel_get_device_properties = ndc_hw_get_device_properties,
        },

    .memory_ops =
        {
            .spel_malloc = ndc_hw_malloc,
            .spel_free = ndc_hw_free,
            .spel_memcpy = ndc_hw_memcpy,
            .spel_memset = ndc_hw_memset,
            .spel_fill = ndc_hw_fill,
        },

    .compute_ops =
        {
            .matmul = ndc_hw_matmul,
            .add = ndc_hw_add,
            .mul = ndc_hw_mul,
            .mm = ndc_hw_mm,
            .mean = ndc_hw_mean,
            .cat = ndc_hw_cat,
            .div_ = ndc_hw_div_,
        },

    .profiler_ops =
        {
            .prof_supported = ndc_hw_prof_supported,
            .prof_set_enabled = ndc_hw_prof_set_enabled,
            .event_create = ndc_hw_event_create,
            .event_destroy = ndc_hw_event_destroy,
            .event_record = ndc_hw_event_record,
            .event_elapsed_ns = ndc_hw_event_elapsed_ns,
        },
};

/* Backend descriptor getter - called by generated registration code
 * Must be the same name as the backend directory name
 */
SPEL_EXPORT_BACKEND(ndc_hw)

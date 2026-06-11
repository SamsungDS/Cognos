
/* ============================================================================
 * Compute Operations for CMMDC Simulator Backend
 *
 * This file demonstrates how to implement compute operations for the
 * CMMDC simulator backend. Since the simulator uses host-accessible memory,
 * we can directly access tensor data for computation.
 *
 * Note: This is a simple reference implementation. Production backends
 * should use optimized kernels (e.g., GEMM libraries, SIMD, multi-threading).
 * ============================================================================
 */

#include <ndc.h>
#include <include/spel_backend_interface.h>
#include <log.h>
#include "kernels/include/gemm.h"

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <stdexcept>
#include <cstdio>
#include <cstdlib>

// Temporary placeholders for some NDC APIs
// Remove once we have real ndc context, module, and function calls implemented

// Global NDC handles (defined in cmmdc_hw_backend.cpp)
extern NDCdevice g_dev;
extern NDCcontext g_ctx;
extern NDCmodule g_module;
#include <map>
#include <string>
extern std::map<std::string, NDCfunction> g_kernel_functions;
extern bool g_ndc_initialized;

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * @brief Get element size in bytes for a given dtype
 * @param dtype The SPEL dtype
 * @return Element size in bytes, or 0 for unknown dtype
 */
static size_t get_dtype_size(SpelDtype dtype) {
  switch (dtype) {
    case SPEL_DTYPE_FLOAT32:
    case SPEL_DTYPE_INT32:
      return 4;
    case SPEL_DTYPE_FLOAT16:
    case SPEL_DTYPE_BFLOAT16:
    case SPEL_DTYPE_INT16:
    case SPEL_DTYPE_UINT8:
      return 2;
    case SPEL_DTYPE_FLOAT64:
    case SPEL_DTYPE_INT64:
      return 8;
    case SPEL_DTYPE_INT8:
      return 1;
    default:
      return 0; // Unknown dtype
  }
}

/**
 * @brief Convert SpelDtype to string (for debugging/logging)
 * @param dtype The SPEL dtype
 * @return String representation of the dtype
 */
static const char* dtype_to_string(SpelDtype dtype) {
  switch (dtype) {
    case SPEL_DTYPE_FLOAT32:
      return "float32";
    case SPEL_DTYPE_FLOAT16:
      return "float16";
    case SPEL_DTYPE_BFLOAT16:
      return "bfloat16";
    case SPEL_DTYPE_FLOAT64:
      return "float64";
    case SPEL_DTYPE_INT8:
      return "int8";
    case SPEL_DTYPE_INT16:
      return "int16";
    case SPEL_DTYPE_INT32:
      return "int32";
    case SPEL_DTYPE_INT64:
      return "int64";
    case SPEL_DTYPE_UINT8:
      return "uint8";
    case SPEL_DTYPE_BOOL:
      return "bool";
    default:
      return "unknown";
  }
}

/**
 * @brief Matrix multiplication kernel: C = A @ B
 *
 * This implementation supports:
 * - 2D tensors (matrices) only
 * - Float32 dtype (float16/bfloat16 can be added)
 * - Both contiguous and non-contiguous tensors (via strides)
 *
 * Matrix dimensions:
 *   A: [M, K]
 *   B: [K, N]
 *   C: [M, N] (output)
 *
 * @param a Input tensor A with shape [M, K]
 * @param b Input tensor B with shape [K, N]
 * @param out Output tensor C with shape [M, N]
 * @return SPEL_STATUS_SUCCESS on success, error code otherwise
 */
static SpelStatus cmmdc_hw_mm_fp32(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  // Validate inputs - check for nullptr first before dereferencing
  if (!a || !b || !out) {
    ndcDebug("cmmdc_hw_mm_fp32: nullptr input detected (a=%p, b=%p, out=%p)\n", a, b, out);
    return SPEL_STATUS_FAILURE;
  }
  
  // Check data pointers are not null
  if (!a->data || !b->data || !out->data) {
    ndcDebug("cmmdc_hw_mm_fp32: nullptr data pointer detected (a->data=%p, b->data=%p, out->data=%p)\n", a->data, b->data, out->data);
    return SPEL_STATUS_FAILURE;
  }
  
  // Extract dimensions
  // A: [M, K], B: [K, N], Out: [M, N]
  int64_t M = a->shape[0];
  int64_t K_a = a->shape[1];
  int64_t K_b = b->shape[0];
  int64_t N = b->shape[1];

  // Validate matrix dimensions for matmul
  if (K_a != K_b || M != out->shape[0] || N != out->shape[1]) {
    return SPEL_STATUS_FAILURE;
  }

  // Calculate buffer sizes
  size_t a_bytes = (size_t)M * (size_t)K_a * sizeof(float);
  size_t b_bytes = (size_t)K_a * (size_t)N * sizeof(float);
  size_t c_bytes = (size_t)M * (size_t)N * sizeof(float);
  size_t args_bytes = sizeof(GEMMArgs);

  // Allocate per-step buffers
  ndcDebug("Allocating per-step buffers\n");
  GEMMArgs* args = NULL;
  
  NDCresult ret;
  ret = ndcMemAlloc((void**)&args, sizeof(GEMMArgs));
  if (ret != NDC_SUCCESS) {
    ndcDebug("Failed to allocate gemm args\n");
    return SPEL_STATUS_FAILURE;
  }

  // Copy FP32 inputs to device-accessible buffers
  ndcDebug("Copying FP32 inputs to device buffers\n");
  const float* a_f32 = (const float*)a->data;
  const float* b_f32 = (const float*)b->data;
  float* c_f32 = (float*)out->data;
  
  // Get device pointers for data buffers
  ndcDebug("Getting device pointers for data buffers\n");
  ndcDebug("  a_f32=%p, b_f32=%p, c_f32=%p\n", a_f32, b_f32, c_f32);
  void* a_d_ptr = NULL;
  void* b_d_ptr = NULL;
  void* c_d_ptr = NULL;
  if (NDC_SUCCESS != ndcMemGetDevicePointer(&a_d_ptr, (void*)a_f32) ||
      NDC_SUCCESS != ndcMemGetDevicePointer(&b_d_ptr, (void*)b_f32) ||
      NDC_SUCCESS != ndcMemGetDevicePointer(&c_d_ptr, (void*)c_f32)) {
    ndcDebug("Failed to get device pointers for data buffers\n");
    return SPEL_STATUS_FAILURE;
  }
  ndcDebug("  a_d_ptr=%p, b_d_ptr=%p, c_d_ptr=%p\n", a_d_ptr, b_d_ptr, c_d_ptr);

  // Populate kernel args with device addresses
  ndcDebug("Populating kernel args\n");
  args->a_d = (uint64_t)a_d_ptr;
  args->b_d = (uint64_t)b_d_ptr;
  args->c_d = (uint64_t)c_d_ptr;
  args->M = (int32_t)M;
  args->N = (int32_t)N;
  args->K = (int32_t)K_a;
  args->alpha = 1.0f;
  args->beta = 0.0f;
  // Populate stride fields for kernel to detect layout
  args->a_stride0 = a->strides ? (int32_t)a->strides[0] : (int32_t)K_a;
  args->a_stride1 = a->strides ? (int32_t)a->strides[1] : 1;
  args->b_stride0 = b->strides ? (int32_t)b->strides[0] : (int32_t)N;
  args->b_stride1 = b->strides ? (int32_t)b->strides[1] : 1;
  args->ldc = out->strides ? (int32_t)out->strides[0] : (int32_t)N;

  // Get device pointer for args
  ndcDebug("Getting device pointer for args\n");
  GEMMArgs* args_d = nullptr;
  if (NDC_SUCCESS != ndcMemGetDevicePointer((void**)&args_d, (void*)args)) {
    ndcDebug("Failed to get device pointer for args\n");
    return SPEL_STATUS_FAILURE;
  }
  ndcMemFlushCpuCache(args, sizeof(GEMMArgs));

  // Use global context - NDC must be initialized
  ndcDebug("Using global NDC context\n");
  if (!g_ndc_initialized) {
    ndcDebug("NDC not initialized, cannot launch kernel\n");
    return SPEL_STATUS_FAILURE;
  }
  
  ndcDebug("Launching with global function\n");
  // Look up the gemm_main function from the kernel map
  auto it = g_kernel_functions.find("gemm_main");
  if (it != g_kernel_functions.end() && it->second != nullptr) {
    ndcLaunchFunc(it->second, (void*)args_d);
  } else {
    ndcDebug("gemm_main function not found in kernel map, skipping kernel launch\n");
    return SPEL_STATUS_FAILURE;
  }

  // Flush CPU cache for output buffer to ensure we read the latest data
  ndcMemFlushCpuCache(c_f32, c_bytes);

  // Free per-step buffers
  ndcDebug("Freeing per-step buffers\n");
  ndcMemFree(args);

  return SPEL_STATUS_SUCCESS;
}

/**
 * @brief 2d matmul
 *
 * This is the function that should be assigned to the mm op in the
 * SpelBackendDescriptor compute_ops struct.
 *
 * @param a Input tensor A with shape [M, K]
 * @param b Input tensor B with shape [K, N]
 * @param out Output tensor C with shape [M, N]
 * @return SPEL_STATUS_SUCCESS on success, error code otherwise
 */
SpelStatus cmmdc_hw_mm(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  ndcDebug("Starting 2d matmul on cmmdc_hw\n");
  // Validate inputs - check for nullptr first before dereferencing
  if (!a || !b || !out) {
    ndcDebug("cmmdc_hw_mm: nullptr input detected (a=%p, b=%p, out=%p)\n", a, b, out);
    return SPEL_STATUS_FAILURE;
  }
  
  // Check data pointers are not null
  if (!a->data || !b->data) {
    ndcDebug("cmmdc_hw_mm: nullptr data pointer detected (a->data=%p, b->data=%p)\n", a->data, b->data);
    return SPEL_STATUS_FAILURE;
  }
  
  ndcDebug(
      "a: shape=[%ld,%ld], strides=[%ld,%ld], data=%p, dtype=%s\n"
      "b: shape=[%ld,%ld], strides=[%ld,%ld], data=%p, dtype=%s\n"
      "out: shape=[%ld,%ld], strides=[%ld,%ld], data=%p, dtype=%s",
      (long)a->shape[0],
      (long)a->shape[1],
      a->strides ? (long)a->strides[0] : -1,
      a->strides ? (long)a->strides[1] : -1,
      a->data,
      dtype_to_string(a->dtype),
      (long)b->shape[0],
      (long)b->shape[1],
      b->strides ? (long)b->strides[0] : -1,
      b->strides ? (long)b->strides[1] : -1,
      b->data,
      dtype_to_string(b->dtype),
      (long)out->shape[0],
      (long)out->shape[1],
      out->strides ? (long)out->strides[0] : -1,
      out->strides ? (long)out->strides[1] : -1,
      out->data,
      dtype_to_string(out->dtype));

  // Check that tensors are 2D (matrices)
  if (a->ndim != 2 || b->ndim != 2 || out->ndim != 2) {
    return SPEL_STATUS_FAILURE;
  }

  // Check dtype consistency (all tensors must have the same dtype)
  if (a->dtype != b->dtype || a->dtype != out->dtype) {
    return SPEL_STATUS_FAILURE;
  }

  // Dispatch based on dtype
  switch (a->dtype) {
    case SPEL_DTYPE_FLOAT32:
      // Check environment variable at runtime to enable/disable hardware matmul
      if (getenv("ENABLE_CMMDC_HW_MM_FP32") != nullptr) {
        return cmmdc_hw_mm_fp32(a, b, out);
      } else {
        return SPEL_STATUS_NOT_IMPLEMENTED;
      }

    case SPEL_DTYPE_FLOAT16:
      return SPEL_STATUS_NOT_IMPLEMENTED;
      
    case SPEL_DTYPE_BFLOAT16:
      return SPEL_STATUS_NOT_IMPLEMENTED;

    case SPEL_DTYPE_FLOAT64:
      // TODO: Add float64 support
      return SPEL_STATUS_NOT_IMPLEMENTED;

    default:
      // Other dtypes not supported for matmul
      return SPEL_STATUS_NOT_IMPLEMENTED;
  }
}

/* ============================================================================
 * Compute Operations for CMMDC Simulator Backend
 *
 * This file demonstrates how to implement compute operations for the
 * CMMDC simulator backend. Since the simulator uses host-accessible memory,
 * we can directly access tensor data for computation.
 *
 * For testing purposes, this implementation:
 * 1. Shows how to extract tensor metadata (shape, strides, dtype)
 * 2. Demonstrates a basic matmul kernel (C = A @ B)
 * 3. Supports multiple dtypes (float32, float16, bfloat16)
 * 4. Includes validation and error handling
 *
 * Note: This is a simple reference implementation. Production backends
 * should use optimized kernels (e.g., GEMM libraries, SIMD, multi-threading).
 * ============================================================================
 */

#include <include/ndc.h>
#include <include/spel_backend_interface.h>
#include "logging.h"

#include <cstddef>
#include <cstdint>

// Temporary placeholders for some NDC APIs
// Remove once we have real ndc context, module, and function calls implemented

typedef struct mm_kernel_args {
  uint64_t a_arr_d;
  uint64_t b_arr_d;
  uint64_t c_arr_d;
  int64_t m; // A: m x k, B: k x n, for no Trans.
  int64_t n;
  int64_t k;
  int64_t lda;
  int64_t ldb;
  int64_t ldc;
  float alpha;
  float beta;
  int trans_a; // 0: No Transpose, 1: Transpose
  int trans_b; // 0: No Transpose, 1: Transpose

} mm_kernel_args;

NDCresult ndcGetFunc(NDCmodule mod, const char* fname, NDCfunction* func) {
  CMMDC_SIM_LOG("Retrieving NDCfunction");

  return NDC_SUCCESS;
}

NDCresult ndcLaunchFunc(NDCfunction func, void* args) {
  CMMDC_SIM_LOG("Launching function");
  return NDC_SUCCESS;
}

void ndcMemFlushCpuCache(const void* hptr, size_t size) {
  CMMDC_SIM_LOG("Flushing CPU cache for size %zu", size);
}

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

// ============================================================================
// Matrix Multiplication (GEMM) Implementation
// ============================================================================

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
static SpelStatus cmmdc_sim_mm_float32(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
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

  // Get float pointers
  float* A = static_cast<float*>(a->data);
  float* B = static_cast<float*>(b->data);
  float* C = static_cast<float*>(out->data);

  // Calculate strides for row-major layout
  // For contiguous tensors: stride[i] = product(shape[i+1:])
  int64_t stride_A_m = K_a; // stride for row in A
  int64_t stride_A_k = 1; // stride for col in A
  int64_t stride_B_k = N; // stride for row in B
  int64_t stride_B_n = 1; // stride for col in B
  int64_t stride_C_m = N; // stride for row in C
  int64_t stride_C_n = 1; // stride for col in C

  // Use tensor strides if provided (for non-contiguous tensors)
  if (a->strides) {
    stride_A_m = a->strides[0];
    stride_A_k = a->strides[1];
  }
  if (b->strides) {
    stride_B_k = b->strides[0];
    stride_B_n = b->strides[1];
  }
  if (out->strides) {
    stride_C_m = out->strides[0];
    stride_C_n = out->strides[1];
  }

  // ========================================================================
  // Matmul Kernel: C = A @ B
  //
  // Simple O(M*N*K) implementation for testing purposes.
  // For production, use optimized GEMM (e.g., BLAS, SIMD, multi-threading).
  // ========================================================================
  for (int64_t m = 0; m < M; m++) {
    for (int64_t n = 0; n < N; n++) {
      float sum = 0.0f;
      for (int64_t k = 0; k < K_a; k++) {
        // A[m, k] * B[k, n]
        float a_val = A[m * stride_A_m + k * stride_A_k];
        float b_val = B[k * stride_B_k + n * stride_B_n];
        sum += a_val * b_val;
      }
      // C[m, n] = sum
      C[m * stride_C_m + n * stride_C_n] = sum;
    }
  }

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
SpelStatus cmmdc_sim_mm(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  CMMDC_SIM_LOG("Starting 2d matmul on cmmdc_sim");
  CMMDC_SIM_LOG(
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
  // Validate inputs
  if (!a || !b || !out) {
    return SPEL_STATUS_FAILURE;
  }

  // Check that tensors are 2D (matrices)
  if (a->ndim != 2 || b->ndim != 2 || out->ndim != 2) {
    return SPEL_STATUS_FAILURE;
  }

  // Check dtype consistency (all tensors must have the same dtype)
  if (a->dtype != b->dtype || a->dtype != out->dtype) {
    return SPEL_STATUS_FAILURE;
  }

  // Allocate kernel_args
  CMMDC_SIM_LOG("Allocating kernel args");
  mm_kernel_args* args_h;
  ndcMemAlloc((void**)&args_h, sizeof(mm_kernel_args));

  // Populate kernel_args
  CMMDC_SIM_LOG("Retrieving device pointers for tensors");
  ndcMemGetDevicePointer((void**)&args_h->a_arr_d, a->data);
  ndcMemGetDevicePointer((void**)&args_h->b_arr_d, b->data);
  ndcMemGetDevicePointer((void**)&args_h->c_arr_d, out->data);

  args_h->m = a->shape[0];
  args_h->k = a->shape[1];
  args_h->n = b->shape[1];
  args_h->lda = a->strides ? a->strides[0] : args_h->k;
  args_h->ldb = b->strides ? b->strides[0] : args_h->n;
  args_h->ldc = out->strides ? out->strides[0] : args_h->n;
  args_h->alpha = 1.0f;
  args_h->beta = 0.0f;
  args_h->trans_a = 0;
  args_h->trans_b = 0;

  CMMDC_SIM_LOG("Retrieving device pointer for kernel_args");
  int64_t args_d;
  ndcMemGetDevicePointer((void**)&args_d, args_h);
  ndcMemFlushCpuCache(args_h, sizeof(mm_kernel_args));

  // Dispatch based on dtype
  switch (a->dtype) {
    case SPEL_DTYPE_FLOAT32:
      // Not really using LaunchFunc, just for demonstration
      NDCfunction func;
      NDCmodule mod;
      ndcGetFunc(mod, "gemm", &func);
      ndcLaunchFunc(func, (void*)args_d);
      // For now, run CPU implementation of mm
      return cmmdc_sim_mm_float32(a, b, out);

    case SPEL_DTYPE_FLOAT16:
    case SPEL_DTYPE_BFLOAT16:
      // TODO: Add float16/bfloat16 support for testing
      // This would require half-precision arithmetic helpers
      return SPEL_STATUS_NOT_IMPLEMENTED;

    case SPEL_DTYPE_FLOAT64:
      // TODO: Add float64 support
      return SPEL_STATUS_NOT_IMPLEMENTED;

    default:
      // Other dtypes not supported for matmul
      return SPEL_STATUS_NOT_IMPLEMENTED;
  }
}

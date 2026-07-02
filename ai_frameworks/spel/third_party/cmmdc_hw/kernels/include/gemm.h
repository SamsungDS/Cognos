/*
 * Copyright (c) Samsung Electronics Co., Ltd. and its affiliates.
 * GEMM Arguments Structure
 */

#ifndef GEMM_H
#define GEMM_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct GEMMArgs {
  // input matrices (FP32) - device addresses
  uint64_t a_d; // Matrix A [M, K] on CXL (FP32)
  uint64_t b_d; // Matrix B [K, N] on CXL (FP32)

  // output matrix (FP32) - device address
  uint64_t c_d; // Matrix C [M, N] on CXL (FP32)

  // dimensions
  int32_t M; // rows of A and C
  int32_t N; // cols of B and C
  int32_t K; // cols of A and rows of B

  // parameters
  float alpha; // scalar multiplier for A*B
  float beta; // scalar multiplier for C (C = alpha*A*B + beta*C)
  int32_t lda; // leading dimension of A
  int32_t ldb; // leading dimension of B
  int32_t ldc; // leading dimension of C
  int32_t a_stride0; // stride[0] of A (for layout detection)
  int32_t a_stride1; // stride[1] of A (for layout detection)
  int32_t b_stride0; // stride[0] of B (for layout detection)
  int32_t b_stride1; // stride[1] of B (for layout detection)

  // Profiler launch-record (CmmdcLaunchRecord) device address. 0 when
  // profiling is disabled — the kernel must skip timestamp capture then.
  uint64_t record_d;
};

#ifdef __cplusplus
}
#endif

#endif // GEMM_H
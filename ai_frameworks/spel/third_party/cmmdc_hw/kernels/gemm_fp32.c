/*
 * Copyright (c) Samsung Electronics Co., Ltd. and its affiliates.
 * GEMM Kernels for FP32 input, FP32 output
 */

#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <error.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <errno.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <sys/file.h>

#include <omp.h>

#include "include/gemm.h"
#include "include/utils.h"

// Log File
FILE *log_fp = NULL;

/* ============================================================ */
/* Main GEMM Function */
/* ============================================================ */

void gemm_fp32(
    const float *a_d,
    const float *b_d,
    float *c_d,
    int32_t M, int32_t N, int32_t K,
    float alpha, float beta,
    int32_t lda, int32_t ldb, int32_t ldc)
{
    LOG_DEBUG("gemm_fp32: M=%d, N=%d, K=%d, alpha=%.4f, beta=%.4f", M, N, K, alpha, beta);
    LOG_DEBUG("lda=%d, ldb=%d, ldc=%d", lda, ldb, ldc);
    
    // Debug: print first few elements of input matrices
    LOG_DEBUG("a_d[0..3]: %.4f %.4f %.4f %.4f",
              a_d[0], a_d[1], a_d[2], a_d[3]);
    LOG_DEBUG("b_d[0..3]: %.4f %.4f %.4f %.4f",
              b_d[0], b_d[1], b_d[2], b_d[3]);
    
    // Apply beta to C first: C = beta * C
    if (beta != 1.0f)
    {
#pragma omp parallel for collapse(2) schedule(static)
        for (int m = 0; m < M; m++)
        {
            for (int n = 0; n < N; n++)
            {
                c_d[m * ldc + n] *= beta;
            }
        }
    }
    
    const int TILE_N = 4;
    const int TILE_M = 4;
    
    LOG_DEBUG("Starting GEMM computation with TILE_M=%d, TILE_N=%d", TILE_M, TILE_N);
    
#pragma omp parallel for schedule(dynamic)
    for (int m = 0; m < M; m += TILE_M)
    {
        int m_end = (m + TILE_M) < M ? (m + TILE_M) : M;
        
        for (int n = 0; n < N; n += TILE_N)
        {
            int n_end = (n + TILE_N) < N ? (n + TILE_N) : N;
            
            // Process micro-blocks
            for (int mi = m; mi < m_end; mi++)
            {
                const float *a_row = a_d + mi * lda;
                
                for (int ni = n; ni < n_end; ni++)
                {
                    float sum = 0.0f;
                    
                    // Compute dot product: C[mi,ni] = sum_k A[mi,k] * B[k,ni]
                    for (int k = 0; k < K; k++)
                    {
                        sum += a_row[k] * b_d[k * ldb + ni];
                    }
                    
                    // Accumulate into C with alpha scaling
                    c_d[mi * ldc + ni] += alpha * sum;
                }
            }
        }
    }
}

/* ============================================================ */
/* Main Entry Point */
/* ============================================================ */

int main(int argc, char *argv[])
{
    if (argc != 2)
    {
        printf("Usage: %s <Argument CXL memory offset>\n", argv[0]);
        return EXIT_FAILURE;
    }
    uint64_t base_addr = strtoull(argv[1], NULL, 0);

    char command[100];
    snprintf(command, sizeof(command), "%s.txt", LOG_PATH);
    log_fp = fopen(command, "a");
    if (!log_fp)
    {
        fprintf(stderr, "fopen %s fails: %s", LOG_PATH, strerror(errno));
        return EXIT_FAILURE;
    }

    // open /dev/dax0.0 (32GB region of device).
    int fd = open(DAX_PATH, O_RDWR | O_SYNC);
    if (fd < 0)
    {
        LOG_ERROR("Failed to open %s", DAX_PATH);
        fclose(log_fp);
        return EXIT_FAILURE;
    }

    int ret = 0;
    struct GEMMArgs *d_args = NULL;
    float *d_a = NULL;
    float *d_b = NULL;
    float *d_c = NULL;

    int32_t M, N, K;
    float alpha, beta;
    int32_t lda, ldb, ldc;

    double start, end;

    // Get Kernel Arguments
    d_args = mmap_aligned(base_addr, sizeof(struct GEMMArgs), fd);
    if (!d_args)
    {
        ret = EXIT_FAILURE;
        goto out;
    }

    M = d_args->M;
    N = d_args->N;
    K = d_args->K;
    alpha = d_args->alpha;
    beta = d_args->beta;
    lda = d_args->lda;
    ldb = d_args->ldb;
    ldc = d_args->ldc;

    LOG_DEBUG("GEMM: M=%d, N=%d, K=%d, alpha=%.4f, beta=%.4f", M, N, K, alpha, beta);
    LOG_DEBUG("lda=%d, ldb=%d, ldc=%d", lda, ldb, ldc);

    // Map Matrix A [M, K] (FP32)
    d_a = mmap_aligned(d_args->a_d, (size_t)M * (size_t)lda * sizeof(float), fd);
    if (!d_a)
    {
        ret = EXIT_FAILURE;
        goto out;
    }
    LOG_DEBUG("d_a: 0x%p", d_a);

    // Map Matrix B [K, N] (FP32)
    d_b = mmap_aligned(d_args->b_d, (size_t)K * (size_t)ldb * sizeof(float), fd);
    if (!d_b)
    {
        ret = EXIT_FAILURE;
        goto out;
    }
    LOG_DEBUG("d_b: 0x%p", d_b);

    // Map Matrix C [M, N] (FP32)
    d_c = mmap_aligned(d_args->c_d, (size_t)M * (size_t)ldc * sizeof(float), fd);
    if (!d_c)
    {
        ret = EXIT_FAILURE;
        goto out;
    }
    LOG_DEBUG("d_c: 0x%p", d_c);

    // Initialize C to zero if beta is 0
    if (beta == 0.0f)
    {
        memset(d_c, 0, (size_t)M * (size_t)ldc * sizeof(float));
    }

    start = now_us();
    
    // Execute GEMM
    LOG_DEBUG("About to call gemm_fp32");
    gemm_fp32(d_a, d_b, d_c, M, N, K, alpha, beta, lda, ldb, ldc);
    
    end = now_us();
    
    LOG_DEBUG("GEMM execution time: %.3f us", end - start);
    
    // Debug: print first few elements of output
    LOG_DEBUG("d_c[0..15]: %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f %.4f",
              d_c[0], d_c[1], d_c[2], d_c[3],
              d_c[4], d_c[5], d_c[6], d_c[7],
              d_c[8], d_c[9], d_c[10], d_c[11],
              d_c[12], d_c[13], d_c[14], d_c[15]);

    // Flush CPU cache for output
    clflush(d_c, (size_t)M * (size_t)ldc * sizeof(float));

out:
    fclose(log_fp);

    return ret;
}
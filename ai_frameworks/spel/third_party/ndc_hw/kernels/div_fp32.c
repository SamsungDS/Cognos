/*
 * Copyright (c) Samsung Electronics Co., Ltd. and its affiliates.
 * DIV Kernels for FP32 input, FP32 output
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

#include "include/div.h"
#include "include/utils.h"

// Log File
FILE *log_fp = NULL;

/* ============================================================ */
/* Main DIV Function */
/* ============================================================ */

void div_fp32(
    const float *input_d,
    const float *other_d,
    float *out_d,
    int64_t num_elements,
    float alpha,
    float scalar,
    int use_scalar)
{
    LOG_DEBUG("div_fp32: num_elements=%ld, alpha=%.4f, scalar=%.4f, use_scalar=%d",
              num_elements, alpha, scalar, use_scalar);
    
    LOG_DEBUG("Starting DIV computation");
    
    // Compute: out[i] = input[i] * alpha / (use_scalar ? scalar : other[i])
    if (use_scalar) {
        // Scalar division: out[i] = input[i] * alpha / scalar
        for (int64_t i = 0; i < num_elements; i++)
        {
            out_d[i] = input_d[i] * alpha / scalar;
        }
    } else {
        // Element-wise division: out[i] = input[i] * alpha / other_d[i]
        for (int64_t i = 0; i < num_elements; i++)
        {
            out_d[i] = input_d[i] * alpha / other_d[i];
        }
    }
    
    LOG_DEBUG("DIV computation completed");
}

/* ============================================================ */
/* Main Entry Point */
/* ============================================================ */

int main(int argc, char *argv[])
{
    // Initialize log file (same as gemm kernel)
    char command[100];
    snprintf(command, sizeof(command), "%s.txt", LOG_PATH);
    log_fp = fopen(command, "a");
    if (!log_fp)
    {
        fprintf(stderr, "fopen %s fails: %s", LOG_PATH, strerror(errno));
        return EXIT_FAILURE;
    }
    
    LOG_DEBUG("DIV kernel started");
    
    // Parse command line arguments
    // Expected format: div_main <DivArgs_struct_ptr>
    if (argc != 2)
    {
        LOG_ERROR("Usage: %s <DivArgs_struct_ptr>", argv[0]);
        if (log_fp) fclose(log_fp);
        return 1;
    }
    
    // Get the DivArgs structure offset from command line
    uint64_t args_offset = strtoull(argv[1], NULL, 0);
    
    // Open DAX device (32GB region of device).
    int fd = open(DAX_PATH, O_RDWR | O_SYNC);
    if (fd < 0)
    {
        LOG_ERROR("Failed to open %s", DAX_PATH);
        fclose(log_fp);
        return EXIT_FAILURE;
    }

    int ret = 0;
    struct DivArgs *d_args = NULL;
    const float *d_input = NULL;
    const float *d_other = NULL;
    float *d_out = NULL;

    int64_t num_elements;
    float alpha;
    float scalar;
    int use_scalar;

    double start, end;

    // Get Kernel Arguments
    d_args = mmap_aligned(args_offset, sizeof(struct DivArgs), fd);
    if (!d_args)
    {
        ret = EXIT_FAILURE;
        goto out;
    }

    num_elements = d_args->num_elements;
    alpha = d_args->alpha;
    scalar = d_args->scalar;
    use_scalar = d_args->use_scalar;

    LOG_DEBUG("DIV: num_elements=%ld, alpha=%.4f, scalar=%.4f, use_scalar=%d",
              num_elements, alpha, scalar, use_scalar);
    LOG_DEBUG("DIV: input_d=0x%lx, other_d=0x%lx, out_d=0x%lx",
              d_args->input_d, d_args->other_d, d_args->out_d);

    // Validate num_elements
    if (num_elements <= 0) {
        LOG_ERROR("Invalid num_elements: %ld (must be > 0)", num_elements);
        ret = EXIT_FAILURE;
        goto out;
    }

    // Validate device pointers
    if (d_args->input_d == 0 || d_args->out_d == 0) {
        LOG_ERROR("Invalid device pointers: input_d=0x%lx, out_d=0x%lx",
                  d_args->input_d, d_args->out_d);
        ret = EXIT_FAILURE;
        goto out;
    }
    // Only validate other_d if not using scalar
    if (!use_scalar && d_args->other_d == 0) {
        LOG_ERROR("Invalid device pointer: other_d=0x%lx (required when use_scalar=0)",
                  d_args->other_d);
        ret = EXIT_FAILURE;
        goto out;
    }

    // Map input tensor [num_elements] (FP32)
    d_input = mmap_aligned(d_args->input_d, (size_t)num_elements * sizeof(float), fd);
    if (!d_input)
    {
        ret = EXIT_FAILURE;
        goto out;
    }
    LOG_DEBUG("d_input: 0x%p", d_input);

    // Map other tensor [num_elements] (FP32) only if not using scalar
    if (!use_scalar) {
        d_other = mmap_aligned(d_args->other_d, (size_t)num_elements * sizeof(float), fd);
        if (!d_other)
        {
            ret = EXIT_FAILURE;
            goto out;
        }
        LOG_DEBUG("d_other: 0x%p", d_other);
    }

    // Map output tensor [num_elements] (FP32)
    d_out = mmap_aligned(d_args->out_d, (size_t)num_elements * sizeof(float), fd);
    if (!d_out)
    {
        ret = EXIT_FAILURE;
        goto out;
    }
    LOG_DEBUG("d_out: 0x%p", d_out);

    start = now_us();
    
    // Execute DIV
    LOG_DEBUG("About to call div_fp32");
    div_fp32(d_input, d_other, d_out, num_elements, alpha, scalar, use_scalar);
    
    end = now_us();
    
    LOG_DEBUG("DIV execution time: %.3f us", end - start);
    
    // Debug: print first few elements of output (up to 16 elements)
    int print_count = (num_elements < 16) ? num_elements : 16;
    LOG_DEBUG("d_out[0..%d]:", print_count - 1);
    for (int i = 0; i < print_count; i++) {
        LOG_DEBUG("  d_out[%d] = %.4f", i, d_out[i]);
    }

    // Flush CPU cache for output
    clflush(d_out, (size_t)num_elements * sizeof(float));

out:
    fclose(log_fp);

    return ret;
}
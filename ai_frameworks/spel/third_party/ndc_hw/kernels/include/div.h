/*
 * Copyright (c) Samsung Electronics Co., Ltd. and its affiliates.
 * DIV Kernels for FP32 input, FP32 output
 */

#ifndef DIV_H
#define DIV_H

#include <stdint.h>

// DIV Arguments Structure
typedef struct DivArgs {
    uint64_t input_d;      // Device pointer to input tensor
    uint64_t other_d;      // Device pointer to other tensor (divisor)
    uint64_t out_d;        // Device pointer to output tensor
    int64_t num_elements;  // Number of elements in the tensor
    float alpha;           // Alpha scaling factor (default 1.0)
    float scalar;          // Scalar value for scalar division
    int use_scalar;        // Flag: 1 if using scalar, 0 if using other tensor
} DivArgs;

#endif // DIV_H
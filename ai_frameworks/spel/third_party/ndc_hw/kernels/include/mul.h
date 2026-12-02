#ifndef MUL_H
#define MUL_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Arguments structure for MUL kernel
 *
 * This structure contains all the parameters needed for the MUL kernel.
 * The kernel performs element-wise multiplication: out[i] = input[i] * other[i]
 * or scalar multiplication: out[i] = input[i] * scalar (if use_scalar is true)
 */
struct MulArgs
{
    // input tensors (FP32) - device addresses
    uint64_t input_d; // Input tensor on CXL (FP32)
    uint64_t other_d; // Other tensor on CXL (FP32) (ignored if use_scalar is true)
    
    // output tensor (FP32) - device address
    uint64_t out_d; // Output tensor on CXL (FP32)
    
    // tensor dimensions
    int64_t num_elements; // Number of elements in each tensor
    
    // parameters
    float scalar; // scalar value for scalar multiplication (used if use_scalar is true)
    int use_scalar; // flag to indicate if scalar should be used instead of other_d
};

#ifdef __cplusplus
}
#endif

#endif // MUL_H
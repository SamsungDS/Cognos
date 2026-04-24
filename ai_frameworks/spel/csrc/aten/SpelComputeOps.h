#pragma once

#include <ATen/ATen.h>
#include <c10/core/Device.h>

#include "SpelRegistry.h"

extern "C" {
#include <include/spel_backend_interface.h>
}

namespace at::spel::compute {

/**
 * @brief Convert ATen ScalarType to SpelDtype
 *
 * @param type ATen scalar type
 * @return SpelDtype Corresponding SPEL dtype
 */
SpelDtype scalar_type_to_spel_dtype(at::ScalarType type);

/**
 * @brief Convert ATen Tensor to SpelTensorDesc (shallow copy, no allocation)
 *
 * Creates a SpelTensorDesc from an ATen tensor without allocating new memory.
 * The resulting descriptor references the tensor's data pointer and metadata.
 *
 * @param tensor Input ATen tensor
 * @return SpelTensorDesc Tensor descriptor referencing the input tensor
 */
SpelTensorDesc to_spel_tensor_desc(const at::Tensor& tensor);

/**
 * @brief Check if tensor is a scalar tensor on cpu or a PU1 tensor and get the
 * tensor descriptor
 *
 * @param self Input ATen tensor
 * @return SpelTensorDesc Tensor descriptor referencing the input tensor
 */
bool check_tensor_is_scalar(const at::Tensor& tensor);

template <typename OutOp>
SpelStatus run_out_op(
    OutOp op,
    const std::string& op_name,
    const at::Tensor& self,
    const at::Tensor& other,
    at::Tensor& out);

} // namespace at::spel::compute

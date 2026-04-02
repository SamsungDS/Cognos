#pragma once

#include <ATen/ATen.h>

namespace at::native::spel {

// Matrix multiply (2D only): out = a @ b
at::Tensor& wrapper_mm_out(
    const at::Tensor& self,
    const at::Tensor& mat2,
    at::Tensor& out);

// Elementwise add: out = self + other * alpha
at::Tensor& wrapper_add_out(
    const at::Tensor& self,
    const at::Tensor& other,
    const at::Scalar& alpha,
    at::Tensor& out);

} // namespace at::native::spel

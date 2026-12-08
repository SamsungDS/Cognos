#pragma once

#include <ATen/ATen.h>
#include <ATen/core/IListRef.h>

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

// Matrix multiplication (2D only, reuses mm): out = self @ other
at::Tensor& wrapper_matmul_out(
    const at::Tensor& self,
    const at::Tensor& other,
    at::Tensor& out);

// Elementwise multiplication: out = self * other
at::Tensor& wrapper_mul_out(
    const at::Tensor& self,
    const at::Tensor& other,
    at::Tensor& out);

// Mean reduction: out = mean(self, dim, keepdim)
at::Tensor& wrapper_mean_out(
    const at::Tensor& self,
    c10::OptionalArrayRef<int64_t> dim,
    bool keepdim,
    std::optional<at::ScalarType> dtype,
    at::Tensor& out);

// Concatenation: out = cat(tensors, dim)
at::Tensor& wrapper_cat_out(
    const at::ITensorListRef& tensors,
    int64_t dim,
    at::Tensor& out);

// In-place division: self = self / other
at::Tensor& wrapper_div__tensor(at::Tensor& self, const at::Tensor& other);

} // namespace at::native::spel

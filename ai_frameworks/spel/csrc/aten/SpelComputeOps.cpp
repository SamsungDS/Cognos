#include "SpelComputeOps.h"
#include "native/ComputeOps.h"
#include "native/Minimal.h"

#include <ATen/native/CPUFallback.h>
#include <ATen/native/DispatchStub.h>

namespace at::spel::compute {

SpelDtype scalar_type_to_spel_dtype(at::ScalarType type) {
  switch (type) {
    case at::ScalarType::Float:
      return SPEL_DTYPE_FLOAT32;
    case at::ScalarType::Half:
      return SPEL_DTYPE_FLOAT16;
    case at::ScalarType::BFloat16:
      return SPEL_DTYPE_BFLOAT16;
    case at::ScalarType::Double:
      return SPEL_DTYPE_FLOAT64;
    case at::ScalarType::Byte:
      return SPEL_DTYPE_UINT8;
    case at::ScalarType::Char:
      return SPEL_DTYPE_INT8;
    case at::ScalarType::Short:
      return SPEL_DTYPE_INT16;
    case at::ScalarType::Int:
      return SPEL_DTYPE_INT32;
    case at::ScalarType::Long:
      return SPEL_DTYPE_INT64;
    default:
      return SPEL_DTYPE_FLOAT32;
  }
}

SpelTensorDesc to_spel_tensor_desc(const at::Tensor& tensor) {
  return {
      .data = tensor.data_ptr(),
      .dtype = scalar_type_to_spel_dtype(tensor.scalar_type()),
      .ndim = tensor.dim(),
      .shape = tensor.sizes().data(),
      .strides = tensor.strides().data(),
      .storage_offset = static_cast<size_t>(tensor.storage_offset()),
      .nbytes = tensor.numel() * tensor.itemsize(),
  };
}

} // namespace at::spel::compute

namespace at::native::spel {

// LITERALINCLUDE START: MM OUT
at::Tensor& wrapper_mm_out(
    const at::Tensor& self,
    const at::Tensor& mat2,
    at::Tensor& out) {
  LOG(INFO) << "[torch_spel] Calling SPEL mm.out (2d matmul)";
  TORCH_CHECK(self.device().is_privateuseone(), "Expected spel device");
  TORCH_CHECK(mat2.device().is_privateuseone(), "Expected spel device");
  TORCH_CHECK(out.device().is_privateuseone(), "Expected spel device");
  TORCH_CHECK(
      self.device() == mat2.device(),
      "Expected all tensors to be on the same device, but found at least two devices, ",
      self.device(),
      " and ",
      mat2.device(),
      "!");
  TORCH_CHECK(
      self.device() == out.device(),
      "Expected all tensors to be on the same device, but found at least two devices, ",
      self.device(),
      " and ",
      mat2.device(),
      "!");

  const c10::DeviceGuard device_guard(self.device());

  const auto& backend =
      ::spel::device_lookup(static_cast<int>(self.device().index())).backend;

  SpelTensorDesc self_desc = at::spel::compute::to_spel_tensor_desc(self);
  SpelTensorDesc mat2_desc = at::spel::compute::to_spel_tensor_desc(mat2);
  SpelTensorDesc out_desc = at::spel::compute::to_spel_tensor_desc(out);

  if (backend->compute_ops.mm) {
    SpelStatus status =
        backend->compute_ops.mm(&self_desc, &mat2_desc, &out_desc);
    LOG(INFO) << "[torch_spel] Called mm.out for SPEL device, return code: "
              << status;
    if (status == SPEL_STATUS_SUCCESS) {
      return out;
    } else if (status == SPEL_STATUS_NOT_IMPLEMENTED) {
      LOG(INFO)
          << "[torch_spel] mm.out called with unsupported dtype, falling back to CPU";
    } else if (status == SPEL_STATUS_FAILURE) {
      TORCH_CHECK(false, "mm failed for spel backend")
    }
  }

  LOG(INFO) << "[torch_spel] Using cpu fallback for mm.out";
  auto out_cpu = out.cpu();
  auto self_cpu = self.cpu();
  auto mat2_cpu = mat2.cpu();
  at::mm_out(out_cpu, self_cpu, mat2_cpu);
  at::native::spel::_copy_from(out_cpu, out, false);

  return out;
}
// LITERALINCLUDE END: MM OUT

// LITERALINCLUDE START: ADD OUT
at::Tensor& wrapper_add_out(
    const at::Tensor& self,
    const at::Tensor& other,
    const at::Scalar& alpha,
    at::Tensor& out) {
  LOG(INFO) << "[torch_spel] Calling SPEL add.out";
  TORCH_CHECK(self.device().is_privateuseone(), "Expected spel device");
  TORCH_CHECK(out.device().is_privateuseone(), "Expected spel device");
  TORCH_CHECK(self.device() == out.device());

  // other can be a 0 dim tensor
  bool other_is_valid =
      other.device() == self.device() || other.is_cpu() && other.dim() == 0;
  TORCH_CHECK(
      other_is_valid, "other tensor should be a CPU scalar or SPEL tensor");
  // No-op if other and self are on the same device
  at::Tensor other_on_device = other.to(self.device());

  // Only support alpha==1 for backend add
  bool alpha_is_one = alpha.equal(1);
  if (!alpha_is_one) {
    LOG(INFO)
        << "[torch_spel] add.out called with alpha != 1, falling back to CPU";
  }

  const c10::DeviceGuard device_guard(self.device());

  const auto& backend =
      ::spel::device_lookup(static_cast<int>(self.device().index())).backend;

  SpelTensorDesc self_desc = at::spel::compute::to_spel_tensor_desc(self);
  SpelTensorDesc other_desc = at::spel::compute::to_spel_tensor_desc(other);
  SpelTensorDesc out_desc = at::spel::compute::to_spel_tensor_desc(out);

  SpelStatus status = SPEL_STATUS_NOT_IMPLEMENTED;
  if (alpha_is_one && backend->compute_ops.add) {
    status = backend->compute_ops.add(&self_desc, &other_desc, &out_desc);
    LOG(INFO) << "[torch_spel] Called add.out for SPEL device, return code: "
              << status;
    if (status == SPEL_STATUS_SUCCESS) {
      return out;
    } else if (status == SPEL_STATUS_FAILURE) {
      TORCH_CHECK(false, "add failed for spel backend")
    }
  }

  LOG(INFO) << "[torch_spel] Using cpu fallback for add.out";
  auto out_cpu = out.cpu();
  auto self_cpu = self.cpu();
  auto other_cpu = other.cpu();
  at::add_out(out_cpu, self_cpu, other_cpu, alpha);
  at::native::spel::_copy_from(out_cpu, out, false);

  return out;
}
// LITERALINCLUDE END: ADD OUT

TORCH_LIBRARY_IMPL(aten, PrivateUse1, m) {
  // Compute operations - dispatch to backend or fallback to CPU
  m.impl("mm.out", &native::spel::wrapper_mm_out);
  m.impl("add.out", &native::spel::wrapper_add_out);
}

} // namespace at::native::spel

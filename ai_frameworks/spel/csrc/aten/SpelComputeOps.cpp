#include "SpelComputeOps.h"
#include "native/ComputeOps.h"
#include "native/Minimal.h"

#include <ATen/NativeFunctions.h>
#include <ATen/RedispatchFunctions.h>
#include <ATen/native/CPUFallback.h>
#include <ATen/native/DispatchStub.h>
#include <ATen/record_function.h>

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
      .is_contiguous = tensor.is_contiguous() ? 1 : 0,
  };
}

bool check_tensor_is_scalar(const at::Tensor& tensor) {
  if (tensor.device().is_cpu() && tensor.dim() == 0) {
    return true;
  }
  return false;
}

template <typename OutOp>
SpelStatus run_out_op(
    OutOp op,
    const std::string& op_name,
    const char* record_name,
    const at::Tensor& self,
    const at::Tensor& other,
    at::Tensor& out) {
  bool other_is_scalar_cpu = at::spel::compute::check_tensor_is_scalar(other);

  SpelTensorDesc self_desc = at::spel::compute::to_spel_tensor_desc(self);
  SpelTensorDesc out_desc = at::spel::compute::to_spel_tensor_desc(out);
  // other can be a CPU scalar tensor (0-dim) or a spel tensor
  SpelTensorDesc other_desc;

  SpelStatus status = SPEL_STATUS_NOT_IMPLEMENTED;
  if (!other_is_scalar_cpu) {
    TORCH_CHECK(
        self.device() == other.device(),
        "Expected all tensors to be on the same device");
    other_desc = at::spel::compute::to_spel_tensor_desc(other);
    RECORD_FUNCTION(record_name, {});
    status = op(&self_desc, &other_desc, &out_desc);
    LOG(INFO) << "[torch_spel] Called " << op_name
              << " for SPEL device, return code: " << status;
    if (status == SPEL_STATUS_SUCCESS) {
      LOG(INFO) << "[torch_spel] " << op_name
                << " returned success for SPEL device";
    } else if (status == SPEL_STATUS_NOT_IMPLEMENTED) {
      LOG(INFO)
          << "[torch_spel] " << op_name
          << " operation or tensor dtype is not supported for this spel backend, falling back to CPU";
    } else {
      TORCH_CHECK(false, op_name + " failed for spel backend");
    }
  }
  return status;
}

} // namespace at::spel::compute

namespace at::native::spel {

// LITERALINCLUDE START: MM OUT
at::Tensor& wrapper_mm_out(
    const at::Tensor& self,
    const at::Tensor& mat2,
    at::Tensor& out) {
  LOG(INFO) << "[torch_spel] Calling SPEL mm.out (2d matmul)";
  TORCH_CHECK(
      self.device().is_privateuseone(),
      "Expected 'self' tensor to be on spel device");
  TORCH_CHECK(
      mat2.device().is_privateuseone(),
      "Expected 'mat2' tensor to be on spel device");
  TORCH_CHECK(
      out.device().is_privateuseone(),
      "Expected 'out' tensor to be on spel device");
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
      out.device(),
      "!");

  const c10::DeviceGuard device_guard(self.device());

  const auto& backend =
      ::spel::device_lookup(static_cast<int>(self.device().index())).backend;

  SpelTensorDesc self_desc = at::spel::compute::to_spel_tensor_desc(self);
  SpelTensorDesc mat2_desc = at::spel::compute::to_spel_tensor_desc(mat2);
  SpelTensorDesc out_desc = at::spel::compute::to_spel_tensor_desc(out);

  if (backend->compute_ops.mm) {
    RECORD_FUNCTION("spel::mm", {});
    SpelStatus status =
        backend->compute_ops.mm(&self_desc, &mat2_desc, &out_desc);
    LOG(INFO) << "[torch_spel] Called mm.out for SPEL device, return code: "
              << status;
    if (status == SPEL_STATUS_SUCCESS) {
      return out;
    } else if (status == SPEL_STATUS_NOT_IMPLEMENTED) {
      LOG(INFO)
          << "[torch_spel] mm.out operation or tensor dtype is not supported for this spel backend, falling back to CPU";
    } else {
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
  TORCH_CHECK(
      self.device().is_privateuseone(),
      "Expected 'self' tensor to be on spel device");
  TORCH_CHECK(
      out.device().is_privateuseone(),
      "Expected 'out' tensor to be on spel device");

  const c10::DeviceGuard device_guard(self.device());

  const auto& backend =
      ::spel::device_lookup(static_cast<int>(self.device().index())).backend;

  // Only support alpha==1 for backend add
  bool alpha_is_one = alpha.equal(1);
  if (!alpha_is_one) {
    LOG(INFO)
        << "[torch_spel] add.out called with alpha != 1, falling back to CPU";
  }

  SpelStatus status = SPEL_STATUS_NOT_IMPLEMENTED;
  if (alpha_is_one && backend->compute_ops.add) {
    status = at::spel::compute::run_out_op(
        backend->compute_ops.add,
        std::string("add.out"),
        "spel::add",
        self,
        other,
        out);
  }

  if (status == SPEL_STATUS_NOT_IMPLEMENTED) {
    LOG(INFO) << "[torch_spel] Using cpu fallback for add.out";
    auto out_cpu = out.cpu();
    auto self_cpu = self.cpu();
    auto other_cpu = other.cpu();
    at::add_out(out_cpu, self_cpu, other_cpu, alpha);
    at::native::spel::_copy_from(out_cpu, out, false);
  }

  return out;
}
// LITERALINCLUDE END: ADD OUT

// Reuse mm.out for 2D matmul
at::Tensor& wrapper_matmul_out(
    const at::Tensor& self,
    const at::Tensor& other,
    at::Tensor& out) {
  LOG(INFO) << "[torch_spel] Calling SPEL matmul.out (reusing mm.out for 2D)";
  // Delegate to mm.out which handles device checks and fallback
  return wrapper_mm_out(self, other, out);
}

at::Tensor& wrapper_mul_out(
    const at::Tensor& self,
    const at::Tensor& other,
    at::Tensor& out) {
  LOG(INFO) << "[torch_spel] Calling SPEL mul.out";
  TORCH_CHECK(
      self.device().is_privateuseone(),
      "Expected 'self' tensor to be on spel device");
  TORCH_CHECK(
      out.device().is_privateuseone(),
      "Expected 'out' tensor to be on spel device");

  const c10::DeviceGuard device_guard(self.device());

  const auto& backend =
      ::spel::device_lookup(static_cast<int>(self.device().index())).backend;

  SpelStatus status = SPEL_STATUS_NOT_IMPLEMENTED;
  if (backend->compute_ops.mul) {
    status = at::spel::compute::run_out_op(
        backend->compute_ops.mul,
        std::string("mul.out"),
        "spel::mul",
        self,
        other,
        out);
  }

  if (status == SPEL_STATUS_NOT_IMPLEMENTED) {
    LOG(INFO) << "[torch_spel] Using cpu fallback for mul.out";
    auto out_cpu = out.cpu();
    auto self_cpu = self.cpu();
    auto other_cpu = other.cpu();
    at::mul_out(out_cpu, self_cpu, other_cpu);
    at::native::spel::_copy_from(out_cpu, out, false);
  }

  return out;
}

at::Tensor& wrapper_mean_out(
    const at::Tensor& self,
    c10::OptionalArrayRef<int64_t> dim,
    bool keepdim,
    std::optional<at::ScalarType> dtype,
    at::Tensor& out) {
  LOG(INFO) << "[torch_spel] Calling SPEL mean.out";
  TORCH_CHECK(
      self.device().is_privateuseone(),
      "Expected 'self' tensor to be on spel device");
  TORCH_CHECK(
      out.device().is_privateuseone(),
      "Expected 'out' tensor to be on spel device");

  const c10::DeviceGuard device_guard(self.device());

  const auto& backend =
      ::spel::device_lookup(static_cast<int>(self.device().index())).backend;

  SpelTensorDesc self_desc = at::spel::compute::to_spel_tensor_desc(self);
  SpelTensorDesc out_desc = at::spel::compute::to_spel_tensor_desc(out);

  // Convert OptionalArrayRef to const int64_t* for backend call
  const int64_t* dim_ptr =
      dim.has_value() && !dim.value().empty() ? dim.value().data() : nullptr;
  int64_t ndims =
      dim.has_value() && !dim.value().empty() ? dim.value().size() : 0;

  SpelStatus status = SPEL_STATUS_NOT_IMPLEMENTED;
  if (backend->compute_ops.mean) {
    RECORD_FUNCTION("spel::mean", {});
    status = backend->compute_ops.mean(
        &self_desc, dim_ptr, ndims, keepdim, &out_desc);
    LOG(INFO) << "[torch_spel] Called mean.out for SPEL device, return code: "
              << status;
    if (status == SPEL_STATUS_SUCCESS) {
      return out;
    } else if (status == SPEL_STATUS_NOT_IMPLEMENTED) {
      LOG(INFO)
          << "[torch_spel] mean.out operation or tensor dtype is not supported for this spel backend, falling back to CPU";
    } else {
      TORCH_CHECK(false, "mean failed for spel backend")
    }
  }

  LOG(INFO) << "[torch_spel] Using cpu fallback for mean.out";
  auto out_cpu = out.cpu();
  auto self_cpu = self.cpu();
  at::mean_out(out_cpu, self_cpu, dim, keepdim, dtype);
  at::native::spel::_copy_from(out_cpu, out, false);

  return out;
}

at::Tensor& wrapper_cat_out(
    const at::ITensorListRef& tensors,
    int64_t dim,
    at::Tensor& out) {
  LOG(INFO) << "[torch_spel] Calling SPEL cat.out";

  // Convert IListRef to vector for easier access and device checks
  auto tensors_vec = tensors.materialize();
  LOG(INFO) << "tensors vec size: " << tensors_vec.size();
  TORCH_CHECK(!tensors_vec.empty(), "cat expects non-empty tensor list");

  const at::Tensor& ref = tensors_vec[0];
  TORCH_CHECK(
      ref.device().is_privateuseone(),
      "Expected all tensors in the tensor list to concatenate to be on spel device");
  LOG(INFO) << "out size " << out.sizes() << "; out dim " << out.dim();
  TORCH_CHECK(
      out.device().is_privateuseone(),
      "Expected 'out' tensor to be on spel device");
  TORCH_CHECK(ref.device() == out.device());

  // Verify all tensors are on the same device
  for (const at::Tensor& tensor : tensors_vec) {
    TORCH_CHECK(
        tensor.device() == ref.device(),
        "Expected all tensors to be on the same device");
  }

  const c10::DeviceGuard device_guard(ref.device());

  const auto& backend =
      ::spel::device_lookup(static_cast<int>(ref.device().index())).backend;

  // Convert tensor array to SpelTensorDesc array
  // cat expects const SpelTensorDesc* const*, so we need an array of const
  // pointers
  std::vector<SpelTensorDesc> desc_list;
  desc_list.reserve(tensors_vec.size());
  std::vector<const SpelTensorDesc*> desc_ptrs;
  desc_ptrs.reserve(tensors_vec.size());
  for (const auto& tensor : tensors_vec) {
    desc_list.push_back(at::spel::compute::to_spel_tensor_desc(tensor));
    desc_ptrs.push_back(&desc_list.back());
  }

  SpelTensorDesc out_desc = at::spel::compute::to_spel_tensor_desc(out);

  SpelStatus status = SPEL_STATUS_NOT_IMPLEMENTED;
  if (backend->compute_ops.cat) {
    RECORD_FUNCTION("spel::cat", {});
    status = backend->compute_ops.cat(
        desc_ptrs.data(), tensors_vec.size(), dim, &out_desc);
    LOG(INFO) << "[torch_spel] Called cat.out for SPEL device, return code: "
              << status;
    if (status == SPEL_STATUS_SUCCESS) {
      return out;
    } else if (status == SPEL_STATUS_NOT_IMPLEMENTED) {
      LOG(INFO)
          << "[torch_spel] cat.out operation or tensor dtype is not supported for this spel backend, falling back to CPU";
    } else {
      TORCH_CHECK(false, "cat failed for spel backend")
    }
  }

  LOG(INFO) << "[torch_spel] Using cpu fallback for cat.out";
  std::vector<at::Tensor> cpu_tensors;
  for (const at::Tensor& spel_t : tensors_vec) {
    at::Tensor cpu_t = spel_t.cpu();
    LOG(INFO) << "cpu tensor shape " << cpu_t.sizes();

    cpu_tensors.push_back(cpu_t);
  }

  auto out_cpu = at::cat(cpu_tensors, dim);
  at::native::spel::_copy_from(out_cpu, out, false);

  return out;
}

at::Tensor& wrapper_div_out(
    const at::Tensor& self,
    const at::Tensor& other,
    at::Tensor& out) {
  LOG(INFO)
      << "[torch_spel] Calling SPEL div.out (reusing div_.Tensor for out variant)";
  // First copy self to out, then do in-place div on out
  at::native::spel::_copy_from(self, out, false);
  return wrapper_div__tensor(out, other);
}

at::Tensor& wrapper_div__tensor(at::Tensor& self, const at::Tensor& other) {
  LOG(INFO) << "[torch_spel] Calling SPEL div_.Tensor";
  TORCH_CHECK(self.device().is_privateuseone(), "Expected spel device");
  bool other_is_scalar_cpu = at::spel::compute::check_tensor_is_scalar(other);
  const c10::DeviceGuard device_guard(self.device());

  const auto& backend =
      ::spel::device_lookup(static_cast<int>(self.device().index())).backend;

  SpelTensorDesc self_desc = at::spel::compute::to_spel_tensor_desc(self);

  // other can be a CPU scalar tensor (0-dim) or a spel tensor
  SpelTensorDesc other_desc;

  if (!other_is_scalar_cpu) {
    TORCH_CHECK(
        self.device() == other.device(),
        "Expected all tensors to be on the same device");
  }

  // Convert other tensor to match self dtype if needed
  at::Tensor other_converted = other;
  if (other.dtype() != self.dtype()) {
    LOG(INFO) << "[torch_spel] Converting other tensor from " << other.dtype()
              << " to " << self.dtype();
    other_converted = other.to(self.dtype());
  }

  other_desc = at::spel::compute::to_spel_tensor_desc(other_converted);

  SpelStatus status = SPEL_STATUS_NOT_IMPLEMENTED;
  if (backend->compute_ops.div_) {
    RECORD_FUNCTION("spel::div_", {});
    status = backend->compute_ops.div_(&self_desc, &other_desc);
    LOG(INFO)
        << "[torch_spel] Called div_.Tensor for SPEL device, return code: "
        << status;
  }
  if (status == SPEL_STATUS_SUCCESS) {
    return self;
  } else if (status == SPEL_STATUS_NOT_IMPLEMENTED) {
    LOG(INFO)
        << "[torch_spel] div_ operation or tensor dtype is not supported for this spel backend, falling back to CPU";
  } else {
    TORCH_CHECK(false, "div_ failed for spel backend")
  }

  LOG(INFO) << "[torch_spel] Using cpu fallback for div_.Tensor";
  auto self_cpu = self.cpu();
  auto const other_cpu = other.cpu();
  auto cpu_result = at::div(self_cpu, other_cpu);
  at::native::spel::_copy_from(cpu_result, self, false);

  return self;
}

TORCH_LIBRARY_IMPL(aten, PrivateUse1, m) {
  // Compute operations - dispatch to backend or fallback to CPU
  m.impl("mm.out", &native::spel::wrapper_mm_out);
  m.impl("add.out", &native::spel::wrapper_add_out);
  m.impl("matmul.out", &native::spel::wrapper_matmul_out);
  m.impl("mul.out", &native::spel::wrapper_mul_out);
  m.impl("mean.out", &native::spel::wrapper_mean_out);
  m.impl("cat.out", &native::spel::wrapper_cat_out);
  m.impl("div.out", &native::spel::wrapper_div_out);
  m.impl("div_.Tensor", &native::spel::wrapper_div__tensor);
}

} // namespace at::native::spel

#include "Copy.h"

#include <runtime/SpelFunctions.h>
#include "SpelRegistry.h"

#include <ATen/ops/empty_strided.h>

namespace at::native::spel {

namespace {

void invoke_spel_memcpy(
    SpelBackendDescriptor const* backend,
    void* dst,
    const void* src,
    size_t nbytes,
    SpelMemcpyKind direction) {
  TORCH_CHECK(
      backend->memory_ops.spel_memcpy,
      "Backend ",
      backend->backend_name,
      " does not implement spel_memcpy");
  auto status = backend->memory_ops.spel_memcpy(dst, src, nbytes, direction);
  TORCH_CHECK(
      status == SPEL_STATUS_SUCCESS,
      "spel_memcpy failed: ",
      nbytes,
      " bytes, direction=",
      static_cast<int>(direction),
      ", backend=",
      backend->backend_name);
  c10::spel::record_copy(direction, static_cast<int64_t>(nbytes));
}

at::Tensor cpu_like(const at::Tensor& t) {
  return at::empty_strided(
      t.sizes(), t.strides(), t.options().device(at::kCPU));
}

// D2H-copy a SPEL tensor's full storage into a CPU byte buffer and return a
// CPU view over the staged bytes preserving sizes/strides/storage_offset.
// Full-storage transfer preserves any aliased bytes outside the logical view.
// The staging buffer is kept alive by the returned view's storage refcount.
at::Tensor stage_to_cpu(
    const at::Tensor& device_tensor,
    SpelBackendDescriptor const* backend) {
  const auto storage_nbytes = device_tensor.storage().nbytes();
  auto staging = at::empty(
      {static_cast<int64_t>(storage_nbytes)},
      at::TensorOptions().dtype(at::kByte).device(at::kCPU));
  {
    const c10::DeviceGuard guard(device_tensor.device());
    invoke_spel_memcpy(
        backend,
        staging.data_ptr(),
        device_tensor.storage().data(),
        storage_nbytes,
        SPEL_MEMCPY_D2H);
  }
  auto view = at::empty({0}, device_tensor.options().device(at::kCPU));
  view.set_(
      staging.storage(),
      device_tensor.storage_offset(),
      device_tensor.sizes(),
      device_tensor.strides());
  return view;
}

} // namespace

// Dispatches a copy between CPU and SPEL tensors (or between two SPEL tensors)
// through the backend's spel_memcpy primitive. All SPEL devices are treated as
// non-host-accessible: every non-trivial copy is staged through CPU.
//
// Accepted device combinations:
//   - CPU        -> SPEL[i]       (H2D)
//   - SPEL[i]    -> CPU           (D2H)
//   - SPEL[i]    -> SPEL[i]       (D2D, same device)
//   - SPEL[i]    -> SPEL[j], i!=j (cross-device, same backend only; staged
//                                  through CPU as D2H then H2D)
//
// Rejected:
//   - CPU <-> CPU          (should never reach PrivateUse1 dispatch)
//   - SPEL[i] -> SPEL[j] when the two indices resolve to different backends
//     (no portable way to move bytes between independent backends).
//
// non_blocking is currently ignored: SpelMemoryOps exposes no async memcpy.
at::Tensor _copy_from(
    const at::Tensor& self,
    const at::Tensor& dst,
    bool non_blocking) {
  TORCH_CHECK(self.defined(), "Source tensor (self) is not defined.");
  TORCH_CHECK(dst.defined(), "Destination tensor (dst) is not defined.");
  LOG(INFO) << "[torch_spel] Called _copy_from";

  (void)non_blocking;

  const bool self_is_spel = self.device().is_privateuseone();
  const bool dst_is_spel = dst.device().is_privateuseone();
  TORCH_CHECK(
      self_is_spel || self.is_cpu(),
      "_copy_from: source tensor must be on spel or cpu device");
  TORCH_CHECK(
      dst_is_spel || dst.is_cpu(),
      "_copy_from: destination tensor must be on spel or cpu device");
  TORCH_CHECK(
      self_is_spel || dst_is_spel,
      "_copy_from: at least one tensor must be on spel device");

  // Cache backend lookups to avoid redundant calls
  SpelBackendDescriptor const* self_backend = nullptr;
  SpelBackendDescriptor const* dst_backend = nullptr;
  if (self_is_spel) {
    self_backend =
        ::spel::device_lookup(static_cast<int>(self.device().index())).backend;
  }
  if (dst_is_spel) {
    dst_backend =
        ::spel::device_lookup(static_cast<int>(dst.device().index())).backend;
  }

  // Cross-device D2D is allowed only when both devices share a backend. Such
  // copies are routed through CPU in the slow path below; there is no direct
  // P2P primitive in the backend interface.
  if (self_is_spel && dst_is_spel && self.device() != dst.device()) {
    TORCH_CHECK(
        self_backend == dst_backend,
        "_copy_from: cross-device D2D copy between different backends is not supported (",
        self.device(),
        " [",
        self_backend->backend_name,
        "] -> ",
        dst.device(),
        " [",
        dst_backend->backend_name,
        "])");
  }

  if (self.numel() == 0) {
    return dst;
  }

  // Fast path: a single backend memcpy reproduces the exact byte image at the
  // destination. Take this path if it is a copy between d2d or h2d/d2h, same
  // dtype, and both contiguous (sizes match by the copy contract; contiguous
  // strides are determined by sizes).
  if (self.dtype() == dst.dtype() && self.is_contiguous() &&
      dst.is_contiguous()) {
    const auto* backend = self_is_spel ? self_backend : dst_backend;
    SpelMemcpyKind direction = SPEL_MEMCPY_D2D;
    if (self.is_cpu()) {
      direction = SPEL_MEMCPY_H2D;
    } else if (dst.is_cpu()) {
      direction = SPEL_MEMCPY_D2H;
    }
    const size_t nbytes =
        static_cast<size_t>(self.numel()) * self.element_size();
    const c10::DeviceGuard guard(self_is_spel ? self.device() : dst.device());
    LOG(INFO) << "[torch_spel] _copy_from fast path (direction="
              << static_cast<int>(direction) << ")";
    invoke_spel_memcpy(
        backend, dst.data_ptr(), self.data_ptr(), nbytes, direction);
    return dst;
  }

  LOG(INFO) << "[torch_spel] _copy_from slow path (CPU staging)";

  at::Tensor cpu_mid = self_is_spel ? stage_to_cpu(self, self_backend) : self;

  if (dst.is_cpu()) {
    at::native::copy_(
        const_cast<at::Tensor&>(dst), cpu_mid, /*non_blocking=*/false);
    return dst;
  }

  // dst is on SPEL. Contiguous dst: allocate a fresh CPU buffer matching dst's
  // shape/dtype/strides, run copy_, then H2D the contiguous bytes. No D2H
  // pre-pull needed since no aliased bytes outside the view need preserving.
  if (dst.is_contiguous()) {
    auto cpu_dst = cpu_like(dst);
    at::native::copy_(cpu_dst, cpu_mid, /*non_blocking=*/false);
    const size_t dst_nbytes =
        static_cast<size_t>(dst.numel()) * dst.element_size();
    const c10::DeviceGuard guard(dst.device());
    invoke_spel_memcpy(
        dst_backend,
        dst.data_ptr(),
        cpu_dst.data_ptr(),
        dst_nbytes,
        SPEL_MEMCPY_H2D);
    return dst;
  }

  // Non-contiguous dst: round-trip the entire storage so bytes outside the
  // logical view are preserved.
  auto cpu_dst_view = stage_to_cpu(dst, dst_backend);
  at::native::copy_(cpu_dst_view, cpu_mid, /*non_blocking=*/false);
  const c10::DeviceGuard guard(dst.device());
  invoke_spel_memcpy(
      dst_backend,
      dst.storage().mutable_data(),
      cpu_dst_view.storage().data(),
      dst.storage().nbytes(),
      SPEL_MEMCPY_H2D);
  return dst;
}

at::Tensor _copy_from_and_resize(
    const at::Tensor& self,
    const at::Tensor& dst) {
  at::native::resize_(dst, self.sizes(), std::nullopt);
  return at::native::copy_(const_cast<at::Tensor&>(dst), self, false);
}

} // namespace at::native::spel

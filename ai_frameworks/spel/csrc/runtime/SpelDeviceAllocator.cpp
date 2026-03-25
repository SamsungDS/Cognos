#include "SpelDeviceAllocator.h"
#include "SpelFunctions.h"
#include "SpelRegistry.h"

#include <c10/util/Exception.h>
#include <c10/util/irange.h>

using namespace c10::CachingAllocator;

namespace c10::spel {

constexpr size_t kAggregate = static_cast<size_t>(StatType::AGGREGATE);

DeviceMemoryAllocator::DeviceMemoryAllocator(c10::DeviceIndex device_index)
    : device_index_(device_index) {}

void* DeviceMemoryAllocator::malloc(size_t nbytes) {
  if (nbytes == 0) {
    return nullptr;
  }

  // Get backend for this device
  const auto& mapping = ::spel::device_lookup(static_cast<int>(device_index_));
  SpelBackendDescriptor const* backend = mapping.backend;
  int local_device_idx = mapping.local_idx;

  void* data = nullptr;
  auto status = backend->memory_ops.spel_malloc(&data, nbytes);
  TORCH_CHECK(
      status == SPEL_STATUS_SUCCESS && data != nullptr,
      "Failed to allocate ",
      nbytes,
      " bytes on spel device ",
      device_index_,
      " (backend: ",
      backend->backend_name,
      ", local device: ",
      local_device_idx,
      "). ",
      "Allocated: ",
      stats_.allocated_bytes[kAggregate].current.load(),
      " bytes, ",
      "Reserved: ",
      stats_.reserved_bytes[kAggregate].current.load(),
      " bytes");

  // Lock-free stats update using atomics
  stats_.allocated_bytes[kAggregate].increase(nbytes);
  stats_.reserved_bytes[kAggregate].increase(nbytes);
  stats_.num_device_alloc.fetch_add(1);

  return data;
}

void DeviceMemoryAllocator::free(void* ptr, size_t nbytes) {
  if (!ptr) {
    return;
  }

  // Get backend for this device
  const auto& mapping = ::spel::device_lookup(static_cast<int>(device_index_));
  SpelBackendDescriptor const* backend = mapping.backend;

  SpelStatus ret = backend->memory_ops.spel_free(ptr);
  if (ret == SPEL_STATUS_SUCCESS) {
    // Lock-free stats update using atomics
    // If nbytes is provided, update byte counters
    if (nbytes > 0) {
      stats_.allocated_bytes[kAggregate].decrease(nbytes);
      stats_.reserved_bytes[kAggregate].decrease(nbytes);
    }
    stats_.num_device_free.fetch_add(1);
  } else {
    TORCH_WARN(
        "Backend free failed for pointer ",
        ptr,
        " on device ",
        device_index_,
        ". Return code: ",
        ret)
  }
}

c10::CachingDeviceAllocator::DeviceStats DeviceMemoryAllocator::getStats() {
  return stats_.toDeviceStats();
}

void DeviceMemoryAllocator::resetAccumulatedStats() {
  stats_.resetAccumulated();
}

void DeviceMemoryAllocator::resetPeakStats() {
  stats_.resetPeak();
}

namespace {

// Global allocator instance registered with PyTorch
SpelDeviceAllocator g_allocator;

/**
 * @brief Custom deleter for Spel memory, called when DataPtr is destroyed.
 */
void deleteSpelMemory(void* ctx) {
  if (!ctx) {
    return;
  }

  // Extract the AllocationContext that was embedded in the DataPtr
  auto* alloc_ctx = static_cast<AllocationContext*>(ctx);
  void* raw_ptr = alloc_ctx->raw_ptr;
  size_t nbytes = alloc_ctx->nbytes;
  c10::DeviceIndex device_index = alloc_ctx->device_index;

  // Free through the per-device allocator to update statistics properly
  g_allocator.freeMemoryOnDevice(device_index, raw_ptr, nbytes);

  // Delete the AllocationContext struct itself
  delete alloc_ctx;
}

} // namespace

SpelDeviceAllocator::SpelDeviceAllocator() {
  // Don't initialize device_allocators_ here - do it lazily
  // to avoid calling device_count() before backends are initialized
}

void SpelDeviceAllocator::ensure_initialized() {
  std::call_once(init_flag_, [this]() {
    auto const& reg = ::spel::get_spel_registry();
    TORCH_CHECK(
        reg.is_initialized(),
        "SPEL registry not initialized. "
        "Ensure 'import torch_spel' has been called before using the device.");
    const auto total = reg.device_count();
    device_allocators_.resize(static_cast<size_t>(total));
    for (const auto i : c10::irange(total)) {
      device_allocators_[i] = std::make_unique<DeviceMemoryAllocator>(i);
    }
  });
}

at::DataPtr SpelDeviceAllocator::allocate(size_t nbytes) {
  ensure_initialized();

  auto current_device_index = static_cast<int>(c10::spel::current_device());

  auto curr_device = c10::Device(
      c10::DeviceType::PrivateUse1,
      static_cast<c10::DeviceIndex>(current_device_index));

  void* data = nullptr;
  AllocationContext* ctx = nullptr;

  if (nbytes > 0) {
    // Allocate memory via device-specific allocator
    data = device_allocators_[current_device_index]->malloc(nbytes);

    // Create AllocationContext and embed it in the DataPtr
    // The context will be passed to the deleter when DataPtr is destroyed
    ctx = new AllocationContext(
        data, static_cast<c10::DeviceIndex>(current_device_index), nbytes);
  }

  // DataPtr takes ownership of ctx via the custom deleter
  // When the DataPtr is destroyed, deleteSpelMemory(ctx) will be called
  return {data, ctx, &deleteSpelMemory, curr_device};
}

at::DeleterFnPtr SpelDeviceAllocator::raw_deleter() const {
  return &deleteSpelMemory;
}

/**
 * copy_data is only called explicitly when cloning a tensor, meaning
 * we can assume the device type/index is the same when copy_data is
 * called. Eventually, we can add a check for pointer device properties
 * to be safe.
 */
void SpelDeviceAllocator::copy_data(
    void* dest,
    const void* src,
    std::size_t count) const {
  // Get backend for destination device
  auto const& registry = ::spel::get_spel_registry();
  const auto& mapping =
      registry.lookup(static_cast<int>(c10::spel::current_device()));
  SpelBackendDescriptor const* backend = mapping.backend;

  if (backend->memory_ops.spel_memcpy) {
    // copy_data is only used for device-to-device copy
    auto status =
        backend->memory_ops.spel_memcpy(dest, src, count, SPEL_MEMCPY_D2D);
    TORCH_CHECK(
        status == SPEL_STATUS_SUCCESS,
        "Failed to copy ",
        count,
        " bytes on spel device (backend: ",
        backend->backend_name,
        ")");
  } else {
    TORCH_CHECK(
        false,
        "Backend ",
        backend->backend_name,
        " does not implement spel_memcpy");
  }
}

bool SpelDeviceAllocator::initialized() {
  return !device_allocators_.empty();
}

void SpelDeviceAllocator::freeMemory(void* ptr) {
  // This method is no longer needed with the context-based approach.
  // The AllocationContext embedded in the DataPtr handles deallocation
  // when the DataPtr is destroyed via the custom deleter.
  // Kept for API compatibility only.
  if (!ptr) {
    return;
  }
  TORCH_WARN(
      "freeMemory() called directly - this is deprecated. ",
      "The DataPtr deleter handles deallocation automatically.")
}

void SpelDeviceAllocator::freeMemoryOnDevice(
    c10::DeviceIndex device_index,
    void* ptr,
    size_t nbytes) {
  ensure_initialized();
  device_allocators_[device_index]->free(ptr, nbytes);
}

c10::CachingDeviceAllocator::DeviceStats SpelDeviceAllocator::getDeviceStats(
    c10::DeviceIndex device) {
  ensure_initialized();
  return device_allocators_[device]->getStats();
}

void SpelDeviceAllocator::resetAccumulatedStats(c10::DeviceIndex device) {
  ensure_initialized();
  device_allocators_[device]->resetAccumulatedStats();
}

void SpelDeviceAllocator::resetPeakStats(c10::DeviceIndex device) {
  ensure_initialized();
  device_allocators_[device]->resetPeakStats();
}

void SpelDeviceAllocator::emptyCache(MempoolId_t mempool_id) {
  // Spel doesn't implement caching yet
  // TODO: When caching is implemented, release all free blocks here
}

void SpelDeviceAllocator::recordStream(const DataPtr& ptr, c10::Stream stream) {
  // Spel doesn't track stream usage yet
  // TODO: When stream support is added, track which streams are using this
  // pointer
}

// ============ Global Registration ============

REGISTER_ALLOCATOR(c10::DeviceType::PrivateUse1, &g_allocator);

} // namespace c10::spel

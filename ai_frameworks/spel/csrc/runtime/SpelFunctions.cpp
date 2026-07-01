#include <ATen/core/ATenGeneral.h>
#include <c10/util/Exception.h>

#include <iostream>
#include "SpelFunctions.h"
#include "SpelRegistry.h"

namespace c10::spel {

SPEL_EXPORT DeviceIndex device_count() noexcept {
  // initialize number of devices only once
  static int count = []() {
    try {
      auto const& registry = ::spel::get_spel_registry();
      auto result = registry.device_count();
      TORCH_CHECK(
          result <= std::numeric_limits<DeviceIndex>::max(),
          "Too many devices, DeviceIndex overflowed");
      return result;
    } catch (const Error& ex) {
      // We don't want to fail, but still log the warning
      // msg() returns the message without the stack trace
      TORCH_WARN("Device initialization: ", ex.msg())
      return 0;
    }
  }();
  return static_cast<DeviceIndex>(count);
}

SPEL_EXPORT DeviceIndex current_device() {
  auto const& registry = ::spel::get_spel_registry();
  return static_cast<DeviceIndex>(registry.get_current_global_device());
}

// LITERALINCLUDE START: SPEL set_device FUNCTION
SPEL_EXPORT void set_device(DeviceIndex device) {
  check_device_index(device);
  auto& registry = ::spel::get_spel_registry();
  registry.set_current_global_device(static_cast<int>(device));
}
// LITERALINCLUDE END: SPEL set_device FUNCTION

SPEL_EXPORT std::string get_spel_backend_name(DeviceIndex device) {
  check_device_index(device);
  auto const& registry = ::spel::get_spel_registry();
  return registry.backend_name_for_device(static_cast<int>(device));
}

SPEL_EXPORT DeviceIndex ExchangeDevice(DeviceIndex device) {
  auto& registry = ::spel::get_spel_registry();
  auto current = static_cast<DeviceIndex>(registry.get_current_global_device());

  if (device != current) {
    registry.set_current_global_device(static_cast<int>(device));
  }

  return current;
}

SPEL_EXPORT DeviceIndex maybe_exchange_device(DeviceIndex to_device) {
  check_device_index(to_device);
  return ExchangeDevice(to_device);
}

SPEL_EXPORT void set_profiling_enabled(bool enabled) {
  auto const& registry = ::spel::get_spel_registry();
  const int count = registry.device_count();
  for (int global = 0; global < count; ++global) {
    const auto& mapping = registry.lookup(global);
    const SpelProfilerOps& ops = mapping.backend->profiler_ops;
    if (ops.prof_set_enabled != nullptr) {
      ops.prof_set_enabled(mapping.local_idx, enabled ? 1 : 0);
    }
  }
}

struct CopyStatsAtomics {
  mutable std::atomic<int64_t> h2d_count{0};
  mutable std::atomic<int64_t> d2h_count{0};
  mutable std::atomic<int64_t> d2d_count{0};
  mutable std::atomic<int64_t> h2d_bytes{0};
  mutable std::atomic<int64_t> d2h_bytes{0};
  mutable std::atomic<int64_t> d2d_bytes{0};
};

inline const CopyStatsAtomics g_copy_stats;

SPEL_EXPORT void record_copy(SpelMemcpyKind direction, int64_t nbytes) {
  switch (direction) {
    case SPEL_MEMCPY_H2D:
      g_copy_stats.h2d_count.fetch_add(1, std::memory_order_relaxed);
      g_copy_stats.h2d_bytes.fetch_add(nbytes, std::memory_order_relaxed);
      break;
    case SPEL_MEMCPY_D2H:
      g_copy_stats.d2h_count.fetch_add(1, std::memory_order_relaxed);
      g_copy_stats.d2h_bytes.fetch_add(nbytes, std::memory_order_relaxed);
      break;
    case SPEL_MEMCPY_D2D:
      g_copy_stats.d2d_count.fetch_add(1, std::memory_order_relaxed);
      g_copy_stats.d2d_bytes.fetch_add(nbytes, std::memory_order_relaxed);
      break;
  }
}

SPEL_EXPORT CopyStatsSnapshot get_copy_stats() {
  return {
      g_copy_stats.h2d_count.load(std::memory_order_relaxed),
      g_copy_stats.d2h_count.load(std::memory_order_relaxed),
      g_copy_stats.d2d_count.load(std::memory_order_relaxed),
      g_copy_stats.h2d_bytes.load(std::memory_order_relaxed),
      g_copy_stats.d2h_bytes.load(std::memory_order_relaxed),
      g_copy_stats.d2d_bytes.load(std::memory_order_relaxed),
  };
}

SPEL_EXPORT void reset_copy_stats() {
  g_copy_stats.h2d_count.store(0, std::memory_order_relaxed);
  g_copy_stats.d2h_count.store(0, std::memory_order_relaxed);
  g_copy_stats.d2d_count.store(0, std::memory_order_relaxed);
  g_copy_stats.h2d_bytes.store(0, std::memory_order_relaxed);
  g_copy_stats.d2h_bytes.store(0, std::memory_order_relaxed);
  g_copy_stats.d2d_bytes.store(0, std::memory_order_relaxed);
}

} // namespace c10::spel

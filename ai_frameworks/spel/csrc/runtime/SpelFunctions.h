#pragma once

#include <c10/core/Device.h>
#include <c10/macros/Macros.h>

#include <include/Macros.h>
#include <include/spel_backend_interface.h>

#include <atomic>
#include <limits>

namespace c10::spel {

struct CopyStatsSnapshot {
  int64_t h2d_count{0};
  int64_t d2h_count{0};
  int64_t d2d_count{0};
  int64_t h2d_bytes{0};
  int64_t d2h_bytes{0};
  int64_t d2d_bytes{0};
};

SPEL_EXPORT void record_copy(SpelMemcpyKind direction, int64_t nbytes);
SPEL_EXPORT CopyStatsSnapshot get_copy_stats();
SPEL_EXPORT void reset_copy_stats();

SPEL_EXPORT DeviceIndex device_count() noexcept;
SPEL_EXPORT DeviceIndex current_device();
SPEL_EXPORT void set_device(DeviceIndex device);
SPEL_EXPORT std::string get_spel_backend_name(DeviceIndex device);
SPEL_EXPORT DeviceIndex maybe_exchange_device(DeviceIndex to_device);

SPEL_EXPORT DeviceIndex ExchangeDevice(DeviceIndex device);

// Toggles backend profiler collection across every device of every backend
// (calls profiler_ops.prof_set_enabled where present). Backends without a
// profiler_ops table are skipped — they run in host-clock degraded mode.
SPEL_EXPORT void set_profiling_enabled(bool enabled);

static inline void check_device_index(int64_t device) {
  TORCH_CHECK(
      device >= 0 && device < c10::spel::device_count(),
      "The device index is out of range. It must be in [0, ",
      static_cast<int>(c10::spel::device_count()),
      "), but got ",
      static_cast<int>(device),
      ".");
}

} // namespace c10::spel

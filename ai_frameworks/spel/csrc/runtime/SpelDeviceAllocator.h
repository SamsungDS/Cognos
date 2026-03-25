#pragma once

#include <ATen/core/ATenGeneral.h>
#include <c10/core/Allocator.h>
#include <c10/core/CachingDeviceAllocator.h>
#include <c10/core/Device.h>
#include <c10/util/flat_hash_map.h>

#include <array>
#include <atomic>
#include <memory>
#include <mutex>
#include <vector>

extern "C" {
#include <include/spel_backend_interface.h>
}

namespace c10::spel {

/**
 * @brief Lock-free statistics tracking using atomic operations.
 *
 * This struct tracks a single memory statistic with three metrics:
 * - current: The current value (e.g., bytes currently allocated)
 * - peak: The maximum value observed since the last resetPeak() call
 * - accumulated: The total sum of all allocations since the last reset() call
 *
 * Why lock-free? The allocator is called from multiple threads during tensor
 * allocation/deallocation. Using mutexes would add significant overhead to
 * hot paths. Atomic operations provide thread-safety with minimal performance
 * impact.
 *
 * The compare_exchange_weak loop in increase() ensures peak is updated
 * atomically without requiring a lock. This is a standard lock-free pattern
 * for maintaining a maximum value under concurrent updates.
 */
struct AtomicStat {
  /// Current value of the statistic (e.g., bytes currently allocated)
  std::atomic<int64_t> current{0};
  /// Peak value observed since last resetPeak()
  std::atomic<int64_t> peak{0};
  /// Total accumulated value since last resetAccumulated()
  std::atomic<int64_t> accumulated{0};

  /**
   * @brief Increment the statistic when memory is allocated.
   *
   * Updates current and accumulated counters, and attempts to update peak
   * if the new current value exceeds the old peak. The compare_exchange_weak
   * loop handles the race condition where another thread might update peak
   * between our load and store operations.
   *
   * @param delta The number of bytes being allocated
   */
  void increase(int64_t delta) {
    current.fetch_add(delta, std::memory_order_relaxed);
    accumulated.fetch_add(delta, std::memory_order_relaxed);
    int64_t old_peak = peak.load();
    int64_t new_peak = current.load();
    while (new_peak > old_peak &&
           !peak.compare_exchange_weak(old_peak, new_peak)) {
      // If we get here, the compare-and-swap failed because another thread
      // updated peak in between. The CAS operation wrote the actual current
      // peak value back into old_peak, so we just loop and retry.
    }
  }

  /**
   * @brief Decrement the statistic when memory is freed.
   *
   * Only updates the current counter. Peak and accumulated are not modified
   * on free because:
   * - Peak represents the highest allocation level reached (historical max)
   * - Accumulated represents total bytes allocated over time (not net)
   *
   * @param delta The number of bytes being freed
   */
  void decrease(int64_t delta) {
    current.fetch_sub(delta, std::memory_order_relaxed);
  }

  /**
   * @brief Reset the accumulated counter to zero.
   *
   * Used when the user wants to start measuring from a fresh point in time
   * (e.g., after a benchmark setup phase). Does not affect current or peak.
   */
  void reset_accumulated() {
    accumulated.store(0);
  }

  /**
   * @brief Reset the peak to the current value.
   *
   * Used when the user wants to measure peak usage for a new phase of
   * execution. The peak is set to current (not zero) because any future
   * increase() call will immediately update it if allocations grow.
   */
  void reset_peak() {
    peak.store(current.load());
  }
};

constexpr size_t kNumStatTypes =
    static_cast<size_t>(c10::CachingDeviceAllocator::StatType::NUM_TYPES);

/**
 * @brief Lock-free container for all device memory allocator statistics.
 */
struct AtomicDeviceStats {
  std::array<AtomicStat, kNumStatTypes> allocated_bytes{{}};
  std::array<AtomicStat, kNumStatTypes> reserved_bytes{{}};
  std::array<AtomicStat, kNumStatTypes> active_bytes{{}};
  std::array<AtomicStat, kNumStatTypes> inactive_split_bytes{{}};
  std::array<AtomicStat, kNumStatTypes> requested_bytes{{}};

  std::atomic<int64_t> num_device_alloc{0};
  std::atomic<int64_t> num_device_free{0};
  std::atomic<int64_t> num_alloc_retries{0};
  std::atomic<int64_t> num_ooms{0};
  std::atomic<int64_t> num_sync_all_streams{0};
  AtomicStat oversize_allocations;
  AtomicStat oversize_segments;

  c10::CachingDeviceAllocator::DeviceStats toDeviceStats() const {
    c10::CachingDeviceAllocator::DeviceStats stats;

    for (const auto i : c10::irange(kNumStatTypes)) {
      stats.allocated_bytes[i].current = allocated_bytes[i].current.load();
      stats.allocated_bytes[i].peak = allocated_bytes[i].peak.load();
      stats.allocated_bytes[i].allocated =
          allocated_bytes[i].accumulated.load();

      stats.reserved_bytes[i].current = reserved_bytes[i].current.load();
      stats.reserved_bytes[i].peak = reserved_bytes[i].peak.load();
      stats.reserved_bytes[i].allocated = reserved_bytes[i].accumulated.load();

      stats.active_bytes[i].current = active_bytes[i].current.load();
      stats.active_bytes[i].peak = active_bytes[i].peak.load();
      stats.active_bytes[i].allocated = active_bytes[i].accumulated.load();

      stats.inactive_split_bytes[i].current =
          inactive_split_bytes[i].current.load();
      stats.inactive_split_bytes[i].peak = inactive_split_bytes[i].peak.load();
      stats.inactive_split_bytes[i].allocated =
          inactive_split_bytes[i].accumulated.load();

      stats.requested_bytes[i].current = requested_bytes[i].current.load();
      stats.requested_bytes[i].peak = requested_bytes[i].peak.load();
      stats.requested_bytes[i].allocated =
          requested_bytes[i].accumulated.load();
    }

    stats.num_device_alloc = num_device_alloc.load();
    stats.num_device_free = num_device_free.load();
    stats.num_alloc_retries = num_alloc_retries.load();
    stats.num_ooms = num_ooms.load();
    stats.num_sync_all_streams = num_sync_all_streams.load();
    stats.oversize_allocations.current = oversize_allocations.current.load();
    stats.oversize_allocations.peak = oversize_allocations.peak.load();
    stats.oversize_allocations.allocated =
        oversize_allocations.accumulated.load();
    stats.oversize_segments.current = oversize_segments.current.load();
    stats.oversize_segments.peak = oversize_segments.peak.load();
    stats.oversize_segments.allocated = oversize_segments.accumulated.load();

    return stats;
  }

  void resetAccumulated() {
    for (const auto i : c10::irange(kNumStatTypes)) {
      allocated_bytes[i].reset_accumulated();
      reserved_bytes[i].reset_accumulated();
      active_bytes[i].reset_accumulated();
      inactive_split_bytes[i].reset_accumulated();
      requested_bytes[i].reset_accumulated();
    }
    num_alloc_retries.store(0);
    num_ooms.store(0);
    num_sync_all_streams.store(0);
    num_device_alloc.store(0);
    num_device_free.store(0);
  }

  void resetPeak() {
    for (const auto i : c10::irange(kNumStatTypes)) {
      allocated_bytes[i].reset_peak();
      reserved_bytes[i].reset_peak();
      active_bytes[i].reset_peak();
      inactive_split_bytes[i].reset_peak();
      requested_bytes[i].reset_peak();
    }
    oversize_allocations.reset_peak();
    oversize_segments.reset_peak();
  }
};

/**
 * @brief Allocation metadata embedded in PyTorch's DataPtr for lock-free
 * deallocation.
 */
struct AllocationContext {
  void* raw_ptr;
  c10::DeviceIndex device_index;
  size_t nbytes;

  AllocationContext(void* ptr, c10::DeviceIndex idx, size_t size)
      : raw_ptr(ptr), device_index(idx), nbytes(size) {}
};

class DeviceMemoryAllocator {
 public:
  explicit DeviceMemoryAllocator(c10::DeviceIndex device_index);

  DeviceMemoryAllocator(const DeviceMemoryAllocator&) = delete;
  DeviceMemoryAllocator& operator=(const DeviceMemoryAllocator&) = delete;

  void* malloc(size_t nbytes);

  void free(void* ptr, size_t nbytes = 0);

  c10::CachingDeviceAllocator::DeviceStats getStats();

  void resetAccumulatedStats();

  void resetPeakStats();

 private:
  c10::DeviceIndex device_index_;
  AtomicDeviceStats stats_;
};

class SpelDeviceAllocator final : public c10::DeviceAllocator {
 public:
  SpelDeviceAllocator();

  at::DataPtr allocate(size_t nbytes) override;
  at::DeleterFnPtr raw_deleter() const override;
  void copy_data(void* dest, const void* src, std::size_t count) const final;

  bool initialized() override;
  void emptyCache(MempoolId_t mempool_id = {0, 0}) override;
  void recordStream(const DataPtr& ptr, c10::Stream stream) override;
  c10::CachingDeviceAllocator::DeviceStats getDeviceStats(
      c10::DeviceIndex device) override;
  void resetAccumulatedStats(c10::DeviceIndex device) override;
  void resetPeakStats(c10::DeviceIndex device) override;

  void freeMemory(void* ptr);

  void freeMemoryOnDevice(
      c10::DeviceIndex device_index,
      void* ptr,
      size_t nbytes);

 private:
  void ensure_initialized();
  std::once_flag init_flag_;

  std::vector<std::unique_ptr<DeviceMemoryAllocator>> device_allocators_;
};

} // namespace c10::spel

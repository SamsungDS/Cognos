#include <gtest/gtest.h>

#include <cstring>
#include <vector>

#include <csrc/SpelBackendInit.h>
#include <csrc/SpelRegistry.h>
#include <csrc/runtime/SpelDeviceAllocator.h>
#include <csrc/runtime/SpelFunctions.h>

#include "mock_backends/failure_backend.h"
#include "mock_backends/mock_backend.h"

static SpelBackendDescriptor g_mock_desc;
static SpelBackendDescriptor g_fail_desc;
static SpelBackendDescriptor g_free_fail_desc;

// Helper to find the first device for a given backend name
int find_device_for_backend(const std::string& backend_name) {
  const auto& registry = ::spel::get_spel_registry();
  int device_count = registry.device_count();
  for (int i = 0; i < device_count; ++i) {
    if (registry.backend_name_for_device(i) == backend_name) {
      return i;
    }
  }
  return -1; // Not found
}

class AllocatorTest : public ::testing::Test {
 protected:
  static int mock_heap_device; // Device index for mock_heap backend
  static int mock_fail_device; // Device index for mock_fail backend
  static int mock_free_fail_device; // Device index for mock_free_fail backend

  // Helper to get allocator for a specific device
  static c10::spel::DeviceMemoryAllocator get_allocator_for_device(
      int device_idx) {
    return c10::spel::DeviceMemoryAllocator(device_idx);
  }

  static void SetUpTestSuite() {
    auto& reg = spel::get_spel_registry();
    if (!reg.is_initialized()) {
      g_mock_desc = spel::testing::make_heap_backend();
      reg.register_backend("mock_heap", &g_mock_desc);
      g_fail_desc = spel::testing::make_failing_backend("mock_fail");
      reg.register_backend("mock_fail", &g_fail_desc);
      g_free_fail_desc =
          spel::testing::make_free_failing_backend("mock_free_fail");
      reg.register_backend("mock_free_fail", &g_free_fail_desc);
      reg.initialize_backends();
    }
    // Find device indices for each backend dynamically
    mock_heap_device = find_device_for_backend("mock_heap");
    mock_fail_device = find_device_for_backend("mock_fail");
    mock_free_fail_device = find_device_for_backend("mock_free_fail");

    // Set default device to mock_heap
    if (mock_heap_device >= 0) {
      c10::spel::set_device(mock_heap_device);
    }
  }

  void SetUp() override {
    if (mock_heap_device >= 0) {
      c10::spel::set_device(mock_heap_device);
    }
  }

  // Helper to get backend for mock_heap device, this is the mock that actually
  // mallocs
  SpelBackendDescriptor const* get_backend() {
    const auto& registry = ::spel::get_spel_registry();
    const auto& mapping = registry.lookup(mock_heap_device);
    return mapping.backend;
  }

  // Helper to write pattern to device memory via H2D copy
  // (since spel_memset is not implemented by the backend)
  void write_pattern_to_device(void* ptr, uint8_t pattern, size_t count) {
    std::vector<uint8_t> host_buffer(count, pattern);

    const auto* backend = get_backend();
    if (backend->memory_ops.spel_memcpy) {
      // Direction H2D
      auto status = backend->memory_ops.spel_memcpy(
          ptr, host_buffer.data(), count, SPEL_MEMCPY_H2D);
      TORCH_CHECK(
          status == SPEL_STATUS_SUCCESS,
          "Failed to write pattern to device memory");
    } else {
      TORCH_CHECK(false, "Backend does not implement spel_memcpy");
    }
  }

  // Helper to verify device memory via D2H copy
  void verify_device_memory(
      const void* expected,
      const void* actual,
      size_t count) {
    std::vector<uint8_t> host_buffer(count);
    const auto* backend = get_backend();

    if (backend->memory_ops.spel_memcpy) {
      // Direction D2H
      auto status = backend->memory_ops.spel_memcpy(
          host_buffer.data(), actual, count, SPEL_MEMCPY_D2H);
      TORCH_CHECK(
          status == SPEL_STATUS_SUCCESS,
          "Failed to copy device memory for verification");
    } else {
      TORCH_CHECK(false, "Backend does not implement spel_memcpy");
    }

    // Compare with expected pattern
    std::vector<uint8_t> expected_buffer(count);
    std::memcpy(expected_buffer.data(), expected, count);
    EXPECT_EQ(host_buffer, expected_buffer);
  }
};

// Static member definitions
int AllocatorTest::mock_heap_device = -1;
int AllocatorTest::mock_fail_device = -1;
int AllocatorTest::mock_free_fail_device = -1;

// ── DeviceMemoryAllocator ──────────────────────────────────────────────

TEST_F(AllocatorTest, DeviceMemAlloc_ReturnsNonNull) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);
  void* ptr = alloc.malloc(1024);
  ASSERT_NE(ptr, nullptr);
  alloc.free(ptr);
}

TEST_F(AllocatorTest, DeviceMemAlloc_ZeroBytes_ReturnsNull) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);
  void* ptr = alloc.malloc(0);
  EXPECT_EQ(ptr, nullptr);
}

TEST_F(AllocatorTest, DeviceMemAlloc_StatsTracked) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);
  void* ptr = alloc.malloc(1024);

  auto stats = alloc.getStats();
  EXPECT_GT(stats.allocated_bytes[0].current, 0);
  EXPECT_EQ(stats.num_device_alloc, 1);
  EXPECT_EQ(stats.num_device_free, 0);

  alloc.free(ptr, 1024);

  stats = alloc.getStats();
  EXPECT_EQ(stats.allocated_bytes[0].current, 0);
  EXPECT_EQ(stats.num_device_alloc, 1);
  EXPECT_EQ(stats.num_device_free, 1);
}

TEST_F(AllocatorTest, DeviceMemAlloc_MultipleAllocations_StatsAccumulate) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);

  void* p1 = alloc.malloc(512);
  void* p2 = alloc.malloc(1024);

  auto stats = alloc.getStats();
  EXPECT_EQ(stats.num_device_alloc, 2);

  alloc.free(p1, 512);
  stats = alloc.getStats();
  EXPECT_EQ(stats.num_device_free, 1);
  EXPECT_GT(stats.allocated_bytes[0].current, 0); // p2 still allocated

  alloc.free(p2, 1024);
  stats = alloc.getStats();
  EXPECT_EQ(stats.num_device_free, 2);
  EXPECT_EQ(stats.allocated_bytes[0].current, 0);
}

TEST_F(AllocatorTest, DeviceMemAlloc_FreeNull_NoOp) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);
  alloc.free(nullptr); // Should not crash or change stats
  auto stats = alloc.getStats();
  EXPECT_EQ(stats.num_device_free, 0);
}

TEST_F(AllocatorTest, DeviceMemAlloc_ResetAccumulatedStats) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);
  void* ptr = alloc.malloc(1024);
  alloc.free(ptr);

  alloc.resetAccumulatedStats();
  auto stats = alloc.getStats();
  EXPECT_EQ(stats.num_device_alloc, 0);
  EXPECT_EQ(stats.num_device_free, 0);
}

TEST_F(AllocatorTest, DeviceMemAlloc_ResetPeakStats) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);
  void* ptr = alloc.malloc(4096);

  alloc.resetPeakStats();
  auto stats = alloc.getStats();
  // After reset, peak should be <= current (reset to current)
  EXPECT_LE(stats.allocated_bytes[0].peak, stats.allocated_bytes[0].current);

  alloc.free(ptr);
}

TEST_F(AllocatorTest, DeviceAllocInitialized) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);
  void* ptr = alloc.malloc(0);
  EXPECT_EQ(ptr, nullptr);
}

TEST_F(AllocatorTest, DeviceMemAlloc_ReturnsNull) {
  // Use mock_fail device which should fail on malloc
  ASSERT_GE(mock_fail_device, 0) << "mock_fail device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_fail_device);
  void* ptr;
  EXPECT_THROW(ptr = alloc.malloc(1024), c10::Error);
}

// ── SpelDeviceAllocator::copy_data ──────────────────────────────────
//
// These tests use the backend's memory operations directly to write/read
// device memory, avoiding PyTorch tensor operations that require full
// backend registration.

TEST_F(AllocatorTest, DeviceCopyData_FullCopy) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator inner(mock_heap_device);
  c10::spel::SpelDeviceAllocator device_alloc;
  constexpr size_t kSize = 256;
  constexpr uint8_t kPattern = 0xAB;

  void* src = inner.malloc(kSize);
  void* dst = inner.malloc(kSize);

  // Fill src with known pattern via H2D copy
  write_pattern_to_device(src, kPattern, kSize);

  // Copy data through copy_data (device-to-device)
  device_alloc.copy_data(dst, src, kSize);

  // Verify destination has the pattern via D2H copy
  std::vector<uint8_t> expected(kSize, kPattern);
  verify_device_memory(expected.data(), dst, kSize);

  inner.free(src);
  inner.free(dst);
}

TEST_F(AllocatorTest, DeviceCopyData_PartialCopy) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator inner(mock_heap_device);
  c10::spel::SpelDeviceAllocator device_alloc;
  constexpr size_t kSize = 256;
  constexpr size_t kCopyLen = 64;
  constexpr uint8_t kSrcPattern = 0xCD;
  constexpr uint8_t kDstPattern = 0x00;

  void* src = inner.malloc(kSize);
  void* dst = inner.malloc(kSize);

  // Fill src with 0xCD pattern
  write_pattern_to_device(src, kSrcPattern, kSize);

  // Fill dst with 0x00 pattern
  write_pattern_to_device(dst, kDstPattern, kSize);

  // Copy only the first kCopyLen bytes
  device_alloc.copy_data(dst, src, kCopyLen);

  // Verify: first kCopyLen bytes should be 0xCD, rest should be 0x00
  std::vector<uint8_t> expected(kSize, kDstPattern);
  std::fill(
      expected.begin(),
      expected.begin() + static_cast<long>(kCopyLen),
      kSrcPattern);
  verify_device_memory(expected.data(), dst, kSize);

  inner.free(src);
  inner.free(dst);
}

TEST_F(AllocatorTest, SpelDeviceAllocator_NotInitialize) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator inner(mock_heap_device);
  c10::spel::SpelDeviceAllocator device_alloc;

  EXPECT_FALSE(device_alloc.initialized());
}

TEST_F(AllocatorTest, SpelDeviceAllocator_FreeEmptyPtr) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator inner(mock_heap_device);
  c10::spel::SpelDeviceAllocator device_alloc;

  EXPECT_NO_THROW(device_alloc.freeMemory(nullptr));
}

// ── Free failure path tests ───────────────────────────────────────────

// Device mapping is determined dynamically by finding backend names:
// - mock_heap: succeeds on malloc and free
// - mock_fail: fails on malloc, free is noop
// - mock_free_fail: succeeds on malloc, fails on free

TEST_F(AllocatorTest, DeviceMemAlloc_FreeFailure_StatsNotUpdated) {
  // Use mock_free_fail device which is backed by the free-failing backend
  ASSERT_GE(mock_free_fail_device, 0) << "mock_free_fail device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_free_fail_device);
  void* ptr = alloc.malloc(1024);
  ASSERT_NE(ptr, nullptr);

  auto stats_before = alloc.getStats();
  EXPECT_EQ(stats_before.num_device_alloc, 1);
  EXPECT_EQ(stats_before.num_device_free, 0);

  // Free should fail but not crash; num_device_free should NOT be updated
  alloc.free(ptr, 1024);

  // Verify that num_device_free was NOT incremented (free failed)
  auto stats_after = alloc.getStats();
  EXPECT_EQ(stats_after.num_device_free, 0);
  // allocated_bytes should still show the allocation since free "failed"
  EXPECT_GT(stats_after.allocated_bytes[0].current, 0);
}

TEST_F(AllocatorTest, DeviceMemAlloc_FreeFailure_ReturnsErrorStatus) {
  ASSERT_GE(mock_free_fail_device, 0) << "mock_free_fail device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_free_fail_device);
  void* ptr = alloc.malloc(512);
  ASSERT_NE(ptr, nullptr);

  // The free operation should return without crashing
  // Statistics tracking should handle the error gracefully
  alloc.free(ptr, 512);

  // Verify that num_device_free was NOT incremented (free failed)
  auto stats = alloc.getStats();
  EXPECT_EQ(stats.num_device_free, 0);
}

TEST_F(AllocatorTest, DeviceMemAlloc_NullFree_DoesNotUpdateStats) {
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  c10::spel::DeviceMemoryAllocator alloc(mock_heap_device);

  auto stats_before = alloc.getStats();
  int64_t alloc_count_before = stats_before.num_device_alloc;
  int64_t free_count_before = stats_before.num_device_free;

  // Freeing null should be a no-op
  alloc.free(nullptr, 1024);

  auto stats_after = alloc.getStats();
  EXPECT_EQ(stats_after.num_device_alloc, alloc_count_before);
  EXPECT_EQ(stats_after.num_device_free, free_count_before);
}

TEST_F(AllocatorTest, DeviceMemAlloc_MixedSuccessAndFreeFailure) {
  // Test with both backends: mock_heap succeeds, mock_free_fail fails on free
  ASSERT_GE(mock_heap_device, 0) << "mock_heap device not found";
  ASSERT_GE(mock_free_fail_device, 0) << "mock_free_fail device not found";
  c10::spel::DeviceMemoryAllocator alloc_success(mock_heap_device);
  c10::spel::DeviceMemoryAllocator alloc_fail(mock_free_fail_device);

  void* ptr1 = alloc_success.malloc(256);
  void* ptr2 = alloc_fail.malloc(256);
  ASSERT_NE(ptr1, nullptr);
  ASSERT_NE(ptr2, nullptr);

  // Success path
  alloc_success.free(ptr1, 256);
  auto stats1 = alloc_success.getStats();
  EXPECT_EQ(stats1.num_device_free, 1);
  EXPECT_EQ(stats1.allocated_bytes[0].current, 0);

  // Failure path - free should fail but not crash
  alloc_fail.free(ptr2, 256);
  auto stats2 = alloc_fail.getStats();
  EXPECT_EQ(stats2.num_device_free, 0); // Not incremented on failure
}

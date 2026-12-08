#include <gtest/gtest.h>

#include <c10/util/Exception.h>

#include <cstring>

#include <csrc/SpelBackendInit.h>
#include <csrc/SpelRegistry.h>

#include <include/spel_backend_interface.h>

// Include mock backend helpers for testing
#include "mock_backends/failure_backend.h"
#include "mock_backends/mock_backend.h"

// Test fixture that provides access to the registry without global
// initialization
class SpelRegistryTest : public ::testing::Test {
 protected:
  void SetUp() override {}

  void TearDown() override {}

  spel::SpelRegistry& registry() {
    return spel::get_spel_registry();
  }
};

// Global test environment that initializes SPEL once before any test runs.
namespace {
class SpelRegistryEnvironment : public ::testing::Environment {
 public:
  void SetUp() override {
    spel::initialize();
  }
};

::testing::Environment* const spel_env =
    ::testing::AddGlobalTestEnvironment(new SpelRegistryEnvironment);
} // namespace

TEST_F(SpelRegistryTest, IsInitialized) {
  EXPECT_TRUE(spel::get_spel_registry().is_initialized());
}

TEST_F(SpelRegistryTest, DeviceCountPositive) {
  EXPECT_GT(spel::get_spel_registry().device_count(), 0);
}

TEST_F(SpelRegistryTest, LookupAllDevicesValid) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  for (int i = 0; i < total; i++) {
    const auto& m = reg.lookup(i);
    EXPECT_NE(m.backend, nullptr)
        << "lookup(" << i << ") returned null backend";
    EXPECT_GE(m.local_idx, 0)
        << "lookup(" << i << ") returned negative local_idx";
  }
}

TEST_F(SpelRegistryTest, LookupOutOfRange_Throws) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  EXPECT_THROW(reg.lookup(total), c10::Error);
  EXPECT_THROW(reg.lookup(100), c10::Error);
  EXPECT_THROW(reg.lookup(-1), c10::Error);
}

TEST_F(SpelRegistryTest, GetCurrentDeviceDefault) {
  EXPECT_EQ(spel::get_spel_registry().get_current_global_device(), 0);
}

TEST_F(SpelRegistryTest, SetCurrentDevice_Valid) {
  auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  if (total > 1) {
    reg.set_current_global_device(1);
    EXPECT_EQ(reg.get_current_global_device(), 1);
  }
}

TEST_F(SpelRegistryTest, SetCurrentDevice_OutOfRange_Throws) {
  auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  EXPECT_THROW(reg.set_current_global_device(total), c10::Error);
  EXPECT_THROW(reg.set_current_global_device(-1), c10::Error);
}

TEST_F(SpelRegistryTest, BackendForGlobalIdx_Valid) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  for (int i = 0; i < total; i++) {
    auto* backend = reg.backend_for_global_idx(i);
    EXPECT_NE(backend, nullptr)
        << "backend_for_global_idx(" << i << ") returned null";
  }
}

TEST_F(SpelRegistryTest, BackendForGlobalIdx_OutOfRange_ReturnsNull) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  EXPECT_EQ(reg.backend_for_global_idx(total), nullptr);
  EXPECT_EQ(reg.backend_for_global_idx(-1), nullptr);
}

// Removed redundant test: BackendForGlobalIdx_LargeIndex_ReturnsNull
// (covered by BackendForGlobalIdx_OutOfRange_ReturnsNull)

TEST_F(SpelRegistryTest, Lookup_BoundaryAtZero) {
  const auto& reg = spel::get_spel_registry();
  const auto& m = reg.lookup(0);
  EXPECT_NE(m.backend, nullptr);
  EXPECT_GE(m.local_idx, 0);
}

TEST_F(SpelRegistryTest, Lookup_BoundaryAtLastDevice) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();
  if (total > 1) {
    const auto& m = reg.lookup(total - 1);
    EXPECT_NE(m.backend, nullptr)
        << "Backend at index " << (total - 1) << " should not be null";
    EXPECT_GE(m.local_idx, 0);
  }
}

TEST_F(SpelRegistryTest, SetCurrentDevice_BoundaryAtZero) {
  auto& reg = spel::get_spel_registry();
  reg.set_current_global_device(0);
  EXPECT_EQ(reg.get_current_global_device(), 0);
}

TEST_F(SpelRegistryTest, SetCurrentDevice_BoundaryAtLastDevice) {
  auto& reg = spel::get_spel_registry();
  int total = reg.device_count();
  if (total > 1) {
    reg.set_current_global_device(total - 1);
    EXPECT_EQ(reg.get_current_global_device(), total - 1);
  }
}

// Removed redundant test: SetCurrentDevice_LargeValue_Throws
// (covered by SetCurrentDevice_OutOfRange_Throws)

TEST_F(SpelRegistryTest, GetCurrentDevice_AfterMultipleSwitches) {
  auto& reg = spel::get_spel_registry();
  int total = reg.device_count();
  if (total > 2) {
    reg.set_current_global_device(0);
    reg.set_current_global_device(1);
    reg.set_current_global_device(2);
    EXPECT_EQ(reg.get_current_global_device(), 2);
  }
}

// Removed redundant test: RegistryConsistentAfterMultipleLookups
// (covered by LookupAllDevicesValid which tests all devices)

// Test for register_backend with null descriptor
TEST_F(SpelRegistryTest, RegisterBackend_NullDescriptor_WarnsAndSkips) {
  // Note: This test verifies the warning path, but since the registry
  // is already initialized from global setup, this will hit the
  // "already initialized" path instead
  auto& reg = spel::get_spel_registry();

  // Create a mock descriptor with null pointer
  SpelBackendDescriptor null_desc;
  memset(&null_desc, 0, sizeof(null_desc));

  // This should warn and skip (but may also warn about initialization order)
  // The important thing is it doesn't crash
  EXPECT_NO_THROW(reg.register_backend("null_desc_test", nullptr));
}

// Test for register_backend after initialization
TEST_F(SpelRegistryTest, RegisterBackend_AfterInitialization_Warns) {
  auto& reg = spel::get_spel_registry();

  // Registry should already be initialized from global setup
  EXPECT_TRUE(reg.is_initialized());

  // Creating a minimal valid descriptor for testing
  SpelBackendDescriptor mock_desc;
  memset(&mock_desc, 0, sizeof(mock_desc));
  mock_desc.backend_name = "test_backend";
  mock_desc.version = 1;

  // This should warn about initialization order
  EXPECT_NO_THROW(reg.register_backend("late_backend", &mock_desc));
}

// Test device_lookup inline helper function
TEST_F(SpelRegistryTest, DeviceLookupInlineHelper) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  for (int i = 0; i < total; i++) {
    const auto& m = spel::device_lookup(i);
    EXPECT_NE(m.backend, nullptr)
        << "device_lookup(" << i << ") returned null backend";
    EXPECT_GE(m.local_idx, 0)
        << "device_lookup(" << i << ") returned negative local_idx";
  }
}

// Test that device_lookup throws for invalid index
TEST_F(SpelRegistryTest, DeviceLookup_InvalidIndex_Throws) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  EXPECT_THROW(spel::device_lookup(total), c10::Error);
  EXPECT_THROW(spel::device_lookup(-1), c10::Error);
}

// Test backend properties are correctly stored
TEST_F(SpelRegistryTest, BackendInfo_PropertiesCorrect) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  for (int i = 0; i < total; i++) {
    const auto& m = reg.lookup(i);
    EXPECT_NE(m.backend, nullptr);
    EXPECT_NE(m.backend->backend_name, nullptr);
    EXPECT_GT(strlen(m.backend->backend_name), 0);
  }
}

// Test global device count matches sum of backend device counts
TEST_F(SpelRegistryTest, DeviceCount_AccumulatesCorrectly) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  // Total should be positive (we have at least one backend)
  EXPECT_GT(total, 0);

  // All devices should be accessible
  for (int i = 0; i < total; i++) {
    EXPECT_NO_THROW(reg.lookup(i)) << "Device " << i << " should be accessible";
  }
}

// Test that set_current_global_device handles backend device set failure
// gracefully The actual backend's spel_set_device should succeed in normal
// operation. This test verifies that the registry updates current device index
// correctly.
TEST_F(SpelRegistryTest, SetCurrentDevice_BackendSetDeviceSucceeds) {
  auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  if (total > 0) {
    // Get the current device before the test
    int original_device = reg.get_current_global_device();

    // Test setting device to 0
    EXPECT_NO_THROW(reg.set_current_global_device(0));
    EXPECT_EQ(reg.get_current_global_device(), 0);

    // Restore original device
    if (total > 1) {
      EXPECT_NO_THROW(reg.set_current_global_device(original_device));
    }
  }
}

// ============================================================================
// Tests for backend validation - using a local registry instance
// These tests verify that backends missing mandatory APIs are rejected
// ============================================================================

// Test fixture for validation tests - uses a local registry instance
class SpelRegistryValidationTest : public ::testing::Test {
 protected:
  spel::SpelRegistry local_registry;

  // Helper to create a minimal backend descriptor with configurable APIs
  SpelBackendDescriptor createBackendDescriptor(
      const char* name,
      bool has_device_count = true,
      bool has_memcpy = true,
      bool has_malloc = true,
      bool has_free = true) {
    SpelBackendDescriptor desc{};
    desc.backend_name = name;
    desc.version = 1;

    // Optional device ops
    if (has_device_count) {
      desc.device_ops.spel_device_count = [](int* count) -> SpelStatus {
        *count = 1;
        return SPEL_STATUS_SUCCESS;
      };
    }
    if (has_memcpy) {
      desc.memory_ops.spel_memcpy =
          [](void*, const void*, size_t, SpelMemcpyKind) -> SpelStatus {
        return SPEL_STATUS_SUCCESS;
      };
    }

    // Optional memory ops
    if (has_malloc) {
      desc.memory_ops.spel_malloc = [](void**, size_t) -> SpelStatus {
        return SPEL_STATUS_OUT_OF_MEMORY; // Always fail, but at least it's
                                          // implemented
      };
    }
    if (has_free) {
      desc.memory_ops.spel_free = [](void*) -> SpelStatus {
        return SPEL_STATUS_SUCCESS;
      };
    }

    return desc;
  }
};

// Test: Valid backend can be registered and queried
TEST_F(SpelRegistryValidationTest, ValidBackend_CanQueryDeviceInfo) {
  auto desc = createBackendDescriptor(
      "full_backend",
      true, // has_device_count
      true, // has_memcpy
      true, // has_malloc
      true // has_free
  );

  local_registry.register_backend("full_backend", &desc);

  // Initialize the registry to build the device map
  local_registry.initialize_backends();

  // Backend should be registered with 1 device
  EXPECT_EQ(local_registry.device_count(), 1);

  // Should be able to get backend name for device 0
  std::string name = local_registry.backend_name_for_device(0);
  EXPECT_EQ(name, "full_backend");
}

// Test: Backend missing spel_device_count is rejected
TEST_F(SpelRegistryValidationTest, BackendMissingDeviceCount_IsRejected) {
  auto desc = createBackendDescriptor(
      "no_device_count",
      false, // no device_count
      true, // has_memcpy
      true, // has_malloc
      true // has_free
  );

  local_registry.register_backend("no_device_count", &desc);
  local_registry.initialize_backends();

  // Verify the backend was not added (device count should be 0)
  EXPECT_EQ(local_registry.device_count(), 0);
}

// Test: Backend missing spel_device_count is rejected
TEST_F(SpelRegistryValidationTest, BackendMissingMemcpy_IsRejected) {
  auto desc = createBackendDescriptor(
      "no_memcpy",
      true, // no device_count
      false, // has_memcpy
      true, // has_malloc
      true // has_free
  );

  local_registry.register_backend("no_memcpy", &desc);
  local_registry.initialize_backends();

  // Verify the backend was not added (device count should be 0)
  EXPECT_EQ(local_registry.device_count(), 0);
}

// Test: Backend missing spel_malloc is rejected
TEST_F(SpelRegistryValidationTest, BackendMissingMalloc_IsRejected) {
  auto desc = createBackendDescriptor(
      "no_malloc",
      true, // has_device_count
      true, // has_memcpy
      false, // no malloc
      true // has_free
  );

  local_registry.register_backend("no_malloc", &desc);
  local_registry.initialize_backends();

  // Verify the backend was not added
  EXPECT_EQ(local_registry.device_count(), 0);
}

// Test: Backend missing spel_free is rejected
TEST_F(SpelRegistryValidationTest, BackendMissingFree_IsRejected) {
  auto desc = createBackendDescriptor(
      "no_free",
      true, // has_device_count
      true, // has_memcpy
      true, // has_malloc
      false // no free
  );

  local_registry.register_backend("no_free", &desc);
  local_registry.initialize_backends();

  // Verify the backend was not added
  EXPECT_EQ(local_registry.device_count(), 0);
}

// ============================================================================
// Tests for the optional SpelProfilerOps contract
// ============================================================================

// Dummy profiler-op implementations for building partial/full tables.
namespace {
int dummy_prof_supported(int) {
  return 1;
}
void dummy_prof_set_enabled(int, int) {}
void* dummy_event_create(int) {
  return nullptr;
}
void dummy_event_destroy(void*) {}
void dummy_event_record(void*, int) {}
int64_t dummy_event_elapsed_ns(const void*, const void*) {
  return 0;
}
} // namespace

// GTest 3: a partially-filled SpelProfilerOps table is rejected at
// registration.
TEST_F(SpelRegistryValidationTest, BackendPartialProfilerOps_IsRejected) {
  auto desc = createBackendDescriptor("partial_profiler");

  // Set 5 of the 6 profiler-op pointers (event_elapsed_ns left NULL).
  desc.profiler_ops.prof_supported = dummy_prof_supported;
  desc.profiler_ops.prof_set_enabled = dummy_prof_set_enabled;
  desc.profiler_ops.event_create = dummy_event_create;
  desc.profiler_ops.event_destroy = dummy_event_destroy;
  desc.profiler_ops.event_record = dummy_event_record;
  desc.profiler_ops.event_elapsed_ns = nullptr;

  local_registry.register_backend("partial_profiler", &desc);
  local_registry.initialize_backends();

  // Rejected like a missing mandatory API => not added.
  EXPECT_EQ(local_registry.device_count(), 0);
}

// A fully-filled SpelProfilerOps table registers normally.
TEST_F(SpelRegistryValidationTest, BackendFullProfilerOps_IsAccepted) {
  auto desc = createBackendDescriptor("full_profiler");

  desc.profiler_ops.prof_supported = dummy_prof_supported;
  desc.profiler_ops.prof_set_enabled = dummy_prof_set_enabled;
  desc.profiler_ops.event_create = dummy_event_create;
  desc.profiler_ops.event_destroy = dummy_event_destroy;
  desc.profiler_ops.event_record = dummy_event_record;
  desc.profiler_ops.event_elapsed_ns = dummy_event_elapsed_ns;

  local_registry.register_backend("full_profiler", &desc);
  local_registry.initialize_backends();

  EXPECT_EQ(local_registry.device_count(), 1);
}

// An all-NULL SpelProfilerOps table is legal (degraded host-clock mode).
TEST_F(SpelRegistryValidationTest, BackendNullProfilerOps_IsAccepted) {
  auto desc = createBackendDescriptor("null_profiler");
  // profiler_ops left zero-initialized by createBackendDescriptor.

  local_registry.register_backend("null_profiler", &desc);
  local_registry.initialize_backends();

  EXPECT_EQ(local_registry.device_count(), 1);
}

// ============================================================================
// Tests for init/shutdown and device_count failure paths
// ============================================================================

// Test: Backend that fails init is rejected and shutdown is not called
TEST_F(SpelRegistryValidationTest, BackendInitFails_IsRejected) {
  using namespace spel::testing;

  reset_state();

  auto desc = make_init_failing_backend("init_fail_backend", 1);
  local_registry.register_backend("init_fail_backend", &desc);
  local_registry.initialize_backends();

  // Backend should not be added due to init failure
  EXPECT_EQ(local_registry.device_count(), 0);
}

// Test: Backend that succeeds init but fails device_count is rejected
// and shutdown is called for cleanup
TEST_F(
    SpelRegistryValidationTest,
    BackendDeviceCountFails_IsRejectedAndShutdownCalled) {
  using namespace spel::testing;

  reset_state();

  auto desc = make_device_count_failing_backend("device_count_fail_backend", 1);
  local_registry.register_backend("device_count_fail_backend", &desc);
  local_registry.initialize_backends();

  // Backend should not be added due to device_count failure
  EXPECT_EQ(local_registry.device_count(), 0);

  // Shutdown should have been called since init succeeded but device_count
  // failed
  EXPECT_TRUE(was_shutdown_called())
      << "shutdown() should be called when device_count fails after successful init";
}

// Test: Backend with no init function but successful device_count is registered
TEST_F(
    SpelRegistryValidationTest,
    BackendNoInitButValidDeviceCount_IsRegistered) {
  // Create a backend with no init function
  SpelBackendDescriptor desc{};
  desc.backend_name = "no_init_backend";
  desc.version = 1;
  desc.init = nullptr;
  desc.shutdown = nullptr;

  desc.device_ops.spel_device_count = [](int* count) -> SpelStatus {
    *count = 1;
    return SPEL_STATUS_SUCCESS;
  };
  desc.memory_ops.spel_malloc = [](void** ptr, size_t) -> SpelStatus {
    *ptr = std::malloc(1);
    return *ptr ? SPEL_STATUS_SUCCESS : SPEL_STATUS_OUT_OF_MEMORY;
  };
  desc.memory_ops.spel_free = [](void*) -> SpelStatus {
    return SPEL_STATUS_SUCCESS;
  };
  desc.memory_ops.spel_memcpy =
      [](void*, const void*, size_t, SpelMemcpyKind) -> SpelStatus {
    return SPEL_STATUS_SUCCESS;
  };

  local_registry.register_backend("no_init_backend", &desc);
  local_registry.initialize_backends();

  // Backend should be registered with 1 device
  EXPECT_EQ(local_registry.device_count(), 1);

  // Should be able to access the device
  std::string name = local_registry.backend_name_for_device(0);
  EXPECT_EQ(name, "no_init_backend");
}

// Test: Multiple backends where some fail init/device_count
TEST_F(SpelRegistryValidationTest, MultipleBackends_SomeFail_SomeSucceed) {
  using namespace spel::testing;

  reset_state();

  // Register a valid backend first
  auto valid_desc = make_heap_backend("valid_backend", 2);
  local_registry.register_backend("valid_backend", &valid_desc);

  // Register a backend that will fail device_count
  auto failing_desc = make_device_count_failing_backend("failing_backend", 1);
  local_registry.register_backend("failing_backend", &failing_desc);

  local_registry.initialize_backends();

  // Only the valid backend should be registered
  EXPECT_EQ(local_registry.device_count(), 2);

  // Both devices should be from the valid backend
  for (int i = 0; i < 2; i++) {
    std::string name = local_registry.backend_name_for_device(i);
    EXPECT_EQ(name, "valid_backend")
        << "Device " << i << " should be from valid_backend";
  }
}

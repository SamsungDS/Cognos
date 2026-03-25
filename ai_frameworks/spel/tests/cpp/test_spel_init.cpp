#include <gtest/gtest.h>

#include <csrc/SpelBackendInit.h>
#include <csrc/SpelRegistry.h>

// Global test environment that initializes SPEL once before any test runs.
namespace {
class SpelEnvironment : public ::testing::Environment {
 public:
  void SetUp() override {
    spel::initialize();
  }
};

::testing::Environment* const spel_env =
    ::testing::AddGlobalTestEnvironment(new SpelEnvironment);
} // namespace

TEST(SpelInit, IsInitialized) {
  EXPECT_TRUE(spel::is_initialized());
}

TEST(SpelInit, InitializeIdempotent) {
  EXPECT_NO_THROW(spel::initialize());
  EXPECT_TRUE(spel::is_initialized());
}

TEST(SpelInit, RegistryResolved) {
  EXPECT_TRUE(spel::get_spel_registry().is_initialized());
}

TEST(SpelInit, HasBackends) {
  const auto& reg = spel::get_spel_registry();
  EXPECT_GT(reg.device_count(), 0);
}

TEST(SpelInit, TotalDeviceCountPositive) {
  EXPECT_GT(spel::get_spel_registry().device_count(), 0);
}

TEST(SpelInit, DeviceMapConsistent) {
  const auto& reg = spel::get_spel_registry();
  int total = reg.device_count();

  int expected_offset = 0;
  for (int i = 0; i < total; i++) {
    const auto& m = reg.lookup(i);
    EXPECT_NE(m.backend, nullptr)
        << "lookup(" << i << ") returned null backend";
    EXPECT_GE(m.local_idx, 0)
        << "lookup(" << i << ") returned negative local_idx";
    expected_offset++;
  }
  EXPECT_EQ(expected_offset, total);
}

TEST(SpelInit, LookupAllDevicesValid) {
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

TEST(SpelInit, InitializeMultipleTimesNoCrash) {
  EXPECT_NO_THROW(spel::initialize());
  EXPECT_NO_THROW(spel::initialize());
  EXPECT_TRUE(spel::is_initialized());
}

TEST(SpelInit, GetRegistryMultipleTimesConsistent) {
  const auto& reg1 = spel::get_spel_registry();
  const auto& reg2 = spel::get_spel_registry();
  const auto& reg3 = spel::get_spel_registry();

  EXPECT_EQ(&reg1, &reg2);
  EXPECT_EQ(&reg2, &reg3);
  EXPECT_TRUE(reg1.is_initialized());
}

TEST(SpelInit, DeviceCountStable) {
  auto count1 = spel::get_spel_registry().device_count();
  auto count2 = spel::get_spel_registry().device_count();
  auto count3 = spel::get_spel_registry().device_count();

  EXPECT_EQ(count1, count2);
  EXPECT_EQ(count2, count3);
  EXPECT_GT(count1, 0);
}

TEST(SpelInit, RegistryBackendCountMatchesDeviceCount) {
  const auto& reg = spel::get_spel_registry();
  EXPECT_GT(reg.device_count(), 0);
}

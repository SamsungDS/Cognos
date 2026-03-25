#include <gtest/gtest.h>

#include <c10/util/Exception.h>

#include <csrc/SpelBackendInit.h>
#include <csrc/SpelRegistry.h>
#include <csrc/runtime/SpelFunctions.h>

class SpelFunctionsTest : public ::testing::Test {
 protected:
  void SetUp() override {
    spel::initialize();
    c10::spel::set_device(0);
  }
};

TEST_F(SpelFunctionsTest, DeviceCount_Positive) {
  EXPECT_GT(c10::spel::device_count(), 0);
}

TEST_F(SpelFunctionsTest, DeviceCount_MatchesRegistry) {
  auto count = static_cast<int>(c10::spel::device_count());
  EXPECT_EQ(count, spel::get_spel_registry().device_count());
}

TEST_F(SpelFunctionsTest, CurrentDevice_Default) {
  EXPECT_EQ(c10::spel::current_device(), 0);
}

TEST_F(SpelFunctionsTest, SetDevice_Valid) {
  c10::spel::set_device(1);
  EXPECT_EQ(c10::spel::current_device(), 1);
}

TEST_F(SpelFunctionsTest, SetDevice_InvalidNegative_Throws) {
  EXPECT_THROW(c10::spel::set_device(-1), c10::Error);
}

TEST_F(SpelFunctionsTest, SetDevice_InvalidTooLarge_Throws) {
  auto count = c10::spel::device_count();
  EXPECT_THROW(c10::spel::set_device(count), c10::Error);
}

TEST_F(SpelFunctionsTest, ExchangeDevice_ReturnsPrevious) {
  c10::spel::set_device(0);
  auto prev = c10::spel::ExchangeDevice(1);
  EXPECT_EQ(prev, 0);
  EXPECT_EQ(c10::spel::current_device(), 1);
}

TEST_F(SpelFunctionsTest, ExchangeDevice_SameDevice) {
  c10::spel::set_device(0);
  auto prev = c10::spel::ExchangeDevice(0);
  EXPECT_EQ(prev, 0);
  EXPECT_EQ(c10::spel::current_device(), 0);
}

TEST_F(SpelFunctionsTest, MaybeExchangeDevice_Valid) {
  c10::spel::set_device(0);
  auto prev = c10::spel::maybe_exchange_device(1);
  EXPECT_EQ(prev, 0);
  EXPECT_EQ(c10::spel::current_device(), 1);
}

TEST_F(SpelFunctionsTest, MaybeExchangeDevice_SameDevice_NoChange) {
  c10::spel::set_device(0);
  auto prev = c10::spel::maybe_exchange_device(0);
  EXPECT_EQ(prev, 0);
  EXPECT_EQ(c10::spel::current_device(), 0);
}

TEST_F(SpelFunctionsTest, MaybeExchangeDevice_InvalidNegative_Throws) {
  EXPECT_THROW(c10::spel::maybe_exchange_device(-1), c10::Error);
}

TEST_F(SpelFunctionsTest, MaybeExchangeDevice_InvalidTooLarge_Throws) {
  auto count = c10::spel::device_count();
  EXPECT_THROW(c10::spel::maybe_exchange_device(count), c10::Error);
}

TEST_F(SpelFunctionsTest, ExchangeDevice_InvalidNegative_Throws) {
  EXPECT_THROW(c10::spel::ExchangeDevice(-1), c10::Error);
}

TEST_F(SpelFunctionsTest, ExchangeDevice_InvalidTooLarge_Throws) {
  auto count = c10::spel::device_count();
  EXPECT_THROW(c10::spel::ExchangeDevice(count), c10::Error);
}

TEST_F(SpelFunctionsTest, SetDevice_BoundaryAtZero) {
  c10::spel::set_device(0);
  EXPECT_EQ(c10::spel::current_device(), 0);
}

TEST_F(SpelFunctionsTest, SetDevice_BoundaryAtLastDevice) {
  auto count = c10::spel::device_count();
  if (count > 1) {
    c10::spel::set_device(count - 1);
    EXPECT_EQ(c10::spel::current_device(), count - 1);
  }
}

TEST_F(SpelFunctionsTest, CurrentDevice_AfterMultipleSwitches) {
  auto count = c10::spel::device_count();
  EXPECT_GT(count, 1)
      << "c10::spel::device_count() returned less than 1 device";
  c10::spel::set_device(0);
  c10::spel::set_device(1);
  EXPECT_EQ(c10::spel::current_device(), 1);
  c10::spel::set_device(0);
  EXPECT_EQ(c10::spel::current_device(), 0);
}

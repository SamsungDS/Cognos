#include <gtest/gtest.h>
#include <include/ndc.h>

namespace {

class DeviceTest : public ::testing::Test {
 protected:
  void SetUp() override {
    EXPECT_EQ(ndcInitPlatform(), NDC_SUCCESS);
  }
};

TEST_F(DeviceTest, GetDeviceCountValid) {
  int count = -1;
  EXPECT_EQ(ndcGetDeviceCount(&count), NDC_SUCCESS);
  EXPECT_EQ(count, 4);
}

TEST_F(DeviceTest, GetDeviceCountNullptr) {
  EXPECT_EQ(ndcGetDeviceCount(nullptr), NDC_ERROR_UNKNOWN);
}

TEST_F(DeviceTest, GetDeviceValid) {
  NDCdevice dev;
  int expected = 2;
  EXPECT_EQ(ndcGetDevice(&dev, expected), NDC_SUCCESS);
  EXPECT_EQ(dev, expected);
}

TEST_F(DeviceTest, GetDeviceNullptr) {
  int expected = 2;
  EXPECT_EQ(ndcGetDevice(nullptr, expected), NDC_ERROR_UNKNOWN);
}

TEST_F(DeviceTest, GetCurrentDeviceDefault) {
  EXPECT_EQ(ndcGetCurrentDevice(), 0);
}

TEST_F(DeviceTest, GetCurrentDevice) {
  int expected = 3;
  EXPECT_EQ(ndcSetCurrentDevice(expected), NDC_SUCCESS);
  EXPECT_EQ(ndcGetCurrentDevice(), expected);
}

TEST_F(DeviceTest, SetDeviceValid) {
  EXPECT_EQ(ndcSetCurrentDevice(1), NDC_SUCCESS);

  EXPECT_EQ(ndcGetCurrentDevice(), 1);

  EXPECT_EQ(ndcSetCurrentDevice(0), NDC_SUCCESS);
  EXPECT_EQ(ndcGetCurrentDevice(), 0);

}

TEST_F(DeviceTest, SetDeviceInvalidNegative) {
  EXPECT_EQ(ndcSetCurrentDevice(-1), NDC_ERROR_UNKNOWN);
}

TEST_F(DeviceTest, SetDeviceInvalidTooLarge) {
  EXPECT_EQ(ndcSetCurrentDevice(100), NDC_ERROR_UNKNOWN);
}

} // namespace

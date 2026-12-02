#include <gtest/gtest.h>
#include <include/ndc.h>

namespace {

class MemoryTest : public ::testing::Test {
 protected:
  void SetUp() override {
    EXPECT_EQ(ndcInitPlatform(), NDC_SUCCESS);
  }
};

TEST_F(MemoryTest, AllocateAndFreeDevice) {
  void* ptr = nullptr;
  EXPECT_EQ(ndcMemAlloc(&ptr, 8192), NDC_SUCCESS);
  EXPECT_NE(ptr, nullptr);

  EXPECT_EQ(ndcMemFree(ptr), NDC_SUCCESS);
}


TEST_F(MemoryTest, FreeNullptrIsNoop) {
  EXPECT_EQ(ndcMemFree(nullptr), NDC_SUCCESS);
}

TEST_F(MemoryTest, AllocateNullptr) {
  EXPECT_EQ(ndcMemAlloc(nullptr, 8192), NDC_ERROR_UNKNOWN);
}

TEST_F(MemoryTest, AllocateZeroSize) {
  void* ptr = nullptr;
  EXPECT_EQ(ndcMemAlloc(&ptr, 0), NDC_SUCCESS);
}

} // namespace

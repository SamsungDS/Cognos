#include <assert.h>
#include <include/ndc.h>

// Total device numbers
constexpr int NDC_DEVICE_COUNT = 2;
// Current device index
thread_local int NDC_CUR_DEVICE = -1;

NDCresult ndcInitPlatform(void) {
  NDC_CUR_DEVICE = 0;
  return NDC_SUCCESS;
}

NDCresult ndcGetDeviceCount(int* count) {
  if (count == nullptr)
    return NDC_ERROR_UNKNOWN;
  *count = NDC_DEVICE_COUNT;
  return NDC_SUCCESS;
}

NDCresult ndcGetDevice(NDCdevice* dev, int dev_id) {
  if (dev == nullptr)
    return NDC_ERROR_UNKNOWN;
  *dev = dev_id;
  return NDC_SUCCESS;
}

int ndcGetCurrentDevice() {
  NDCdevice dev;
  assert(ndcGetDevice(&dev, NDC_CUR_DEVICE) == NDC_SUCCESS);
  return (int)dev;
}

NDCresult ndcSetCurrentDevice(int dev_id) {
  if (dev_id < 0 || dev_id >= NDC_DEVICE_COUNT) {
    return NDC_ERROR_UNKNOWN;
  }

  NDC_CUR_DEVICE = dev_id;
  return NDC_SUCCESS;
}

NDCresult ndcMemGetInfo(uint64_t* total, uint64_t* free) {
  if (total == nullptr || free == nullptr) {
    return NDC_ERROR_INVALID_VALUE;
  }
  // Return default memory values for the simulator (16GB)
  *total = 16ULL * 1024 * 1024 * 1024;
  *free = *total;
  return NDC_SUCCESS;
}

#include <include/ndc.h>
#include <cstdlib>
#include "logging.h"

NDCresult ndcMemAlloc(void** ptr, size_t size) {
  CMMDC_SIM_LOG("Requested allocation of size=%zu", size);
  if (ptr == nullptr)
    return NDC_ERROR_UNKNOWN;
  void* data = nullptr;
  data = std::malloc(size);
  if (data == nullptr) {
    return NDC_ERROR_UNKNOWN;
  }
  *ptr = data;
  CMMDC_SIM_LOG("Returned host ptr address=%p", data);
  return NDC_SUCCESS;
}

NDCresult ndcMemFree(void* ptr) {
  CMMDC_SIM_LOG("Free ptr at address=%p", ptr);
  if (ptr == nullptr)
    return NDC_SUCCESS;
  std::free(ptr);
  return NDC_SUCCESS;
}

NDCresult ndcMemGetDevicePointer(void** dptr, void* hptr) {
  CMMDC_SIM_LOG("Getting device pointer for hptr %p", hptr);
  return NDC_SUCCESS;
}

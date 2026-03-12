#include <cstdlib>
#include <include/ndc.h>

NDCresult ndcMemAlloc(void **ptr, size_t size) {
    if (ptr == nullptr)
      return NDC_ERROR_UNKNOWN;
    void* data = nullptr;
    data = std::malloc(size);
    if (data == nullptr){
      return NDC_ERROR_UNKNOWN;
    }
    *ptr = data;
    return NDC_SUCCESS;
}

NDCresult ndcMemFree(void *ptr) {
    if (ptr == nullptr)
      return NDC_SUCCESS;
    std::free(ptr);
    return NDC_SUCCESS;
}

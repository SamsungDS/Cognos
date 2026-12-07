#pragma once

// A mock spel backend that uses heap malloc/free for all memory operations.
// No dependency on any real device library. Useful for testing the spel
// dispatch layer (allocator, registry) in isolation.
//
// Usage:
//   auto desc = spel::testing::make_heap_backend("my_mock", devices=2);
//   registry.register_backend("my_mock", &desc);

extern "C" {
#include <include/spel_backend_interface.h>
}

#include <cstdlib>
#include <cstring>

namespace spel::testing {

namespace heap_detail {

inline int g_device_count = 2;
inline thread_local int g_current_device = 0;

inline SpelStatus init() {
  return SPEL_STATUS_SUCCESS;
}
inline SpelStatus shutdown() {
  return SPEL_STATUS_SUCCESS;
}

// ── Device ops ──────────────────────────────────────────────────────────

inline SpelStatus device_count(int* count) {
  *count = g_device_count;
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus set_device(int d) {
  g_current_device = d;
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus get_device(int* d) {
  *d = g_current_device;
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus synchronize_device(int) {
  return SPEL_STATUS_SUCCESS;
}

// ── Memory ops (plain heap) ─────────────────────────────────────────────

inline SpelStatus malloc_device(void** ptr, size_t nbytes) {
  *ptr = std::malloc(nbytes);
  return *ptr ? SPEL_STATUS_SUCCESS : SPEL_STATUS_OUT_OF_MEMORY;
}

inline SpelStatus free_device(void* ptr) {
  std::free(ptr);
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus memcpy_h2d(void* dst, const void* src, size_t n, int) {
  std::memcpy(dst, src, n);
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus memcpy_d2h(void* dst, const void* src, size_t n, int) {
  std::memcpy(dst, src, n);
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus memcpy_d2d(
    void* dst,
    const void* src,
    size_t n,
    SpelMemcpyKind) {
  std::memcpy(dst, src, n);
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus memset_device(void* ptr, float value, int64_t n) {
  std::memset(ptr, value, n);
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus malloc_host(void** ptr, size_t nbytes) {
  *ptr = std::malloc(nbytes);
  return *ptr ? SPEL_STATUS_SUCCESS : SPEL_STATUS_OUT_OF_MEMORY;
}

inline SpelStatus free_host(void* ptr) {
  std::free(ptr);
  return SPEL_STATUS_SUCCESS;
}

} // namespace heap_detail

/// Create a mock spel backend descriptor backed by heap malloc/free.
/// No real hardware dependency. Device count is configurable.
inline SpelBackendDescriptor make_heap_backend(
    const char* name = "mock_heap",
    int device_count = 2) {
  heap_detail::g_device_count = device_count;

  SpelBackendDescriptor desc{};
  desc.backend_name = name;
  desc.init = heap_detail::init;
  desc.shutdown = heap_detail::shutdown;

  desc.device_ops.spel_device_count = heap_detail::device_count;
  desc.device_ops.spel_set_device = heap_detail::set_device;
  desc.device_ops.spel_get_device = heap_detail::get_device;
  desc.device_ops.spel_get_device_properties = nullptr;

  desc.memory_ops.spel_malloc = heap_detail::malloc_device;
  desc.memory_ops.spel_free = heap_detail::free_device;
  desc.memory_ops.spel_memcpy = heap_detail::memcpy_d2d;
  desc.memory_ops.spel_memset = heap_detail::memset_device;

  // stream_ops and compute_ops left zeroed (NULL)
  return desc;
}

} // namespace spel::testing

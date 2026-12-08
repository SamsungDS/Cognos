#pragma once

// A mock spel backend that fails on memory operations.
// Useful for testing error paths without a real device.
//
// Usage:
//   auto desc = spel::testing::make_failing_backend("bad_device");
//   registry.register_backend("bad_device", &desc);

#include <cstdlib>

extern "C" {
#include <include/spel_backend_interface.h>
}

namespace spel::testing {

namespace failing_detail {

inline int g_device_count = 1;
inline bool g_init_should_fail = false;
inline bool g_device_count_should_fail = false;
inline bool g_shutdown_was_called = false;

inline SpelStatus init() {
  if (g_init_should_fail) {
    return SPEL_STATUS_DEVICE_ERROR;
  }
  return SPEL_STATUS_SUCCESS;
}
inline SpelStatus shutdown() {
  g_shutdown_was_called = true;
  return SPEL_STATUS_SUCCESS;
}

inline void reset_state() {
  g_init_should_fail = false;
  g_device_count_should_fail = false;
  g_shutdown_was_called = false;
}

// ── Device ops (minimal, always succeed) ────────────────────────────────

inline SpelStatus device_count(int* count) {
  if (g_device_count_should_fail) {
    return SPEL_STATUS_DEVICE_ERROR;
  }
  *count = g_device_count;
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus set_device(int) {
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus get_device(int* d) {
  *d = 0;
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus synchronize_device(int) {
  return SPEL_STATUS_SUCCESS;
}

// ── Memory ops (always fail) ────────────────────────────────────────────

inline SpelStatus malloc_oom(void** ptr, size_t) {
  *ptr = nullptr;
  return SPEL_STATUS_OUT_OF_MEMORY;
}

inline SpelStatus free_noop(void*) {
  return SPEL_STATUS_SUCCESS;
}

inline SpelStatus free_always_fail(void*) {
  return SPEL_STATUS_DEVICE_ERROR;
}

inline SpelStatus memcpy_fail(void*, const void*, size_t, SpelMemcpyKind) {
  return SPEL_STATUS_DEVICE_ERROR;
}

inline SpelStatus memcpy_d2d_fail(void*, const void*, size_t, SpelMemcpyKind) {
  return SPEL_STATUS_DEVICE_ERROR;
}

inline SpelStatus memset_fail(void*, float, int64_t) {
  return SPEL_STATUS_DEVICE_ERROR;
}

inline SpelStatus malloc_host_oom(void** ptr, size_t) {
  *ptr = nullptr;
  return SPEL_STATUS_OUT_OF_MEMORY;
}

inline SpelStatus free_host_noop(void*) {
  return SPEL_STATUS_SUCCESS;
}

} // namespace failing_detail

// Public API functions in spel::testing namespace
inline void reset_state() {
  failing_detail::reset_state();
}

inline bool was_shutdown_called() {
  return failing_detail::g_shutdown_was_called;
}

/// Create a mock spel backend that returns OOM on malloc and
/// DEVICE_ERROR on memcpy/memset. Useful for error-path testing.
inline SpelBackendDescriptor make_failing_backend(
    const char* name = "mock_failing",
    int device_count = 1) {
  failing_detail::g_device_count = device_count;

  SpelBackendDescriptor desc{};
  desc.backend_name = name;
  desc.init = failing_detail::init;
  desc.shutdown = failing_detail::shutdown;

  desc.device_ops.spel_device_count = failing_detail::device_count;
  desc.device_ops.spel_set_device = failing_detail::set_device;
  desc.device_ops.spel_get_device = failing_detail::get_device;
  desc.device_ops.spel_get_device_properties = nullptr;

  desc.memory_ops.spel_malloc = failing_detail::malloc_oom;
  desc.memory_ops.spel_free = failing_detail::free_noop;
  desc.memory_ops.spel_memcpy = failing_detail::memcpy_fail;
  desc.memory_ops.spel_memset = failing_detail::memset_fail;

  // stream_ops and compute_ops left zeroed (NULL)
  return desc;
}

/// Create a mock spel backend that succeeds on malloc but fails on free.
/// Useful for testing error handling in the free path.
inline SpelBackendDescriptor make_free_failing_backend(
    const char* name = "mock_free_fail",
    int device_count = 1) {
  failing_detail::g_device_count = device_count;

  SpelBackendDescriptor desc{};
  desc.backend_name = name;
  desc.init = failing_detail::init;
  desc.shutdown = failing_detail::shutdown;

  desc.device_ops.spel_device_count = failing_detail::device_count;
  desc.device_ops.spel_set_device = failing_detail::set_device;
  desc.device_ops.spel_get_device = failing_detail::get_device;
  desc.device_ops.spel_get_device_properties = nullptr;

  // Use heap-based malloc from mock_backend (need to declare it here)
  // For simplicity, we'll use a simple heap malloc
  desc.memory_ops.spel_malloc = [](void** ptr, size_t nbytes) -> SpelStatus {
    *ptr = nbytes > 0 ? std::malloc(nbytes) : nullptr;
    return *ptr ? SPEL_STATUS_SUCCESS : SPEL_STATUS_OUT_OF_MEMORY;
  };
  desc.memory_ops.spel_free = failing_detail::free_always_fail;
  desc.memory_ops.spel_memcpy = failing_detail::memcpy_fail;
  desc.memory_ops.spel_memset = failing_detail::memset_fail;

  // stream_ops and compute_ops left zeroed (NULL)
  return desc;
}

/// Create a mock spel backend that fails during init.
/// Useful for testing init failure path.
inline SpelBackendDescriptor make_init_failing_backend(
    const char* name = "mock_init_fail",
    int device_count = 1) {
  failing_detail::g_device_count = device_count;
  failing_detail::g_init_should_fail = true;

  SpelBackendDescriptor desc{};
  desc.backend_name = name;
  desc.init = failing_detail::init;
  desc.shutdown = failing_detail::shutdown;

  desc.device_ops.spel_device_count = failing_detail::device_count;
  desc.device_ops.spel_set_device = failing_detail::set_device;
  desc.device_ops.spel_get_device = failing_detail::get_device;
  desc.device_ops.spel_get_device_properties = nullptr;

  desc.memory_ops.spel_malloc = failing_detail::malloc_oom;
  desc.memory_ops.spel_free = failing_detail::free_noop;
  desc.memory_ops.spel_memcpy = failing_detail::memcpy_fail;
  desc.memory_ops.spel_memset = failing_detail::memset_fail;

  return desc;
}

/// Create a mock spel backend that succeeds on init but fails on device_count.
/// Useful for testing device_count failure path and shutdown cleanup.
inline SpelBackendDescriptor make_device_count_failing_backend(
    const char* name = "mock_device_count_fail",
    int device_count = 1) {
  failing_detail::g_device_count = device_count;
  failing_detail::g_device_count_should_fail = true;

  SpelBackendDescriptor desc{};
  desc.backend_name = name;
  desc.init = failing_detail::init;
  desc.shutdown = failing_detail::shutdown;

  desc.device_ops.spel_device_count = failing_detail::device_count;
  desc.device_ops.spel_set_device = failing_detail::set_device;
  desc.device_ops.spel_get_device = failing_detail::get_device;
  desc.device_ops.spel_get_device_properties = nullptr;

  desc.memory_ops.spel_malloc = failing_detail::malloc_oom;
  desc.memory_ops.spel_free = failing_detail::free_noop;
  desc.memory_ops.spel_memcpy = failing_detail::memcpy_fail;
  desc.memory_ops.spel_memset = failing_detail::memset_fail;

  return desc;
}

} // namespace spel::testing

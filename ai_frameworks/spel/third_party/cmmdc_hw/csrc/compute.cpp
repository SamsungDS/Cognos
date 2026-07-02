
/* ============================================================================
 * Compute Operations for CMMDC Simulator Backend
 *
 * This file demonstrates how to implement compute operations for the
 * CMMDC simulator backend. Since the simulator uses host-accessible memory,
 * we can directly access tensor data for computation.
 *
 * Note: This is a simple reference implementation. Production backends
 * should use optimized kernels (e.g., GEMM libraries, SIMD, multi-threading).
 * ============================================================================
 */

#include <include/spel_backend_interface.h>
#include <ndc.h>
extern "C" {
#include <log.h>
}
#include "kernels/include/gemm.h"
#include "kernels/include/mul.h"
#include "kernels/include/div.h"
#include "kernels/include/launch_record.h"
#include "launch_record_resolve.h"
#include "profiler.h"

#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <stdexcept>

// Temporary placeholders for some NDC APIs
// Remove once we have real ndc context, module, and function calls implemented

// Global NDC handles (defined in cmmdc_hw_backend.cpp)
extern NDCdevice g_dev;
extern NDCcontext g_ctx;
extern NDCmodule g_module;
#include <map>
#include <string>
extern std::map<std::string, NDCfunction> g_kernel_functions;
extern bool g_ndc_initialized;

// Defined in cmmdc_hw_backend.cpp (not provided by the linked NDC library).
extern int ndcGetCurrentDevice();

// ============================================================================
// Helper Functions
// ============================================================================

/**
 * @brief Get element size in bytes for a given dtype
 * @param dtype The SPEL dtype
 * @return Element size in bytes, or 0 for unknown dtype
 */
static size_t get_dtype_size(SpelDtype dtype) {
  switch (dtype) {
    case SPEL_DTYPE_FLOAT32:
    case SPEL_DTYPE_INT32:
      return 4;
    case SPEL_DTYPE_FLOAT16:
    case SPEL_DTYPE_BFLOAT16:
    case SPEL_DTYPE_INT16:
    case SPEL_DTYPE_UINT8:
      return 2;
    case SPEL_DTYPE_FLOAT64:
    case SPEL_DTYPE_INT64:
      return 8;
    case SPEL_DTYPE_INT8:
      return 1;
    default:
      return 0; // Unknown dtype
  }
}

/**
 * @brief Convert SpelDtype to string (for debugging/logging)
 * @param dtype The SPEL dtype
 * @return String representation of the dtype
 */
static const char* dtype_to_string(SpelDtype dtype) {
  switch (dtype) {
    case SPEL_DTYPE_FLOAT32:
      return "float32";
    case SPEL_DTYPE_FLOAT16:
      return "float16";
    case SPEL_DTYPE_BFLOAT16:
      return "bfloat16";
    case SPEL_DTYPE_FLOAT64:
      return "float64";
    case SPEL_DTYPE_INT8:
      return "int8";
    case SPEL_DTYPE_INT16:
      return "int16";
    case SPEL_DTYPE_INT32:
      return "int32";
    case SPEL_DTYPE_INT64:
      return "int64";
    case SPEL_DTYPE_UINT8:
      return "uint8";
    case SPEL_DTYPE_BOOL:
      return "bool";
    default:
      return "unknown";
  }
}

// ============================================================================
// Deferred device-timing ring (SpelProfilerOps implementation)
//
// One fixed-capacity ring per device. Each kernel launch (while profiling is
// enabled) claims the next monotonic slot; the kernel process writes
// t_start_ns/t_end_ns into that slot's CmmdcLaunchRecord over CXL/DAX. An event
// is just the submission-counter value at record time (cheap, non-blocking).
// elapsed() resolves a [start,end) event pair against the recorded timestamps:
// start = t_start_ns of record(e_start.pos), end = t_end_ns of
// record(e_end.pos-1).
//
// The ring is allocated per-session in prof_set_enabled(true) and freed in
// (false). Resolution may block on a cache flush + readback.
// ============================================================================

namespace {

constexpr int kMaxDevices = 8;
constexpr uint64_t kRingCapacity = 4096;

struct DeviceRing {
  std::atomic<int> enabled{0};
  CmmdcLaunchRecord* records = nullptr; // kRingCapacity slots in CXL memory
  std::atomic<uint64_t> write_idx{0}; // monotonic submission counter
  std::atomic<uint64_t> drops{0};
  // ASYNC-READINESS: a per-device completion counter belongs here — the
  // highest contiguous `pos` whose record->completed is observed, bumped by the
  // stub's synchronize() drain. event_elapsed_ns would gate on `end_pos <
  // completed` instead of `< write_idx`. Unneeded today: synchronous launch
  // means a slot is fully written before write_idx passes it.
};

DeviceRing g_rings[kMaxDevices];

// A profiler event marks a position in one device's submission order.
struct HwEvent {
  int device; // owning local device (-1 until recorded)
  uint64_t pos; // submission-counter value captured at record time
};

bool valid_device(int d) {
  return d >= 0 && d < kMaxDevices;
}

#ifndef NDEBUG
// Host monotonic clock in ns — used only for the debug launch-overhead delta.
int64_t cmmdc_hw_now_ns() {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return static_cast<int64_t>(ts.tv_sec) * 1000000000LL +
      static_cast<int64_t>(ts.tv_nsec);
}
#endif

} // namespace

// Claim the next ring slot for a launch on `device`. Returns the host pointer
// to the slot (for ndcMemGetDevicePointer) and writes its monotonic position
// to *out_pos. Returns nullptr when profiling is disabled for this device.
// Internal to the backend (called from cmmdc_hw_mm_fp32).
CmmdcLaunchRecord* cmmdc_hw_profiler_claim_slot(int device, uint64_t* out_pos) {
  if (!valid_device(device)) {
    return nullptr;
  }
  DeviceRing& ring = g_rings[device];
  if (ring.enabled.load(std::memory_order_acquire) == 0 ||
      ring.records == nullptr) {
    return nullptr;
  }
  const uint64_t pos = ring.write_idx.fetch_add(1, std::memory_order_relaxed);
  if (out_pos != nullptr) {
    *out_pos = pos;
  }
  CmmdcLaunchRecord* slot = &ring.records[pos % kRingCapacity];
  // Reset the slot so a stale `completed` from a prior wrap can't be misread.
  slot->kernel_id = pos;
  slot->completed = 0;
  slot->t_start_ns = 0;
  slot->t_end_ns = 0;
  ndcMemFlushCpuCache(slot, sizeof(CmmdcLaunchRecord));
  return slot;
}

extern "C" {

int cmmdc_hw_prof_supported(int local_device) {
  (void)local_device;
  return 1;
}

void cmmdc_hw_prof_set_enabled(int local_device, int enabled) {
  if (!valid_device(local_device)) {
    return;
  }
  DeviceRing& ring = g_rings[local_device];
  if (enabled) {
    if (ring.records == nullptr) {
      void* mem = nullptr;
      if (NDC_SUCCESS ==
          ndcMemAlloc(&mem, sizeof(CmmdcLaunchRecord) * kRingCapacity)) {
        std::memset(mem, 0, sizeof(CmmdcLaunchRecord) * kRingCapacity);
        ring.records = static_cast<CmmdcLaunchRecord*>(mem);
      } else {
        ndcDebug("cmmdc_hw profiler: failed to allocate ring\n");
        return;
      }
    }
    ring.write_idx.store(0, std::memory_order_relaxed);
    ring.drops.store(0, std::memory_order_relaxed);
    // Release store LAST: publishes `records` + the reset counters to the
    // acquire-load in claim_slot, so no launch sees a half-initialized ring.
    ring.enabled.store(1, std::memory_order_release);
  } else {
    ring.enabled.store(0, std::memory_order_release);
    // ASYNC-READINESS (C3): freeing here is safe only because synchronous
    // launch means every kernel has completed by session end. Async requires
    // the stub's synchronize() drain to run for this device BEFORE the free,
    // else an in-flight kernel writes a slot after unmap (use-after-free
    // over CXL).
    if (ring.records != nullptr) {
      ndcMemFree(ring.records);
      ring.records = nullptr;
    }
  }
}

// Events are created and destroyed during RECORD_FUNCTION
// construction/destruction
void* cmmdc_hw_event_create(int local_device) {
  (void)local_device;
  return new HwEvent{-1, 0};
}

void cmmdc_hw_event_destroy(void* ev) {
  delete static_cast<HwEvent*>(ev);
}

void cmmdc_hw_event_record(void* ev, int local_device) {
  // Cheap/non-blocking: just snapshot the current submission counter. The
  // device timestamps for these launches are resolved later in elapsed().
  if (ev == nullptr || !valid_device(local_device)) {
    return;
  }
  auto* e = static_cast<HwEvent*>(ev);
  e->device = local_device;
  e->pos = g_rings[local_device].write_idx.load(std::memory_order_relaxed);
}

int64_t cmmdc_hw_event_elapsed_ns(const void* start, const void* end) {
  if (start == nullptr || end == nullptr) {
    return 0;
  }
  const auto* s = static_cast<const HwEvent*>(start);
  const auto* e = static_cast<const HwEvent*>(end);

  // Both events must be on the same valid device (contract guarantee).
  if (s->device < 0 || s->device != e->device || !valid_device(s->device)) {
    return 0;
  }

  DeviceRing& ring = g_rings[s->device];
  if (ring.records == nullptr) {
    return 0; // profiling was toggled off; nothing to resolve
  }

  const uint64_t latest = ring.write_idx.load(std::memory_order_relaxed);
  uint64_t first_idx = 0;
  uint64_t last_idx = 0;
  // Pure index/overflow arithmetic lives in the hardware-free resolver so it
  // can be unit-tested without the device. compute.cpp owns the side effects
  // each status implies: drop-counter bump on overwrite, cache flush before
  // reads.
  const CmmdcResolveStatus status = cmmdc_hw_resolve_indices(
      kRingCapacity, s->pos, e->pos, latest, &first_idx, &last_idx);
  switch (status) {
    case CMMDC_RESOLVE_HOST_ONLY:
    case CMMDC_RESOLVE_PENDING:
      return 0;
    case CMMDC_RESOLVE_OVERWRITTEN:
      // Span's oldest record was lapped — data gone. Count the drop and report
      // an error rather than ever returning stale bytes.
      ring.drops.fetch_add(1, std::memory_order_relaxed);
      return -1;
    case CMMDC_RESOLVE_OK:
      break;
  }

  CmmdcLaunchRecord* first = &ring.records[first_idx];
  CmmdcLaunchRecord* last = &ring.records[last_idx];
  // Invalidate any stale host-cached copy before reading device-written data
  // (visibility, not ordering). ndcMemFlushCpuCache is the host primitive
  // (x86 CLFLUSH writes back + invalidates); the aarch64 `dc civac` in
  // kernels/utils.c is device-side only. Harmless if DAX pages are uncached.
  //
  // ASYNC-READINESS: synchronous launch guarantees both records are done
  // before write_idx passed them, so reading t_*_ns without checking
  // `completed` is safe today. Async makes this the acquire side: per record,
  // spin-with-backoff on an acquire-load of `completed` (paired with the
  // kernel's release store) before flush+read. Driven from the stub's
  // synchronize() drain — once per session, not per resolution.
  ndcMemFlushCpuCache(first, sizeof(CmmdcLaunchRecord));
  ndcMemFlushCpuCache(last, sizeof(CmmdcLaunchRecord));

  const int64_t t0 = first->t_start_ns;
  const int64_t t1 = last->t_end_ns;
  const int64_t delta = t1 - t0;
  return delta > 0 ? delta : 0;
}

uint64_t cmmdc_hw_profiler_drop_count(int local_device) {
  if (!valid_device(local_device)) {
    return 0;
  }
  return g_rings[local_device].drops.load(std::memory_order_relaxed);
}

} // extern "C"

/**
 * @brief Matrix multiplication kernel: C = A @ B
 *
 * This implementation supports:
 * - 2D tensors (matrices) only
 * - Float32 dtype (float16/bfloat16 can be added)
 * - Both contiguous and non-contiguous tensors (via strides)
 *
 * Matrix dimensions:
 *   A: [M, K]
 *   B: [K, N]
 *   C: [M, N] (output)
 *
 * @param a Input tensor A with shape [M, K]
 * @param b Input tensor B with shape [K, N]
 * @param out Output tensor C with shape [M, N]
 * @return SPEL_STATUS_SUCCESS on success, error code otherwise
 */
static SpelStatus cmmdc_hw_mm_fp32(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  // Validate inputs - check for nullptr first before dereferencing
  if (!a || !b || !out) {
    ndcDebug(
        "cmmdc_hw_mm_fp32: nullptr input detected (a=%p, b=%p, out=%p)\n",
        a,
        b,
        out);
    return SPEL_STATUS_FAILURE;
  }

  // Check data pointers are not null
  if (!a->data || !b->data || !out->data) {
    ndcDebug(
        "cmmdc_hw_mm_fp32: nullptr data pointer detected (a->data=%p, b->data=%p, out->data=%p)\n",
        a->data,
        b->data,
        out->data);
    return SPEL_STATUS_FAILURE;
  }

  // Extract dimensions
  // A: [M, K], B: [K, N], Out: [M, N]
  int64_t M = a->shape[0];
  int64_t K_a = a->shape[1];
  int64_t K_b = b->shape[0];
  int64_t N = b->shape[1];

  // Validate matrix dimensions for matmul
  if (K_a != K_b || M != out->shape[0] || N != out->shape[1]) {
    return SPEL_STATUS_FAILURE;
  }

  // Calculate buffer sizes
  size_t a_bytes = (size_t)M * (size_t)K_a * sizeof(float);
  size_t b_bytes = (size_t)K_a * (size_t)N * sizeof(float);
  size_t c_bytes = (size_t)M * (size_t)N * sizeof(float);
  size_t args_bytes = sizeof(GEMMArgs);

  // Allocate per-step buffers
  ndcDebug("Allocating per-step buffers\n");
  GEMMArgs* args = NULL;

  NDCresult ret;
  ret = ndcMemAlloc((void**)&args, sizeof(GEMMArgs));
  if (ret != NDC_SUCCESS) {
    ndcDebug("Failed to allocate gemm args\n");
    return SPEL_STATUS_FAILURE;
  }

  // Copy FP32 inputs to device-accessible buffers
  ndcDebug("Copying FP32 inputs to device buffers\n");
  const float* a_f32 = (const float*)a->data;
  const float* b_f32 = (const float*)b->data;
  float* c_f32 = (float*)out->data;

  // Get device pointers for data buffers
  ndcDebug("Getting device pointers for data buffers\n");
  ndcDebug("  a_f32=%p, b_f32=%p, c_f32=%p\n", a_f32, b_f32, c_f32);
  void* a_d_ptr = NULL;
  void* b_d_ptr = NULL;
  void* c_d_ptr = NULL;
  if (NDC_SUCCESS != ndcMemGetDevicePointer(&a_d_ptr, (void*)a_f32) ||
      NDC_SUCCESS != ndcMemGetDevicePointer(&b_d_ptr, (void*)b_f32) ||
      NDC_SUCCESS != ndcMemGetDevicePointer(&c_d_ptr, (void*)c_f32)) {
    ndcDebug("Failed to get device pointers for data buffers\n");
    return SPEL_STATUS_FAILURE;
  }
  ndcDebug("  a_d_ptr=%p, b_d_ptr=%p, c_d_ptr=%p\n", a_d_ptr, b_d_ptr, c_d_ptr);

  // Populate kernel args with device addresses
  ndcDebug("Populating kernel args\n");
  args->a_d = (uint64_t)a_d_ptr;
  args->b_d = (uint64_t)b_d_ptr;
  args->c_d = (uint64_t)c_d_ptr;
  args->M = (int32_t)M;
  args->N = (int32_t)N;
  args->K = (int32_t)K_a;
  args->alpha = 1.0f;
  args->beta = 0.0f;
  // Populate stride fields for kernel to detect layout
  args->a_stride0 = a->strides ? (int32_t)a->strides[0] : (int32_t)K_a;
  args->a_stride1 = a->strides ? (int32_t)a->strides[1] : 1;
  args->b_stride0 = b->strides ? (int32_t)b->strides[0] : (int32_t)N;
  args->b_stride1 = b->strides ? (int32_t)b->strides[1] : 1;
  args->ldc = out->strides ? (int32_t)out->strides[0] : (int32_t)N;

  // If profiling is active, claim a launch-record slot and hand its device
  // pointer to the kernel so it stamps body-boundary timestamps there. When
  // disabled, record_d stays 0 and the kernel skips timestamp capture.
  args->record_d = 0;
  CmmdcLaunchRecord* rec_h = nullptr;
  {
    uint64_t rec_pos = 0;
    rec_h = cmmdc_hw_profiler_claim_slot(ndcGetCurrentDevice(), &rec_pos);
    if (rec_h != nullptr) {
      void* rec_d = nullptr;
      if (NDC_SUCCESS == ndcMemGetDevicePointer(&rec_d, (void*)rec_h)) {
        args->record_d = (uint64_t)rec_d;
      } else {
        rec_h = nullptr; // no device-side mapping => no record to read back
      }
    }
  }

  // Get device pointer for args
  ndcDebug("Getting device pointer for args\n");
  GEMMArgs* args_d = nullptr;
  if (NDC_SUCCESS != ndcMemGetDevicePointer((void**)&args_d, (void*)args)) {
    ndcDebug("Failed to get device pointer for args\n");
    return SPEL_STATUS_FAILURE;
  }
  ndcMemFlushCpuCache(args, sizeof(GEMMArgs));

  // Use global context - NDC must be initialized
  ndcDebug("Using global NDC context\n");
  if (!g_ndc_initialized) {
    ndcDebug("NDC not initialized, cannot launch kernel\n");
    return SPEL_STATUS_FAILURE;
  }

  ndcDebug("Launching with global function\n");
  // Look up the gemm_main function from the kernel map
  auto it = g_kernel_functions.find("gemm_main");
  if (it == g_kernel_functions.end() || it->second == nullptr) {
    ndcDebug(
        "gemm_main function not found in kernel map, skipping kernel launch\n");
    return SPEL_STATUS_FAILURE;
  }
#ifndef NDEBUG
  // Launch-overhead delta (debug builds only): bracket the synchronous launch
  // with a host clock, then subtract the device-written body span. The
  // remainder is the host-side launch/marshal/teardown cost the device clock
  // never sees — the headline payoff of deferred ring timing. Safe to read the
  // record here because ndcLaunchFunc is synchronous: the kernel has finished
  // writing t_start_ns/t_end_ns by the time it returns.
  const int64_t host_launch_start_ns = cmmdc_hw_now_ns();
  ndcLaunchFunc(it->second, (void*)args_d);
  const int64_t host_launch_end_ns = cmmdc_hw_now_ns();
  if (rec_h != nullptr) {
    ndcMemFlushCpuCache(rec_h, sizeof(CmmdcLaunchRecord));
    const int64_t host_span_ns = host_launch_end_ns - host_launch_start_ns;
    const int64_t device_span_ns = rec_h->t_end_ns - rec_h->t_start_ns;
    if (device_span_ns > 0) {
      ndcDebug(
          "cmmdc_hw mm: host launch span %ld ns, device body %ld ns, launch "
          "overhead %ld ns\n",
          (long)host_span_ns,
          (long)device_span_ns,
          (long)(host_span_ns - device_span_ns));
    }
  }
#else
  ndcLaunchFunc(it->second, (void*)args_d);
#endif

  // Flush CPU cache for output buffer to ensure we read the latest data
  ndcMemFlushCpuCache(c_f32, c_bytes);

  // Free per-step buffers
  ndcDebug("Freeing per-step buffers\n");
  ndcMemFree(args);

  return SPEL_STATUS_SUCCESS;
}

/**
 * @brief 2d matmul
 *
 * This is the function that should be assigned to the mm op in the
 * SpelBackendDescriptor compute_ops struct.
 *
 * @param a Input tensor A with shape [M, K]
 * @param b Input tensor B with shape [K, N]
 * @param out Output tensor C with shape [M, N]
 * @return SPEL_STATUS_SUCCESS on success, error code otherwise
 */
SpelStatus cmmdc_hw_mm(
    const SpelTensorDesc* a,
    const SpelTensorDesc* b,
    SpelTensorDesc* out) {
  ndcDebug("Starting 2d matmul on cmmdc_hw\n");
  // Validate inputs - check for nullptr first before dereferencing
  if (!a || !b || !out) {
    ndcDebug(
        "cmmdc_hw_mm: nullptr input detected (a=%p, b=%p, out=%p)\n",
        a,
        b,
        out);
    return SPEL_STATUS_FAILURE;
  }

  // Check data pointers are not null
  if (!a->data || !b->data) {
    ndcDebug(
        "cmmdc_hw_mm: nullptr data pointer detected (a->data=%p, b->data=%p)\n",
        a->data,
        b->data);
    return SPEL_STATUS_FAILURE;
  }

  ndcDebug(
      "a: shape=[%ld,%ld], strides=[%ld,%ld], data=%p, dtype=%s\n"
      "b: shape=[%ld,%ld], strides=[%ld,%ld], data=%p, dtype=%s\n"
      "out: shape=[%ld,%ld], strides=[%ld,%ld], data=%p, dtype=%s",
      (long)a->shape[0],
      (long)a->shape[1],
      a->strides ? (long)a->strides[0] : -1,
      a->strides ? (long)a->strides[1] : -1,
      a->data,
      dtype_to_string(a->dtype),
      (long)b->shape[0],
      (long)b->shape[1],
      b->strides ? (long)b->strides[0] : -1,
      b->strides ? (long)b->strides[1] : -1,
      b->data,
      dtype_to_string(b->dtype),
      (long)out->shape[0],
      (long)out->shape[1],
      out->strides ? (long)out->strides[0] : -1,
      out->strides ? (long)out->strides[1] : -1,
      out->data,
      dtype_to_string(out->dtype));

  // Check that tensors are 2D (matrices)
  if (a->ndim != 2 || b->ndim != 2 || out->ndim != 2) {
    return SPEL_STATUS_FAILURE;
  }

  // Check dtype consistency (all tensors must have the same dtype)
  if (a->dtype != b->dtype || a->dtype != out->dtype) {
    return SPEL_STATUS_FAILURE;
  }

  // Dispatch based on dtype
  switch (a->dtype) {
    case SPEL_DTYPE_FLOAT32:
      // Check environment variable at runtime to enable/disable hardware matmul
      if (getenv("ENABLE_CMMDC_HW_MM_FP32") != nullptr) {
        return cmmdc_hw_mm_fp32(a, b, out);
      } else {
        return SPEL_STATUS_NOT_IMPLEMENTED;
      }

    case SPEL_DTYPE_FLOAT16:
      return SPEL_STATUS_NOT_IMPLEMENTED;

    case SPEL_DTYPE_BFLOAT16:
      return SPEL_STATUS_NOT_IMPLEMENTED;

    case SPEL_DTYPE_FLOAT64:
      // TODO: Add float64 support
      return SPEL_STATUS_NOT_IMPLEMENTED;

    default:
      // Other dtypes not supported for matmul
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
  }
  
  /**
   * @brief Element-wise multiplication kernel for FP32 tensors
   *
   * This function performs element-wise multiplication of two FP32 tensors:
   * out[i] = input[i] * other[i]
   *
   * @param a First input tensor
   * @param b Second input tensor
   * @param out Output tensor
   * @return SPEL_STATUS_SUCCESS on success, error code otherwise
   */
  static SpelStatus cmmdc_hw_mul_fp32(
      const SpelTensorDesc* a,
      const SpelTensorDesc* b,
      SpelTensorDesc* out) {
    ndcDebug("cmmdc_hw_mul_fp32: starting\n");
    
    // Validate inputs - check for nullptr first before dereferencing
    if (!a || !b || !out) {
      ndcDebug("cmmdc_hw_mul_fp32: nullptr input detected (a=%p, b=%p, out=%p)\n", a, b, out);
      return SPEL_STATUS_FAILURE;
    }
    
    // Validate dtypes - all must be FP32
    if (a->dtype != SPEL_DTYPE_FLOAT32 || b->dtype != SPEL_DTYPE_FLOAT32 || out->dtype != SPEL_DTYPE_FLOAT32) {
      ndcDebug("cmmdc_hw_mul_fp32: dtype mismatch (a=%d, b=%d, out=%d) - only FP32 supported\n",
               a->dtype, b->dtype, out->dtype);
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    // Check if tensors are contiguous - only support contiguous case
    if (!a->is_contiguous) {
      ndcDebug("cmmdc_hw_mul_fp32: input tensor 'a' is not contiguous\n");
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    if (!b->is_contiguous) {
      ndcDebug("cmmdc_hw_mul_fp32: input tensor 'b' is not contiguous\n");
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    if (!out->is_contiguous) {
      ndcDebug("cmmdc_hw_mul_fp32: output tensor 'out' is not contiguous\n");
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    // Calculate number of elements in input tensor
    int64_t num_elements = 1;
    for (int i = 0; i < a->ndim; i++) {
      num_elements *= a->shape[i];
    }
    
    // Calculate number of elements in other tensor
    int64_t b_elements = 1;
    for (int i = 0; i < b->ndim; i++) {
      b_elements *= b->shape[i];
    }
    
    // Calculate number of elements in output tensor
    int64_t out_elements = 1;
    for (int i = 0; i < out->ndim; i++) {
      out_elements *= out->shape[i];
    }
    
    // Support scalar broadcasting: other can be a scalar (1 element)
    if (b_elements != 1 && b_elements != num_elements) {
      ndcDebug("cmmdc_hw_mul_fp32: element count mismatch (a=%ld, b=%ld) - broadcasting not supported\n",
               num_elements, b_elements);
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    // Validate output has same number of elements as input, if not fallback to CPU
    if (num_elements != out_elements) {
      ndcDebug("cmmdc_hw_mul_fp32: output element count mismatch (a=%ld, out=%ld)\n",
               num_elements, out_elements);
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
  
    // Calculate buffer sizes
    size_t a_bytes = (size_t)num_elements * sizeof(float);
    size_t b_bytes = (size_t)b_elements * sizeof(float);
    size_t out_bytes = (size_t)out_elements * sizeof(float);
    
    ndcDebug("cmmdc_hw_mul_fp32: num_elements=%ld, b_elements=%ld, out_elements=%ld\n",
             num_elements, b_elements, out_elements);
    ndcDebug("cmmdc_hw_mul_fp32: a_bytes=%zu, b_bytes=%zu, out_bytes=%zu\n",
             a_bytes, b_bytes, out_bytes);
  
    // Get host pointers for data buffers
    const float* input_f32 = (const float*)a->data;
    const float* other_f32 = (const float*)b->data;
    float* out_f32 = (float*)out->data;
    
    // Check if other is a scalar
    int use_scalar = (b_elements == 1);
    float scalar_value = use_scalar ? other_f32[0] : 0.0f;
    
    // Get device pointers for data buffers
    ndcDebug("Getting device pointers for data buffers\n");
    ndcDebug("  input_f32=%p, other_f32=%p, out_f32=%p\n", input_f32, other_f32, out_f32);
    
    void* input_d_ptr = NULL;
    void* other_d_ptr = NULL;
    void* out_d_ptr = NULL;
    if (NDC_SUCCESS != ndcMemGetDevicePointer(&input_d_ptr, (void*)input_f32) ||
        NDC_SUCCESS != ndcMemGetDevicePointer(&out_d_ptr, (void*)out_f32)) {
      ndcDebug("Failed to get device pointers for data buffers\n");
      return SPEL_STATUS_FAILURE;
    }
    // Only get device pointer for other if not using scalar
    if (!use_scalar) {
      if (NDC_SUCCESS != ndcMemGetDevicePointer(&other_d_ptr, (void*)other_f32)) {
        ndcDebug("Failed to get device pointer for other buffer\n");
        return SPEL_STATUS_FAILURE;
      }
    }
    ndcDebug("  input_d_ptr=%p, other_d_ptr=%p, out_d_ptr=%p, use_scalar=%d\n",
             input_d_ptr, other_d_ptr, out_d_ptr, use_scalar);
  
    // Allocate args structure using NDC memory allocation
    ndcDebug("Allocating args structure\n");
    MulArgs* args = NULL;
    NDCresult ret = ndcMemAlloc((void**)&args, sizeof(MulArgs));
    if (ret != NDC_SUCCESS) {
      ndcDebug("Failed to allocate mul args\n");
      return SPEL_STATUS_FAILURE;
    }
  
    // Populate kernel args with device addresses
    ndcDebug("Populating kernel args\n");
    args->input_d = (uint64_t)input_d_ptr;
    args->other_d = (uint64_t)other_d_ptr;
    args->out_d = (uint64_t)out_d_ptr;
    args->num_elements = num_elements;
    args->scalar = scalar_value;  // Scalar value for scalar multiplication
    args->use_scalar = use_scalar;  // Flag to indicate if scalar should be used
  
    ndcDebug("mul args: input_d=0x%lx, other_d=0x%lx, out_d=0x%lx, num_elements=%ld, scalar=%.4f, use_scalar=%d\n",
             args->input_d, args->other_d, args->out_d, args->num_elements, args->scalar, args->use_scalar);
  
    // Get device pointer for args
    ndcDebug("Getting device pointer for args\n");
    void* args_d_ptr = NULL;
    if (NDC_SUCCESS != ndcMemGetDevicePointer(&args_d_ptr, args)) {
      ndcDebug("Failed to get device pointer for args\n");
      ndcMemFree(args);
      return SPEL_STATUS_FAILURE;
    }
    ndcDebug("  args_d_ptr=%p\n", args_d_ptr);
    ndcMemFlushCpuCache(args, sizeof(MulArgs));
  
    // Use global context - NDC must be initialized
    ndcDebug("Using global NDC context\n");
    if (!g_ndc_initialized) {
      ndcDebug("NDC not initialized, cannot launch kernel\n");
      return SPEL_STATUS_FAILURE;
    }
    
    ndcDebug("Launching with global function\n");
    // Look up the mul_main function from the kernel map
    auto it = g_kernel_functions.find("mul_main");
    if (it != g_kernel_functions.end() && it->second != nullptr) {
      ndcLaunchFunc(it->second, (void*)args_d_ptr);
    } else {
      ndcDebug("mul_main function not found in kernel map, skipping kernel launch\n");
      return SPEL_STATUS_FAILURE;
    }
    ndcDebug("mul kernel launched successfully\n");
  
    // Flush CPU cache for output buffer to ensure we read the latest data
    ndcMemFlushCpuCache(out_f32, out_bytes);
  
    // Free args structure
    ndcDebug("Freeing args structure\n");
    ndcMemFree(args);
  
    ndcDebug("cmmdc_hw_mul_fp32: completed successfully\n");
    return SPEL_STATUS_SUCCESS;
  }
  
  /**
   * @brief Element-wise multiplication dispatch function
   *
   * This function dispatches to the appropriate multiplication implementation
   * based on the tensor dtypes.
   *
   * @param a First input tensor
   * @param b Second input tensor
   * @param out Output tensor
   * @return SPEL_STATUS_SUCCESS on success, error code otherwise
   */
  SpelStatus cmmdc_hw_mul(
      const SpelTensorDesc* a,
      const SpelTensorDesc* b,
      SpelTensorDesc* out) {
    if (!a || !b || !out) {
      ndcDebug("cmmdc_hw_mul: nullptr input detected (a=%p, b=%p, out=%p)\n", a, b, out);
      return SPEL_STATUS_FAILURE;
    }
    
    ndcDebug("cmmdc_hw_mul: a_dtype=%d, b_dtype=%d, out_dtype=%d\n",
             a->dtype, b->dtype, out->dtype);
    
    // Dispatch based on dtype
    switch (a->dtype) {
      case SPEL_DTYPE_FLOAT32:
        // Check environment variable at runtime to enable/disable hardware mul
        if (getenv("ENABLE_CMMDC_HW_MUL_FP32") != nullptr) {
          return cmmdc_hw_mul_fp32(a, b, out);
        } else {
          return SPEL_STATUS_NOT_IMPLEMENTED;
        }
  
      case SPEL_DTYPE_FLOAT16:
        return SPEL_STATUS_NOT_IMPLEMENTED;
        
      case SPEL_DTYPE_BFLOAT16:
        return SPEL_STATUS_NOT_IMPLEMENTED;
  
      case SPEL_DTYPE_FLOAT64:
        // TODO: Add float64 support
        return SPEL_STATUS_NOT_IMPLEMENTED;
  
      default:
        // Other dtypes not supported for mul
        return SPEL_STATUS_NOT_IMPLEMENTED;
    }
  }

  static SpelStatus cmmdc_hw_div_fp32(
      SpelTensorDesc* self,
      const SpelTensorDesc* other,
      SpelTensorDesc* out,
      float alpha) {
    ndcDebug("cmmdc_hw_div_fp32: starting\n");
    
    // Element-wise division kernel for FP32 tensors
    // Supports both tensor-tensor and tensor-scalar division
    
    if (!self || !other || !out) {
      ndcDebug("cmmdc_hw_div_fp32: nullptr input detected (self=%p, other=%p, out=%p)\n", self, other, out);
      return SPEL_STATUS_FAILURE;
    }
    
    // Validate dtypes - all must be FP32
    if (self->dtype != SPEL_DTYPE_FLOAT32 ||
        other->dtype != SPEL_DTYPE_FLOAT32 ||
        out->dtype != SPEL_DTYPE_FLOAT32) {
      ndcDebug("cmmdc_hw_div_fp32: dtype mismatch (self=%d, other=%d, out=%d) - only FP32 supported\n",
               self->dtype, other->dtype, out->dtype);
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    // Check if tensors are contiguous - only support contiguous case
    if (!self->is_contiguous) {
      ndcDebug("cmmdc_hw_div_fp32: input tensor 'self' is not contiguous\n");
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    if (!other->is_contiguous) {
      ndcDebug("cmmdc_hw_div_fp32: input tensor 'other' is not contiguous\n");
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    if (!out->is_contiguous) {
      ndcDebug("cmmdc_hw_div_fp32: output tensor 'out' is not contiguous\n");
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    // Calculate number of elements in input tensor
    int64_t num_elements = 1;
    for (int i = 0; i < self->ndim; i++) {
      num_elements *= self->shape[i];
    }
    
    // Calculate number of elements in other tensor
    int64_t other_elements = 1;
    for (int i = 0; i < other->ndim; i++) {
      other_elements *= other->shape[i];
    }
    
    // Calculate number of elements in output tensor
    int64_t out_elements = 1;
    for (int i = 0; i < out->ndim; i++) {
      out_elements *= out->shape[i];
    }
    
    // Support scalar broadcasting: other can be a scalar (1 element)
    if (other_elements != 1 && other_elements != num_elements) {
      ndcDebug("cmmdc_hw_div_fp32: element count mismatch (self=%ld, other=%ld) - broadcasting not supported\n",
               num_elements, other_elements);
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    // Validate output has same number of elements as input
    if (num_elements != out_elements) {
      ndcDebug("cmmdc_hw_div_fp32: output element count mismatch (self=%ld, out=%ld)\n",
               num_elements, out_elements);
      return SPEL_STATUS_NOT_IMPLEMENTED;
    }
    
    // Calculate buffer sizes
    size_t self_bytes = (size_t)num_elements * sizeof(float);
    size_t other_bytes = (size_t)other_elements * sizeof(float);
    size_t out_bytes = (size_t)out_elements * sizeof(float);
    
    ndcDebug("cmmdc_hw_div_fp32: num_elements=%ld, other_elements=%ld, out_elements=%ld\n",
             num_elements, other_elements, out_elements);
    ndcDebug("cmmdc_hw_div_fp32: self_bytes=%zu, other_bytes=%zu, out_bytes=%zu\n",
             self_bytes, other_bytes, out_bytes);
  
    // Get host pointers for data buffers
    const float* input_f32 = (const float*)self->data;
    const float* other_f32 = (const float*)other->data;
    float* out_f32 = (float*)out->data;
    
    // Check if other is a scalar
    int use_scalar = (other_elements == 1);
    float scalar_value = use_scalar ? other_f32[0] : 0.0f;
    
    // Get device pointers for data buffers
    ndcDebug("Getting device pointers for data buffers\n");
    ndcDebug("  input_f32=%p, other_f32=%p, out_f32=%p\n", input_f32, other_f32, out_f32);
    
    void* input_d_ptr = NULL;
    void* other_d_ptr = NULL;
    void* out_d_ptr = NULL;
    if (NDC_SUCCESS != ndcMemGetDevicePointer(&input_d_ptr, (void*)input_f32) ||
        NDC_SUCCESS != ndcMemGetDevicePointer(&out_d_ptr, (void*)out_f32)) {
      ndcDebug("Failed to get device pointers for data buffers\n");
      return SPEL_STATUS_FAILURE;
    }
    // Only get device pointer for other if not using scalar
    if (!use_scalar) {
      if (NDC_SUCCESS != ndcMemGetDevicePointer(&other_d_ptr, (void*)other_f32)) {
        ndcDebug("Failed to get device pointer for other buffer\n");
        return SPEL_STATUS_FAILURE;
      }
    }
    ndcDebug("  input_d_ptr=%p, other_d_ptr=%p, out_d_ptr=%p, use_scalar=%d\n",
             input_d_ptr, other_d_ptr, out_d_ptr, use_scalar);
  
    // Allocate args structure using NDC memory allocation
    ndcDebug("Allocating args structure\n");
    DivArgs* args = NULL;
    NDCresult ret = ndcMemAlloc((void**)&args, sizeof(DivArgs));
    if (ret != NDC_SUCCESS) {
      ndcDebug("Failed to allocate div args\n");
      return SPEL_STATUS_FAILURE;
    }
  
    // Populate kernel args with device addresses
    ndcDebug("Populating kernel args\n");
    args->input_d = (uint64_t)input_d_ptr;
    args->other_d = (uint64_t)other_d_ptr;
    args->out_d = (uint64_t)out_d_ptr;
    args->num_elements = num_elements;
    args->alpha = alpha;
    args->scalar = scalar_value;
    args->use_scalar = use_scalar;
  
    ndcDebug("div args: input_d=0x%lx, other_d=0x%lx, out_d=0x%lx, num_elements=%ld, alpha=%.4f, scalar=%.4f, use_scalar=%d\n",
             args->input_d, args->other_d, args->out_d, args->num_elements, args->alpha, args->scalar, args->use_scalar);
  
    // Get device pointer for args
    ndcDebug("Getting device pointer for args\n");
    void* args_d_ptr = NULL;
    if (NDC_SUCCESS != ndcMemGetDevicePointer(&args_d_ptr, args)) {
      ndcDebug("Failed to get device pointer for args\n");
      ndcMemFree(args);
      return SPEL_STATUS_FAILURE;
    }
    ndcDebug("  args_d_ptr=%p\n", args_d_ptr);
    ndcMemFlushCpuCache(args, sizeof(DivArgs));
  
    // Use global context - NDC must be initialized
    ndcDebug("Using global NDC context\n");
    if (!g_ndc_initialized) {
      ndcDebug("NDC not initialized, cannot launch kernel\n");
      return SPEL_STATUS_FAILURE;
    }
    
    ndcDebug("Launching with global function\n");
    // Look up the div_main function from the kernel map
    auto it = g_kernel_functions.find("div_main");
    if (it != g_kernel_functions.end() && it->second != nullptr) {
      ndcLaunchFunc(it->second, (void*)args_d_ptr);
    } else {
      ndcDebug("div_main function not found in kernel map, skipping kernel launch\n");
      return SPEL_STATUS_FAILURE;
    }
    ndcDebug("div kernel launched successfully\n");
  
    // Flush CPU cache for output buffer to ensure we read the latest data
    ndcMemFlushCpuCache(out_f32, out_bytes);
  
    // Free args structure
    ndcDebug("Freeing args structure\n");
    ndcMemFree(args);
  
    ndcDebug("cmmdc_hw_div_fp32: completed successfully\n");
    return SPEL_STATUS_SUCCESS;
  }

SpelStatus cmmdc_hw_div_(
    SpelTensorDesc* self,
    const SpelTensorDesc* other) {
    // In-place division: self = self / other * alpha
    
    if (!self || !other) {
      ndcDebug("cmmdc_hw_div_: nullptr input detected (self=%p, other=%p)\n", self, other);
      return SPEL_STATUS_FAILURE;
    }
    
    ndcDebug("cmmdc_hw_div_: self_dtype=%d, other_dtype=%d\n",
             self->dtype, other->dtype);
    
    // Check dtypes match
    if (self->dtype != other->dtype) {
      ndcDebug("cmmdc_hw_div_: dtype mismatch - self and other must have same dtype\n");
      return SPEL_STATUS_FAILURE;
    }
    
    // Check shapes are compatible (broadcasting not supported for now)
    if (self->ndim != other->ndim) {
      // Allow scalar broadcasting
      int other_is_scalar = 1;
      for (int i = 0; i < other->ndim; i++) {
        if (other->shape[i] != 1) {
          other_is_scalar = 0;
          break;
        }
      }
      if (!other_is_scalar) {
        ndcDebug("cmmdc_hw_div_: shape mismatch - ndim differs and other is not scalar\n");
        return SPEL_STATUS_FAILURE;
      }
    } else {
      for (int i = 0; i < self->ndim; i++) {
        if (self->shape[i] != other->shape[i]) {
          // Check if other is scalar in this dimension
          if (other->shape[i] != 1) {
            ndcDebug("cmmdc_hw_div_: shape mismatch at dimension %d\n", i);
            return SPEL_STATUS_FAILURE;
          }
        }
      }
    }
    
    // Dispatch based on dtype
    switch (self->dtype) {
      case SPEL_DTYPE_FLOAT32:
        // Check environment variable at runtime to enable/disable hardware div
        if (getenv("ENABLE_CMMDC_HW_DIV_FP32") != nullptr) {
          return cmmdc_hw_div_fp32(self, other, self, 1.0f);
        } else {
          return SPEL_STATUS_NOT_IMPLEMENTED;
        }
  
      case SPEL_DTYPE_FLOAT16:
        return SPEL_STATUS_NOT_IMPLEMENTED;
        
      case SPEL_DTYPE_BFLOAT16:
        return SPEL_STATUS_NOT_IMPLEMENTED;
  
      case SPEL_DTYPE_FLOAT64:
        // TODO: Add float64 support
        return SPEL_STATUS_NOT_IMPLEMENTED;
  
      default:
        // Other dtypes not supported for div
        return SPEL_STATUS_NOT_IMPLEMENTED;
    }
  }

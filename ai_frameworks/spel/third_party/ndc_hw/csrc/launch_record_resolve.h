/*
 * Pure index/overflow arithmetic for resolving a deferred event pair against
 * the ndc_hw launch-record ring.
 *
 * This header is intentionally free of any hardware/runtime dependency (no
 * ndc.h, no atomics, no g_rings) so it can be compiled directly into the
 * hardware-free C++ test. ndc_hw_event_elapsed_ns (csrc/compute.cpp)
 * owns everything that is NOT pure arithmetic — the cache flush (visibility),
 * the per-device drop-counter bump, and the record field reads — and maps each
 * status returned here 1:1 onto an observable result:
 *
 * NDC_RESOLVE_OK          -> flush(first,last), read timestamps, return
 *                                  delta
 * NDC_RESOLVE_HOST_ONLY   -> return 0   (no device work between the
 *                                  events)
 * NDC_RESOLVE_PENDING     -> return 0   (launches not yet submitted)
 * NDC_RESOLVE_OVERWRITTEN -> drops++, return -1  (ring lapped; data gone)
 *
 * Keeping the overflow test against this pure function means the
 * overwrite-detection arithmetic is verified without device/driver.
 */

#ifndef NDC_HW_LAUNCH_RECORD_RESOLVE_H
#define NDC_HW_LAUNCH_RECORD_RESOLVE_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum NdcResolveStatus {
  NDC_RESOLVE_OK = 0,
  NDC_RESOLVE_HOST_ONLY = 1,
  NDC_RESOLVE_PENDING = 2,
  NDC_RESOLVE_OVERWRITTEN = 3
} NdcResolveStatus;

/*
 * Resolve a [start_pos, end_pos_exclusive) event span into ring slot indices.
 *
 *   capacity            ring slot count (power of two not required).
 *   start_pos           submission counter captured by the start event.
 *   end_pos_exclusive   submission counter captured by the end event (e->pos).
 *                       The last device record of the span is end_pos_exclusive
 * - 1. latest              current ring write_idx (one past the newest
 * submission). out_first_idx/out_last_idx  written only when the result is
 * NDC_RESOLVE_OK.
 *
 * A span is recoverable only while its oldest record is still inside the
 * capacity window behind `latest`: latest - start_pos <= capacity. Once the
 * span's first record has been lapped, the data is gone and we report
 * NDC_RESOLVE_OVERWRITTEN rather than returning stale bytes.
 */
static inline NdcResolveStatus ndc_hw_resolve_indices(
    uint64_t capacity,
    uint64_t start_pos,
    uint64_t end_pos_exclusive,
    uint64_t latest,
    uint64_t* out_first_idx,
    uint64_t* out_last_idx) {
  if (capacity == 0) {
    return NDC_RESOLVE_PENDING;
  }
  // No device work was submitted between the two markers => host-only span.
  if (end_pos_exclusive <= start_pos) {
    return NDC_RESOLVE_HOST_ONLY;
  }
  const uint64_t end_pos = end_pos_exclusive - 1; // last device record of span
  // Launches not actually submitted yet (shouldn't happen under sync exec).
  if (end_pos >= latest) {
    return NDC_RESOLVE_PENDING;
  }
  // Oldest record lapped out of the capacity window => unrecoverable.
  if (latest - start_pos > capacity) {
    return NDC_RESOLVE_OVERWRITTEN;
  }
  if (out_first_idx != NULL) {
    *out_first_idx = start_pos % capacity;
  }
  if (out_last_idx != NULL) {
    *out_last_idx = end_pos % capacity;
  }
  return NDC_RESOLVE_OK;
}

#ifdef __cplusplus
}
#endif

#endif // NDC_HW_LAUNCH_RECORD_RESOLVE_H

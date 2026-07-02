/* GTest 4 — cmmdc_hw launch-record ring overflow / resolution arithmetic.
 *
 * Exercises the pure resolver
 * (third_party/cmmdc_hw/csrc/launch_record_resolve.h) with no NDC hardware, no
 * libndc, and no libtorch_spel. The resolver is the hardware-free core of
 * cmmdc_hw_event_elapsed_ns: it decides host-only vs pending vs overwritten vs
 * OK and computes the ring slot indices. The backend wrapper maps each status
 * onto the observable result (return 0, return -1 + drop bump, or read+return
 * delta), so verifying the arithmetic here verifies the overflow/drop behavior
 * end-to-end without /dev/dax.
 */

#include <gtest/gtest.h>

#include <third_party/cmmdc_hw/csrc/launch_record_resolve.h>

namespace {

// A tiny capacity makes overflow reachable in a handful of launches, the same
// way GTest would drive a tiny test ring on hardware.
constexpr uint64_t kCap = 4;

// In-window span resolves OK and yields the expected wrapped slot indices.
TEST(CmmdcHwRing, InWindowSpanResolvesOk) {
  uint64_t first = 999, last = 999;
  // start=2, end_exclusive=4 (records 2 and 3 are the span), latest=4.
  auto st = cmmdc_hw_resolve_indices(kCap, 2, 4, 4, &first, &last);
  EXPECT_EQ(st, CMMDC_RESOLVE_OK);
  EXPECT_EQ(first, 2u % kCap);
  EXPECT_EQ(last, 3u % kCap);
}

// Indices wrap modulo capacity once the submission counter exceeds capacity.
TEST(CmmdcHwRing, IndicesWrapModuloCapacity) {
  uint64_t first = 0, last = 0;
  // start=5, end_exclusive=7 => last record 6; latest=7; window: 7-5=2 <= 4.
  auto st = cmmdc_hw_resolve_indices(kCap, 5, 7, 7, &first, &last);
  EXPECT_EQ(st, CMMDC_RESOLVE_OK);
  EXPECT_EQ(first, 5u % kCap); // 1
  EXPECT_EQ(last, 6u % kCap); // 2
}

// No device work between the markers => host-only span => caller returns 0.
TEST(CmmdcHwRing, HostOnlyWhenNoLaunchBetween) {
  auto st = cmmdc_hw_resolve_indices(kCap, 3, 3, 3, nullptr, nullptr);
  EXPECT_EQ(st, CMMDC_RESOLVE_HOST_ONLY);
}

// end_exclusive < start (reversed) is also treated as host-only (no forward
// device work), matching the e->pos <= s->pos gate.
TEST(CmmdcHwRing, ReversedSpanIsHostOnly) {
  auto st = cmmdc_hw_resolve_indices(kCap, 5, 3, 6, nullptr, nullptr);
  EXPECT_EQ(st, CMMDC_RESOLVE_HOST_ONLY);
}

// The end record hasn't been submitted yet (end_pos >= latest) => pending => 0.
TEST(CmmdcHwRing, PendingWhenEndNotYetSubmitted) {
  // end_exclusive=5 => last record 4; latest=4 means record 4 not submitted.
  auto st = cmmdc_hw_resolve_indices(kCap, 2, 5, 4, nullptr, nullptr);
  EXPECT_EQ(st, CMMDC_RESOLVE_PENDING);
}

// Span's oldest record lapped out of the capacity window => OVERWRITTEN. The
// wrapper bumps the drop counter and returns -1 for exactly this status.
TEST(CmmdcHwRing, OverwrittenWhenOldestRecordLapped) {
  // start=2, latest=10 => 10-2=8 > capacity 4 => the slot for pos 2 was reused.
  auto st = cmmdc_hw_resolve_indices(kCap, 2, 4, 10, nullptr, nullptr);
  EXPECT_EQ(st, CMMDC_RESOLVE_OVERWRITTEN);
}

// Boundary: a span whose oldest record sits exactly at the window edge
// (latest - start == capacity) is still recoverable, not yet overwritten.
TEST(CmmdcHwRing, WindowEdgeIsStillRecoverable) {
  uint64_t first = 0, last = 0;
  // start=2, latest=6 => 6-2=4 == capacity => still inside the window.
  auto st = cmmdc_hw_resolve_indices(kCap, 2, 4, 6, &first, &last);
  EXPECT_EQ(st, CMMDC_RESOLVE_OK);
  EXPECT_EQ(first, 2u % kCap);
  EXPECT_EQ(last, 3u % kCap);
}

// One past the edge (latest - start == capacity + 1) is overwritten.
TEST(CmmdcHwRing, OnePastWindowEdgeIsOverwritten) {
  auto st = cmmdc_hw_resolve_indices(kCap, 2, 4, 7, nullptr, nullptr);
  EXPECT_EQ(st, CMMDC_RESOLVE_OVERWRITTEN);
}

// A zero-capacity ring (profiling never enabled) resolves to pending, never a
// divide-by-zero in the modulo.
TEST(CmmdcHwRing, ZeroCapacityIsPending) {
  auto st = cmmdc_hw_resolve_indices(0, 0, 1, 1, nullptr, nullptr);
  EXPECT_EQ(st, CMMDC_RESOLVE_PENDING);
}

} // namespace

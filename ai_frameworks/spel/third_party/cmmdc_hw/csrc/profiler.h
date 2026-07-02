/* cmmdc_hw deferred device-timing ops (SpelProfilerOps contract).
 *
 * Pure-C signatures matching include/spel_backend_interface.h SpelProfilerOps.
 * Defined in csrc/compute.cpp; wired into the descriptor in
 * cmmdc_hw_backend.cpp. See kernels/include/launch_record.h for the
 * device-written record layout this resolves against.
 */
#ifndef CMMDC_HW_PROFILER_H
#define CMMDC_HW_PROFILER_H

#include <cstdint>

extern "C" {

int cmmdc_hw_prof_supported(int local_device);
void cmmdc_hw_prof_set_enabled(int local_device, int enabled);
void* cmmdc_hw_event_create(int local_device);
void cmmdc_hw_event_destroy(void* ev);
void cmmdc_hw_event_record(void* ev, int local_device);
int64_t cmmdc_hw_event_elapsed_ns(const void* start, const void* end);

// Per-device count of resolutions that hit an overwritten ring record. Read
// for telemetry; never silently returns stale data (Step 7).
uint64_t cmmdc_hw_profiler_drop_count(int local_device);

} // extern "C"

#endif // CMMDC_HW_PROFILER_H

/*
 * Copyright (c) Samsung Electronics Co., Ltd. and its affiliates.
 * Deferred launch-record: a device-written timestamp slot for profiler timing.
 *
 * One record per kernel launch. The device (kernel process) writes t_start_ns
 * and t_end_ns at the kernel-body boundaries and sets `completed`; the host
 * backend reads them back later to resolve elapsed device time. This is the
 * CUDA-event-style deferred contract: the host samples nothing at launch time,
 * so host launch overhead is never folded into the measured device span.
 *
 * Shared verbatim between the cross-compiled kernel (gemm_fp32.c) and the host
 * backend (cmmdc_hw compute.cpp) so both agree on the byte layout in CXL/DAX.
 */

#ifndef CMMDC_LAUNCH_RECORD_H
#define CMMDC_LAUNCH_RECORD_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct CmmdcLaunchRecord {
  uint64_t kernel_id; // monotonic submission index that owns this slot
  int32_t completed; // 0 until the kernel finishes writing this record
  int32_t _pad; // explicit padding so the layout is identical host/device
  int64_t t_start_ns; // device clock at kernel-body entry
  int64_t t_end_ns; // device clock at kernel-body exit
};

#ifdef __cplusplus
}
#endif

#endif // CMMDC_LAUNCH_RECORD_H

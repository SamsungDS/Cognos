#!/bin/bash
me=$$
for pat in "drive_run.sh v0519_wt" "run-mlperfep-nex-l35.sh" "inference_endpoint|inference-endpoint benchmark" "l35_monitor.sh" "docker logs -f --since 1s"; do
  for p in $(pgrep -f "$pat"); do [ "$p" != "$me" ] && [ "$p" != "$PPID" ] && kill "$p" 2>/dev/null; done
done
sleep 3
pgrep -af "drive_run|run-mlperfep|inference-endpoint benchmark|l35_monitor" | grep -v -e pgrep -e cleanup_runs
cd /root/mlperf_l35
for d in run_v0519_wt_lpm778 run_v0519_wt_fcfs778; do [ -d $d ] && mv $d ${d}_aborted_$(date +%H%M); done
[ -d amoprof_results_v0519_wt_lpm778 ] && mv amoprof_results_v0519_wt_lpm778 amoprof_results_v0519_wt_lpm778_aborted_1727
ls -d run_v0519_wt* amoprof_results_v0519_wt* 2>/dev/null
docker ps --format "{{.Names}} {{.Status}}" | grep sglang
echo cleanup-done

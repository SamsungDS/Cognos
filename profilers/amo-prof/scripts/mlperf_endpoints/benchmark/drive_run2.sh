#!/bin/bash
# drive_run.sh <label>   — runs warmup+measured with the L3.5 monitor alongside (testhost201)
L=$1; OUT=/root/mlperf_l35/run_$L
mkdir -p $OUT
/root/mlperf_l35/l35_monitor.sh $OUT 15 > $OUT/monitor.out 2>&1 &
MON=$!
cd /root/git/mlperfep && source /root/venv-mlperfep/bin/activate
./${RUN_SCRIPT:-run-mlperfep-nex-l35.sh} new > $OUT/run.out 2>&1
echo "run rc=$?" >> $OUT/run.out
kill $MON; sleep 2; pkill -f "docker logs -f --since 1s config-sglang_service-1"
echo DONE > $OUT/STATUS

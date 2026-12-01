#!/bin/bash
# lc_phase.sh <yaml> <out_dir> — one measured run with the L3.5 monitor (testhost201)
Y=$1; OUT=$2; mkdir -p $OUT
cd /root/git/mlperfep && source /root/venv-mlperfep/bin/activate
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
/root/mlperf_l35/l35_monitor.sh $OUT/mon 15 > /dev/null 2>&1 & MON=$!
echo "Start Time: $(date +%s)" > $OUT/run.out
inference-endpoint benchmark from-config -c $Y --report-dir $OUT/report --timeout 4000 > $OUT/run.log 2>&1
echo "rc=$?" >> $OUT/run.out; echo "End Time: $(date +%s)" >> $OUT/run.out
kill $MON; sleep 2; for p in $(pgrep -f "docker logs -f --since 1s"); do kill $p; done
echo DONE > $OUT/STATUS

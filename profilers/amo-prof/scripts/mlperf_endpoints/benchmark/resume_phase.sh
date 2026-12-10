#!/bin/bash
# resume_phase.sh <A|B> <out_dir>  — one phase of the resume test (testhost201)
PH=$1; OUT=$2; mkdir -p $OUT
cd /root/git/mlperfep && source /root/venv-mlperfep/bin/activate
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
[ "$PH" = B ] && { /root/mlperf_l35/l35_monitor.sh $OUT/mon 15 > /dev/null 2>&1 & MON=$!; }
echo "Phase $PH Start Time: $(date +%s)" > $OUT/phase_$PH.out
inference-endpoint benchmark from-config -c gemma4/gemma4_31b_agentic_nex_resume24_$PH.yaml --report-dir $OUT/report_$PH --timeout 2400 >> $OUT/phase_$PH.log 2>&1
echo "rc=$?" >> $OUT/phase_$PH.out
echo "Phase $PH End Time: $(date +%s)" >> $OUT/phase_$PH.out
[ -n "$MON" ] && { kill $MON; sleep 2; for p in $(pgrep -f "docker logs -f --since 1s"); do kill $p; done; }
echo DONE > $OUT/STATUS_$PH

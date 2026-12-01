#!/bin/bash
# Inline-accuracy comparison: BF16 KV vs FP8 (e5m2) KV, same 20-min agentic run, lpm, write_through, L3.5 on.
R="$(cd "$(dirname "$0")" && pwd)/r.sh"; CFG=/root/git/cama/AIOps/config
until grep -aq "RESUME FP8 CHAIN DONE\|START FAILED" ${LOG_DIR:-/tmp}/chain_resume_fp8.log; do sleep 60; done
for V in override l35_fp8; do
  COMPOSE="docker compose -f sglang_compose.yml -f /root/mlperf_l35/v0519/compose_0519_$V.yml"
  OUT=/root/mlperf_l35/acc_${V}_$(date +%m%d%H%M)
  echo "[$(date +%T)] === accuracy $V -> $OUT"
  $R testhost201 "cd $CFG && $COMPOSE down 2>&1 | tail -1; cd /root/cama/AIOps/config && docker compose -p cognos-sglang -f sglang_compose.yml down 2>&1 | tail -1; cd $CFG && setsid nohup $COMPOSE up -d --remove-orphans > /dev/null 2>&1 < /dev/null & sleep 5"
  ok=0; for i in $(seq 1 60); do s=$($R testhost201 'h=$(curl -s -m5 -o /dev/null -w "%{http_code}" localhost:30000/health); e=$(docker logs config-sglang_service-1 2>&1 | grep -cE "Traceback|Warmup put failed after"); echo "$h $e"'); echo "$s" | grep -qE '^200 0' && { ok=1; break; }; echo "$s" | grep -qE ' [1-9]' && break; sleep 30; done
  [ $ok = 1 ] || { echo "[$(date +%T)] SGLANG START FAILED ($V)"; continue; }
  $R testhost201 "docker logs config-sglang_service-1 2>&1 | grep -m1 Running: | grep -oE 'kv-cache-dtype [a-z0-9_]+' ; mkdir -p $OUT; cd /root/git/mlperfep && source /root/venv-mlperfep/bin/activate && export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 && inference-endpoint benchmark from-config -c gemma4/gemma4_31b_agentic_nex_l35_acc.yaml --report-dir $OUT/report --timeout 3600 > $OUT/run.log 2>&1; echo rc=\$?; grep -E 'Total samples (issued|failed)|QPS|TPS' $OUT/report/report.txt | tr '\n' ' '; echo; find $OUT/report -name 'scores.json' -exec cat {} \; | head -c 1500; echo"
done
echo "[$(date +%T)] ACC CHAIN DONE"

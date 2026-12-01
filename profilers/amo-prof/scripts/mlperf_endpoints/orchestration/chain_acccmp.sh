#!/bin/bash
R="$(cd "$(dirname "$0")" && pwd)/r.sh"; CFG=/root/git/cama/AIOps/config
K=$($R testhost201 "grep -m1 '^CAMA_SGL_CONFIG_ADMIN_API_KEY=' $CFG/sglang_compose/sglang_current.env | cut -d= -f2")
for V in noL35 noL35_fp8; do
  COMPOSE="docker compose -f sglang_compose.yml -f /root/mlperf_l35/v0519/compose_0519_$V.yml"
  echo "[$(date +%T)] === $V"
  $R testhost201 "cd $CFG && docker compose -f sglang_compose.yml -f /root/mlperf_l35/v0519/compose_0519_l35_fp8.yml down 2>&1 | tail -1; $COMPOSE down 2>&1 | tail -1; setsid nohup $COMPOSE up -d --remove-orphans > /dev/null 2>&1 < /dev/null & sleep 5"
  ok=0; for i in $(seq 1 60); do s=$($R testhost201 'h=$(curl -s -m5 -o /dev/null -w "%{http_code}" localhost:30000/health); e=$(docker logs config-sglang_service-1 2>&1 | grep -c Traceback); echo "$h $e"'); echo "$s" | grep -qE '^200 0' && { ok=1; break; }; echo "$s" | grep -qE ' [1-9]' && break; sleep 30; done
  [ $ok = 1 ] || { echo "SGLANG START FAILED ($V)"; exit 1; }
  $R testhost201 "docker logs config-sglang_service-1 2>&1 | grep -m1 Running: | grep -oE 'kv-cache-dtype [a-z0-9_]+|hicache-storage-backend [a-z]+' | tr '\n' ' '; echo"
  if [ $V = noL35 ]; then for rep in 1 2; do $R testhost201 "cd /root/mlperf_l35 && python3 acc_compare.py gen bf16_rep$rep $K 100"; done
  else $R testhost201 "cd /root/mlperf_l35 && python3 acc_compare.py gen fp8_e5m2 $K 100"; fi
done
$R testhost201 "cd /root/mlperf_l35 && python3 acc_compare.py cmp bf16_rep1 bf16_rep2 fp8_e5m2"
echo "[$(date +%T)] ACCCMP DONE"

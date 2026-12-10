#!/bin/bash
# sweep_run.sh <label> <compose_override> [restart_store yes|no]
R="$(cd "$(dirname "$0")" && pwd)/r.sh"; LABEL=$1; OVR=$2; RS=${3:-yes}
CFG=/root/git/cama/AIOps/config; COMPOSE="docker compose -f sglang_compose.yml -f $OVR"
$R testhost201 "cd $CFG && $COMPOSE down 2>&1 | tail -1"
if [ "$RS" = yes ]; then
  $R testhost304 'cd /root/git/cama && ./AIOps/deploy.sh stop --ai-memory-node >/tmp/mc_stop_s.log 2>&1; for i in $(seq 1 60); do n=$(docker ps -q -f name=config-cognos-mc | wc -l); f=$(numactl -H | grep "node 0 free" | awk "{print \$4}"); [ $n -eq 0 ] && [ "$f" -gt 240000 ] && break; sleep 10; done; sync; echo 3 > /proc/sys/vm/drop_caches; ./AIOps/deploy.sh start --ai-memory-node >/tmp/mc_start_s.log 2>&1; for i in $(seq 1 30); do c=$(curl -s localhost:9003/metrics | grep -E "^master_total_capacity_bytes " | awk "{print \$2}"); [ -n "$c" ] && [ "${c%.*}" != "0" ] && break; sleep 10; done; curl -s localhost:9003/metrics | grep -E "^(master_total_capacity_bytes|master_key_count) " | tr "\n" " "; echo'
fi
$R testhost201 "cd $CFG && setsid nohup $COMPOSE up -d --remove-orphans > /dev/null 2>&1 < /dev/null & sleep 5"
for i in $(seq 1 60); do
  s=$($R testhost201 'h=$(curl -s -m5 -o /dev/null -w "%{http_code}" localhost:30000/health); e=$(docker logs config-sglang_service-1 2>&1 | grep -cE "Traceback|Warmup put failed after"); echo "$h $e"')
  echo "$s" | grep -qE '^200 0' && break
  echo "$s" | grep -qE ' [1-9]' && { echo "SGLANG START FAILED: $s"; $R testhost201 'docker logs config-sglang_service-1 2>&1 | grep -E "Error|error" | tail -5 | cut -c1-200'; exit 1; }
  sleep 30
done
$R testhost201 "docker logs config-sglang_service-1 2>&1 | grep -m1 Running: | grep -oE 'kv-cache-dtype [a-z0-9_]+|hicache-write-policy [a-z_]+|hicache-storage-backend [a-z]+' | tr '\n' ' '; echo"
K=$($R testhost201 "grep -m1 '^CAMA_SGL_CONFIG_ADMIN_API_KEY=' $CFG/sglang_compose/sglang_current.env | cut -d= -f2")
$R testhost201 "cd /root/mlperf_l35 && python3 ttft_sweep.py $K $LABEL 16000 32000 64000 128000"
echo "SWEEP $LABEL DONE"

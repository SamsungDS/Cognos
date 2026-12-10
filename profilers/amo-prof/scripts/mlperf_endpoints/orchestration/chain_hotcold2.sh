#!/bin/bash
# Hot/cold long-context runs: L2 x1.85 with and without L3.5. Never stops other deployments: aborts instead.
R="$(cd "$(dirname "$0")" && pwd)/r.sh"; CFG=/root/git/cama/AIOps/config; M=/root/mlperf_l35; DS=loogle_hotcold_long
guard() {
  f=$($R testhost201 'docker ps --format "{{.Names}}" | grep -i sglang | grep -v "^config-sglang_service-1$"')
  [ -n "$f" ] && { echo "[$(date +%T)] ABORT: other SGLang running on testhost201: $f"; exit 2; }
  g=$($R testhost304 'docker ps --format "{{.Names}}" | grep -i cognos | grep -v "^config-cognos-mc"')
  [ -n "$g" ] && { echo "[$(date +%T)] ABORT: other Mooncake stack running on testhost304: $g"; exit 2; }
}
for V in ${VARIANTS:-l35_hr6 noL35_hr6}; do
  COMPOSE="docker compose -f sglang_compose.yml -f $M/v0519/compose_0519_$V.yml"
  OUT=$M/lc_${DS}_${V}_$(date +%m%d%H%M); echo "[$(date +%T)] === $DS / $V -> $OUT"
  guard
  $R testhost201 "docker rm -f config-sglang_service-1 >/dev/null 2>&1; echo our SGLang stopped"
  $R testhost304 'cd /root/git/cama && ./AIOps/deploy.sh stop --ai-memory-node >/tmp/mc_stop_hc.log 2>&1; for i in $(seq 1 60); do n=$(docker ps -q -f name=config-cognos-mc | wc -l); f=$(numactl -H | grep "node 0 free" | awk "{print \$4}"); [ $n -eq 0 ] && [ "$f" -gt 200000 ] && break; sleep 10; done; sync; echo 3 > /proc/sys/vm/drop_caches; ./AIOps/deploy.sh start --ai-memory-node >/tmp/mc_start_hc.log 2>&1; for i in $(seq 1 30); do c=$(curl -s localhost:9003/metrics | grep -E "^master_total_capacity_bytes " | awk "{print \$2}"); [ -n "$c" ] && [ "${c%.*}" != "0" ] && break; sleep 10; done; curl -s localhost:9003/metrics | grep -E "^(master_total_capacity_bytes|master_key_count) " | tr "\n" " "; echo'
  guard
  img=$($R testhost201 "docker image inspect cognos-sglang:0.5.19-mc0312 --format {{.Id}} 2>/dev/null")
  echo "$img" | grep -q 0fce0dd0c5d2 || { echo "[$(date +%T)] ABORT: image cognos-sglang:0.5.19-mc0312 missing or changed ($img)"; exit 2; }
  $R testhost201 "cd $CFG && setsid nohup $COMPOSE up -d --remove-orphans > /dev/null 2>&1 < /dev/null & sleep 5"
  ok=0; for i in $(seq 1 60); do s=$($R testhost201 'h=$(curl -s -m5 -o /dev/null -w "%{http_code}" localhost:30000/health); e=$(docker logs config-sglang_service-1 2>&1 | grep -cE "Traceback|Warmup put failed after"); echo "$h $e"'); echo "$s" | grep -qE '^200 0' && { ok=1; break; }; echo "$s" | grep -qE ' [1-9]' && break; sleep 30; done
  [ $ok = 1 ] || { echo "[$(date +%T)] SGLANG START FAILED ($V)"; exit 1; }
  $R testhost201 "docker logs config-sglang_service-1 2>&1 | grep -m1 Running: | grep -oE 'hicache-ratio [0-9.]+|hicache-storage-backend [a-z]+|hicache-write-policy [a-z_]+|prefetch-policy [a-z_]+|schedule-policy [a-z]+' | tr '\n' ' '; echo"
  $R testhost201 "$M/lc_phase.sh /root/git/mlperfep/gemma4/gemma4_31b_$DS.yaml $OUT"
  $R testhost201 "cd $OUT; S=\$(grep 'Start Time' run.out | awk '{print \$NF}'); E=\$(grep 'End Time' run.out | awk '{print \$NF}'); cat run.out | tr '\n' ' '; echo; grep -E 'Total samples (issued|failed)|QPS|TPS' report/report.txt | tr '\n' ' '; echo; sed -n '/Latency Breakdowns/,/TPOT:/p' report/report.txt | grep -E 'Median|Avg' | tr '\n' ' '; echo; python3 $M/hotcold_split.py report/events.jsonl; $M/l35_summary.sh mon \$S \$E | grep -E 'get_replica_list_items|exist_key_items|put_start_items|evicted_key|mem_cache_hit|allocated'; grep 'tp_rank=\"0\"' mon/sglang_metrics.txt | grep -E 'prefetched_tokens_total|realtime_tokens_total' | awk -v a=\$S -v b=\$E '\$1>=a && \$1<=b {k=\$3; sub(/\{.*mode=\"/,\"[\",k); sub(/\".*/,\"]\",k); sub(/\{.*/,\"\",k); if(!(k in f)) f[k]=\$4; l[k]=\$4} END{for(k in l) printf \"%-48s %14.0f\n\", k, l[k]-f[k]}'; python3 -c \"import json;d=json.load(open('/root/setup_details_gemma4_mooncake_L3.5.json'));d['Runtime']='SGLang 0.5.19';d['HiCache write policy']='write_through';d['Application / Benchmark']='MLPerf-EndPoint agentic, $DS hot/cold 60/40 ($V)';json.dump(d,open('setup_details.json','w'),indent=2)\"; /opt/amoprof_venv/bin/amoprof analyze --prometheus http://1.2.3.21:9090 --start \$S --end \$E --setup-details setup_details.json --prom-step 15 --prom-instance testhost201.domain.com:30000 --output-dir ./amoprof --sglang-page-size 1 --l35-instance testhost304.domain.com:9003 --l35-job mooncake --l35-storage-instance testhost304.domain.com:9101 --combined-report --model-path /root/.cache/huggingface/hub/models--google--gemma-4-31b-it/snapshots/3548789868c5356dbf307c98e6f609007b82b3eb/config.json --setup-details-override > amoprof.log 2>&1; echo amoprof rc=\$?; find amoprof -name '*combined*.html'"
done
$R testhost201 "docker rm -f config-sglang_service-1 >/dev/null 2>&1; echo our SGLang stopped"
echo "[$(date +%T)] HOTCOLD CHAIN DONE"

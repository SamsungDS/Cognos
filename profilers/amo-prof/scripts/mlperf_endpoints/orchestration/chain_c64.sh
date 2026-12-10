#!/bin/bash
# Run lpm then fcfs on SGLang 0.5.19 + write_through + 778 GB L3.5, each from a clean state.
R="$(cd "$(dirname "$0")" && pwd)/r.sh"
CFG=/root/git/cama/AIOps/config
ENVF=$CFG/sglang_compose/sglang_current_0519_l35.env
COMPOSE="docker compose -f sglang_compose.yml -f /root/mlperf_l35/v0519/compose_0519_override.yml"
for POL in lpm; do
  L=v0519_wt_${POL}778c64_$(date +%m%d%H%M)
  echo "[$(date +%T)] === $L: stopping SGLang"
  $R testhost201 "cd $CFG && $COMPOSE down 2>&1 | tail -1; cd /root/cama/AIOps/config && docker compose -p cognos-sglang -f sglang_compose.yml down 2>&1 | tail -1"
  echo "[$(date +%T)] restarting testhost304 store"
  $R testhost304 'cd /root/git/cama && ./AIOps/deploy.sh stop --ai-memory-node >/tmp/mc_stop_chain.log 2>&1; for i in $(seq 1 60); do n=$(docker ps -q -f name=config-cognos-mc | wc -l); f=$(numactl -H | grep "node 0 free" | awk "{print \$4}"); [ $n -eq 0 ] && [ "$f" -gt 240000 ] && break; sleep 10; done; sync; echo 3 > /proc/sys/vm/drop_caches; ./AIOps/deploy.sh start --ai-memory-node >/tmp/mc_start_chain.log 2>&1; for i in $(seq 1 30); do c=$(curl -s localhost:9003/metrics | grep -E "^master_total_capacity_bytes " | awk "{print \$2}"); [ -n "$c" ] && [ "${c%.*}" != "0" ] && break; sleep 10; done; curl -s localhost:9003/metrics | grep -E "^(master_total_capacity_bytes|master_key_count) " | tr "\n" " "; echo'
  echo "[$(date +%T)] starting SGLang 0.5.19 write_through $POL"
  $R testhost201 "sed -i 's/^CAMA_SGL_CONFIG_SCHEDULE_POLICY=.*/CAMA_SGL_CONFIG_SCHEDULE_POLICY=$POL/; s/^CAMA_SGL_CONFIG_HICACHE_WRITE_POLICY=.*/CAMA_SGL_CONFIG_HICACHE_WRITE_POLICY=write_through/' $ENVF && grep -E 'SCHEDULE_POLICY|WRITE_POLICY' $ENVF | tr '\n' ' '; cd $CFG && setsid nohup $COMPOSE up -d --remove-orphans > /root/mlperf_l35/deploy_$L.log 2>&1 < /dev/null & sleep 5"
  for i in $(seq 1 60); do
    s=$($R testhost201 'h=$(curl -s -m5 -o /dev/null -w "%{http_code}" localhost:30000/health); e=$(docker logs config-sglang_service-1 2>&1 | grep -c Traceback); echo "$h $e"')
    echo "$s" | grep -qE '^200 0' && break
    echo "$s" | grep -qE ' [1-9]' && { echo "[$(date +%T)] SGLANG START FAILED: $s"; exit 1; }
    sleep 30
  done
  $R testhost201 "docker logs config-sglang_service-1 2>&1 | grep -m1 Running: | grep -oE 'schedule-policy [a-z]+|hicache-write-policy [a-z_]+|retry-[a-z-]+ [0-9]+' | tr '\n' ' '; echo"
  echo "[$(date +%T)] benchmark $L"
  $R testhost201 "setsid env RUN_SCRIPT=run-mlperfep-nex-l35-c64.sh nohup /root/mlperf_l35/drive_run2.sh $L > /dev/null 2>&1 < /dev/null & sleep 2"
  until $R testhost201 "cat /root/mlperf_l35/run_$L/STATUS 2>/dev/null" | grep -q DONE; do sleep 120; done
  echo "[$(date +%T)] analysing $L"
  $R testhost201 "cd /root/mlperf_l35; D=run_$L; grep -E 'Status:' \$D/run.out; S=\$(grep -m1 'Measured Start Time' \$D/run.out | awk '{print \$4}'); E=\$(grep -m1 'Measured End Time' \$D/run.out | awk '{print \$4}'); RR=\$(ls -td /root/git/mlperfep/results/results_*_l35c64-warm-new | head -1)/report; echo \$RR > \$D/report_dir; grep -E 'Total samples (issued|failed)|QPS|TPS' \$RR/report.txt | tr '\n' ' '; echo; python3 -c \"import json;d=json.load(open('/root/setup_details_gemma4_mooncake_L3.5.json'));d['Schedule policy']='$POL';d['HiCache write policy']='write_through';d['Runtime']='SGLang 0.5.19';json.dump(d,open('setup_details_$L.json','w'),indent=2)\"; /opt/amoprof_venv/bin/amoprof analyze --prometheus http://1.2.3.21:9090 --start \$S --end \$E --setup-details setup_details_$L.json --prom-step 15 --prom-instance testhost201.domain.com:30000 --output-dir ./amoprof_results_$L --sglang-page-size 1 --l35-instance testhost304.domain.com:9003 --l35-job mooncake --l35-storage-instance testhost304.domain.com:9101 --combined-report --model-path /root/.cache/huggingface/hub/models--google--gemma-4-31b-it/snapshots/3548789868c5356dbf307c98e6f609007b82b3eb/config.json --setup-details-override > amoprof_$L.log 2>&1; echo amoprof rc=\$?; find amoprof_results_$L -name '*combined*.html'; ./l35_summary.sh \$D \$S \$E | grep -E 'exist_key_items|get_replica_list_items|put_start_items|evicted|mem_cache_hit|allocated'; echo errors=\$(grep -ciE 'Traceback|AssertionError|prefetch_io_aux_func|out of memory' \$D/sglang_container.log); nice python3 l35_evidence.py $L \$D \$RR/events.jsonl per_request_tokens_l35.json \$S \$E | grep -E 'hit_rate|ceiling|recomputed|p50|p90|max|pages'; nice python3 reuse_distance.py $L \$RR/events.jsonl per_request_tokens_l35.json 1358000 0 \$D/reuse_distance.json"
done
echo "[$(date +%T)] CHAIN DONE"

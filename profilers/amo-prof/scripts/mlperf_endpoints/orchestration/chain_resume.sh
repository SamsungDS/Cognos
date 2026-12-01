#!/bin/bash
# Resume test: phase A, restart SGLang (L1/L2 wiped), phase B — once with L3.5, once without.
R="$(cd "$(dirname "$0")" && pwd)/r.sh"
CFG=/root/git/cama/AIOps/config
for V in ${VARIANTS:-l35 noL35}; do
  OVR=/root/mlperf_l35/v0519/compose_0519_$([ $V = l35 ] && echo override || echo noL35).yml
  ENVF=$CFG/sglang_compose/sglang_current_0519_$([ $V = l35 ] && echo l35 || echo noL35).env
  COMPOSE="docker compose -f sglang_compose.yml -f $OVR"
  OUT=/root/mlperf_l35/resume_${V}_$(date +%m%d%H%M)
  start_sglang() {
    $R testhost201 "cd $CFG && $COMPOSE down 2>&1 | tail -1; cd /root/cama/AIOps/config && docker compose -p cognos-sglang -f sglang_compose.yml down 2>&1 | tail -1; cd $CFG && setsid nohup $COMPOSE up -d --remove-orphans > /dev/null 2>&1 < /dev/null & sleep 5"
    for i in $(seq 1 60); do
      s=$($R testhost201 'h=$(curl -s -m5 -o /dev/null -w "%{http_code}" localhost:30000/health); e=$(docker logs config-sglang_service-1 2>&1 | grep -c Traceback); echo "$h $e"')
      echo "$s" | grep -qE '^200 0' && return 0
      echo "$s" | grep -qE ' [1-9]' && { echo "[$(date +%T)] SGLANG START FAILED: $s"; return 1; }
      sleep 30
    done; echo "[$(date +%T)] SGLANG START FAILED: timeout"; return 1
  }
  echo "[$(date +%T)] === resume $V -> $OUT"
  $R testhost201 "sed -i 's/^CAMA_SGL_CONFIG_SCHEDULE_POLICY=.*/CAMA_SGL_CONFIG_SCHEDULE_POLICY=lpm/; s/^CAMA_SGL_CONFIG_HICACHE_WRITE_POLICY=.*/CAMA_SGL_CONFIG_HICACHE_WRITE_POLICY=write_through/' $ENVF; mkdir -p $OUT"
  $R testhost201 "cd $CFG && $COMPOSE down 2>&1 | tail -1"
  echo "[$(date +%T)] restarting testhost304 store (empty)"
  $R testhost304 'cd /root/git/cama && ./AIOps/deploy.sh stop --ai-memory-node >/tmp/mc_stop_r.log 2>&1; for i in $(seq 1 60); do n=$(docker ps -q -f name=config-cognos-mc | wc -l); f=$(numactl -H | grep "node 0 free" | awk "{print \$4}"); [ $n -eq 0 ] && [ "$f" -gt 240000 ] && break; sleep 10; done; sync; echo 3 > /proc/sys/vm/drop_caches; ./AIOps/deploy.sh start --ai-memory-node >/tmp/mc_start_r.log 2>&1; for i in $(seq 1 30); do c=$(curl -s localhost:9003/metrics | grep -E "^master_total_capacity_bytes " | awk "{print \$2}"); [ -n "$c" ] && [ "${c%.*}" != "0" ] && break; sleep 10; done; curl -s localhost:9003/metrics | grep -E "^(master_total_capacity_bytes|master_key_count) " | tr "\n" " "; echo'
  start_sglang || exit 1
  echo "[$(date +%T)] phase A"
  $R testhost201 "/root/mlperf_l35/resume_phase.sh A $OUT"
  $R testhost201 "cat $OUT/phase_A.out | tr '\n' ' '; curl -s http://1.2.3.54:9003/metrics | grep -E '^(master_allocated_bytes|master_key_count|master_evicted_key_count) ' | tr '\n' ' '"; echo
  echo "[$(date +%T)] restarting SGLang (L1/L2 wiped, L3.5 kept)"
  start_sglang || exit 1
  echo "[$(date +%T)] phase B"
  $R testhost201 "/root/mlperf_l35/resume_phase.sh B $OUT"
  echo "[$(date +%T)] analysing $V"
  $R testhost201 "cd $OUT; cat phase_B.out | tr '\n' ' '; echo; S=\$(grep 'Phase B Start' phase_B.out | awk '{print \$NF}'); E=\$(grep 'Phase B End' phase_B.out | awk '{print \$NF}'); grep -E 'Total samples (issued|failed)|QPS|TPS' report_A/report.txt | tr '\n' ' '; echo ' <- A'; grep -E 'Total samples (issued|failed)|QPS|TPS' report_B/report.txt | tr '\n' ' '; echo ' <- B'; python3 /root/mlperf_l35/resume_firstturn.py report_A/events.jsonl report_B/events.jsonl; /root/mlperf_l35/l35_summary.sh mon \$S \$E | grep -E 'get_replica_list_items|exist_key_items|put_start_items|evicted_key|mem_cache_hit|allocated'; grep 'tp_rank=\"0\"' mon/sglang_metrics.txt | grep -E 'prefetched_tokens_total|realtime_tokens_total' | awk -v a=\$S -v b=\$E '\$1>=a && \$1<=b {k=\$3; sub(/\{.*mode=\"/,\"[\",k); sub(/\".*/,\"]\",k); sub(/\{.*/,\"\",k); if(!(k in f)) f[k]=\$4; l[k]=\$4} END{for(k in l) printf \"%-48s %14.0f\n\", k, l[k]-f[k]}'; python3 -c \"import json;d=json.load(open('/root/setup_details_gemma4_mooncake_L3.5.json'));d['Runtime']='SGLang 0.5.19';d['HiCache write policy']='write_through';d['Application / Benchmark']='MLPerf-EndPoint resume test phase B ($V)';json.dump(d,open('setup_details.json','w'),indent=2)\"; /opt/amoprof_venv/bin/amoprof analyze --prometheus http://1.2.3.21:9090 --start \$S --end \$E --setup-details setup_details.json --prom-step 15 --prom-instance testhost201.domain.com:30000 --output-dir ./amoprof --sglang-page-size 1 --l35-instance testhost304.domain.com:9003 --l35-job mooncake --l35-storage-instance testhost304.domain.com:9101 --combined-report --model-path /root/.cache/huggingface/hub/models--google--gemma-4-31b-it/snapshots/3548789868c5356dbf307c98e6f609007b82b3eb/config.json --setup-details-override > amoprof.log 2>&1; echo amoprof rc=\$?; find amoprof -name '*combined*.html'"
done
echo "[$(date +%T)] RESUME CHAIN DONE"

#!/bin/bash
# L3.5 participation monitor for one benchmark run (runs on testhost201).
#   l35_monitor.sh <out_dir> [interval_s]
# Samples SGLang storage/HiCache counters and Mooncake master counters, and
# keeps the SGLang container log, until killed.
OUT=$1; IV=${2:-15}
mkdir -p "$OUT"
C=$(docker ps --format '{{.Names}}' | grep -m1 sglang)
docker logs -f --since 1s "$C" > "$OUT/sglang_container.log" 2>&1 &
LOGPID=$!
trap 'kill $LOGPID 2>/dev/null; exit 0' INT TERM
SG='^sglang:(hicache_[a-z_]+|num_running_reqs|num_queue_reqs|cache_hit_rate|realtime_tokens_total|prefetched_tokens_total|backuped_tokens_total|prefetch_pgs|backup_pgs|prefetch_bandwidth|backup_bandwidth|hicache_host_used_tokens|evicted_tokens_total|load_back_tokens_total|storage_|hicache_)'
MC='^(master_(allocated_bytes|total_capacity_bytes|key_count|evicted_key_count|evicted_size_bytes|attempted_evictions_total|batch_(exist_key|get_replica_list|put_start|put_end|put_revoke)_[a-z_]+|exist_key_[a-z_]+|get_replica_list_[a-z_]+|put_start_alloc_failures_total)|mem_cache_hit_[a-z_]+|file_cache_hit_[a-z_]+) '
while true; do
  ts=$(date +%s)
  curl -s -m 5 localhost:30000/metrics | grep -E "$SG" | sed "s/^/$ts sglang /" >> "$OUT/sglang_metrics.txt"
  curl -s -m 5 http://1.2.3.54:9003/metrics | grep -E "$MC" | sed "s/^/$ts mooncake /" >> "$OUT/mooncake_metrics.txt"
  sleep "$IV"
done

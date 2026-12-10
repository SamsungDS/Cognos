#!/bin/bash
# l35_summary.sh <run_dir> <t_start> <t_end>  — L3.5 funnel over the measured window
D=$1; A=$2; B=$3
delta(){ awk -v a=$A -v b=$B -v m="$1" '$2=="mooncake" && $3==m && $1>=a && $1<=b {if(!s){s=$4}; e=$4} END{printf "%.0f", e-s}' $D/mooncake_metrics.txt; }
last(){ awk -v b=$B -v m="$1" '$2=="mooncake" && $3==m && $1<=b {e=$4} END{printf "%.0f", e}' $D/mooncake_metrics.txt; }
for m in master_batch_exist_key_requests_total master_batch_exist_key_items_total master_batch_exist_key_failed_items_total master_batch_get_replica_list_requests_total master_batch_get_replica_list_items_total master_batch_get_replica_list_failed_items_total master_batch_put_start_items_total master_batch_put_revoke_items_total master_evicted_key_count master_evicted_size_bytes mem_cache_hit_bytes_total; do printf "%-52s %s\n" "$m" "$(delta $m)"; done
printf "%-52s %s\n" "master_allocated_bytes (end)" "$(last master_allocated_bytes)"
L=$D/sglang_container.log
s=$(TZ=UTC date -d @$A '+%Y-%m-%d %H:%M:%S'); e=$(TZ=UTC date -d @$B '+%Y-%m-%d %H:%M:%S')
awk -v s="$s" -v e="$e" '{ts=substr($0,2,19)} ts>=s && ts<=e' $L > /tmp/l35_win.log
echo "revoke (insufficient hits) by hit count, TP0..7 lines: $(grep -c 'insufficient hits' /tmp/l35_win.log)"; grep -oE 'insufficient hits \([0-9]+\)' /tmp/l35_win.log | sort | uniq -c | sort -rn | head -5
echo "revoke (host mem alloc): $(grep -c 'host memory allocation failure' /tmp/l35_win.log)   prefetch completed: $(grep -c 'completed with' /tmp/l35_win.log)"
grep -oE 'completed with [0-9]+ tokens' /tmp/l35_win.log | awk '{s+=$3;n++} END{if(n) printf "  prefetch completed tokens: n=%d sum=%d\n", n, s}'
echo "distinct revoked request ids: $(grep 'insufficient hits' /tmp/l35_win.log | grep -oE 'request [0-9a-f]+' | sort -u | wc -l)"

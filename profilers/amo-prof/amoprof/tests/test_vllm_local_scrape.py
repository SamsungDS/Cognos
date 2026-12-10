"""translate_vllm_scrape(): a local `amoprof collect` scrape of vLLM /metrics
must land in the canonical sglang: keys the writer and report read.

The exposition text is trimmed from a real vLLM 0.29 server (Qwen2.5-7B,
native CPU KV offload, 200 GiB) after a prefix-reuse benchmark.
"""
from __future__ import annotations

from amoprof.server_metrics import (
    VLLM_PREFERRED_NAMES,
    VLLM_TO_CANONICAL,
    translate_vllm_scrape,
    vllm_kv_elems_per_token,
)

_M = 'engine="0",model_name="Qwen/Qwen2.5-7B-Instruct"'
_SCRAPE = f"""
# TYPE vllm:num_requests_running gauge
vllm:num_requests_running{{{_M}}} 3.0
vllm:num_requests_waiting{{{_M}}} 1.0
vllm:kv_cache_usage_perc{{{_M}}} 0.25
vllm:prompt_tokens_total{{{_M}}} 6758429.0
vllm:generation_tokens_total{{{_M}}} 51200.0
vllm:prompt_tokens_by_source_total{{{_M},source="local_compute"}} 1843581.0
vllm:prompt_tokens_by_source_total{{{_M},source="local_cache_hit"}} 2034048.0
vllm:prompt_tokens_by_source_total{{{_M},source="external_kv_transfer"}} 2880800.0
vllm:prompt_tokens_cached_total{{{_M}}} 4914848.0
vllm:prefix_cache_hits_total{{{_M}}} 2034048.0
vllm:time_to_first_token_seconds_sum{{{_M}}} 4185.68
vllm:time_to_first_token_seconds_count{{{_M}}} 1600.0
vllm:time_to_first_token_seconds_bucket{{{_M},le="0.5"}} 10.0
vllm:time_to_first_token_seconds_created{{{_M}}} 1.79e9
vllm:inter_token_latency_seconds_sum{{{_M}}} 10254.9
vllm:inter_token_latency_seconds_count{{{_M}}} 49600.0
vllm:kv_offload_total_bytes_total{{{_M},transfer_type="CPU_to_GPU"}} 1.651965952e+11
vllm:kv_offload_total_bytes_total{{{_M},transfer_type="GPU_to_CPU"}} 1.05716645888e+11
vllm:kv_offload_total_time_total{{{_M},transfer_type="CPU_to_GPU"}} 6.02
vllm:kv_offload_total_time_total{{{_M},transfer_type="GPU_to_CPU"}} 5.05
vllm:kv_offload_size_count{{{_M},transfer_type="CPU_to_GPU"}} 709.0
vllm:kv_offload_size_count{{{_M},transfer_type="GPU_to_CPU"}} 2428.0
vllm:kv_offload_cpu_cache_usage_perc{{{_M}}} 0.0
vllm:cache_config_info{{block_size="16",cache_dtype="auto",engine="0",kv_cache_size_tokens="704448",kv_offloading_backend="native",kv_offloading_size="200.0",num_gpu_blocks="44028"}} 1.0
sglang:unrelated_metric 5.0
""".strip().splitlines()

# Qwen2.5-7B: 28 layers x 4 KV heads x 128 head_dim x 2 (K+V); bf16.
_ELEMS = vllm_kv_elems_per_token(
    {"num_hidden_layers": 28, "num_key_value_heads": 4, "head_dim": 128})


def test_kv_elems_per_token():
    assert _ELEMS == 28672
    assert vllm_kv_elems_per_token({"num_hidden_layers": 28}) == 0


def test_prompt_tokens_split_by_tier_without_unlabelled_copy():
    out = translate_vllm_scrape(_SCRAPE, _ELEMS, "bfloat16")
    assert out["sglang:cached_tokens_total[source=device]"] == 2034048.0
    assert out["sglang:cached_tokens_total[source=host]"] == 2880800.0
    assert out["sglang:realtime_tokens_total[mode=prefill_compute]"] == 1843581.0
    # The report sums every column containing the base name, so an unlabelled
    # total beside the tiers would double count.
    assert "sglang:cached_tokens_total" not in out
    # Common-KPI cache hit = prefill_cache / (prefill_cache + prefill_compute).
    assert out["sglang:realtime_tokens_total[mode=prefill_cache]"] == 2034048.0 + 2880800.0


def test_offload_bytes_become_l1_l2_tokens():
    out = translate_vllm_scrape(_SCRAPE, _ELEMS, "bfloat16")
    assert out["sglang:kv_bytes_per_token"] == 57344.0
    # Every CPU->GPU byte is a DRAM-tier hit: load-back tokens equal the hits.
    assert round(out["sglang:load_back_tokens_total"]) == 2880800
    assert out["sglang:evicted_tokens_total"] == 1.05716645888e+11 / 57344
    assert out["sglang:load_back_duration_seconds_count"] == 709.0
    assert out["sglang:eviction_duration_seconds_sum"] == 5.05
    # GPU->CPU offload is L1->L2, never an L3 storage write.
    assert "sglang:backuped_tokens_total" not in out


def test_capacities_and_usage():
    out = translate_vllm_scrape(_SCRAPE, _ELEMS, "bfloat16")
    assert out["sglang:max_total_num_tokens"] == 704448.0
    assert out["sglang:num_used_tokens"] == 0.25 * 704448.0
    assert out["sglang:hicache_host_total_tokens"] == 200 * (1 << 30) / 57344
    # cpu_cache_usage_perc is in-flight pinning, not occupancy; residency is
    # estimated as min(bytes stored, capacity) for the native backend.
    assert out["sglang:hicache_host_used_tokens"] == 1.05716645888e+11 / 57344
    full = [ln.replace("1.05716645888e+11", "9.9e+12") for ln in _SCRAPE]
    assert translate_vllm_scrape(full, _ELEMS)["sglang:hicache_host_used_tokens"] == \
        200 * (1 << 30) / 57344
    lmcache = [ln.replace('kv_offloading_backend="native"', 'kv_offloading_backend="lmcache"')
               for ln in _SCRAPE]
    assert "sglang:hicache_host_used_tokens" not in translate_vllm_scrape(lmcache, _ELEMS)


def test_histograms_sum_count_and_buckets():
    out = translate_vllm_scrape(_SCRAPE, _ELEMS, "bfloat16")
    assert out["sglang:time_to_first_token_seconds_count"] == 1600.0
    assert out["sglang:inter_token_latency_seconds_sum"] == 10254.9
    # Bucket key form read by common_kpis._window_quantile_ms.
    assert out["sglang:time_to_first_token_seconds_bucket[le=0.5]"] == 10.0
    assert [k for k in out if "_bucket" in k] == ["sglang:time_to_first_token_seconds_bucket[le=0.5]"]
    assert not any("_created" in k for k in out)


def test_legacy_names_and_no_model_config():
    legacy = [
        f'vllm:time_per_output_token_seconds_sum{{{_M}}} 2.0',
        f'vllm:time_per_output_token_seconds_count{{{_M}}} 4.0',
        f'vllm:time_per_output_token_seconds_bucket{{{_M},le="+Inf"}} 4.0',
        f'vllm:gpu_cache_usage_perc{{{_M}}} 0.5',
        f'vllm:prefix_cache_hits_total{{{_M}}} 7.0',
        f'vllm:kv_offload_store_bytes_total{{{_M}}} 1000.0',
    ]
    out = translate_vllm_scrape(legacy)
    assert out["sglang:inter_token_latency_seconds_count"] == 4.0
    assert out["sglang:inter_token_latency_seconds_bucket[le=+Inf]"] == 4.0
    assert out["sglang:token_usage"] == 0.5
    assert out["sglang:cached_tokens_total[source=device]"] == 7.0
    # Without the model's KV size, bytes are kept but not converted.
    assert out["sglang:kv_offload_store_bytes_total"] == 1000.0
    assert "sglang:evicted_tokens_total" not in out


def test_fp8_kv_cache_halves_bytes_per_token():
    lines = [ln.replace('cache_dtype="auto"', 'cache_dtype="fp8"') for ln in _SCRAPE]
    out = translate_vllm_scrape(lines, _ELEMS, "bfloat16")
    assert out["sglang:kv_bytes_per_token"] == 28672.0


def test_vllm_bench_json_latencies_are_seconds():
    import json
    from amoprof.bench_summary import parse_bench_summary
    bench = {"completed": 1600, "duration": 452.68, "max_concurrency": 32,
             "total_input_tokens": 6758429, "total_output_tokens": 51200,
             "request_throughput": 3.53, "output_throughput": 113.1,
             "mean_ttft_ms": 2614.16, "median_ttft_ms": 1165.02, "p99_ttft_ms": 13599.64,
             "mean_itl_ms": 207.25, "median_itl_ms": 101.73, "p99_itl_ms": 511.77,
             "mean_tpot_ms": 206.0, "mean_e2el_ms": 9000.0}
    out = parse_bench_summary(json.dumps(bench))
    assert out["avg_ttft_s"] == 2.61416
    assert out["median_ttft_s"] == 1.16502
    assert out["p99_itl_s"] == 0.51177
    assert out["avg_latency_s"] == 9.0
    assert out["total_requests"] == 1600
    assert out["concurrency"] == 32
    assert out["output_tok_per_s"] == 113.1
    assert out["avg_prompt_tokens"] == 6758429 / 1600


def test_preferred_names_point_at_mapped_keys():
    for legacy in VLLM_PREFERRED_NAMES:
        assert legacy in VLLM_TO_CANONICAL

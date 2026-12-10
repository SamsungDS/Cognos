"""
amoprof/server_metrics.py — single source of truth for inference-server
backend metric maps and server-type detection.

AMOProf's report layer reads canonical files named `sglang_*` (sglang_timeseries.csv,
sglang_summary.json, sglang_percentiles_timeseries.json) and matches metrics by
normalized substring on the canonical `sglang_*` names. To support additional
backends (currently vLLM) without touching the large report layer, the
Prometheus collection boundary *translates* each backend's native metric names
into these canonical names before writing the canonical files.

This module owns:
  - SERVER_TYPES         : supported backend identifiers
  - detect_server_type() : pick a backend from the set of available metric names
  - VLLM_TO_CANONICAL    : vLLM metric base name -> canonical (sglang_) base name
  - canonical_for()      : translate a single metric name for a given backend
  - vllm_job_candidates(): Prometheus job names to prefer for vLLM target discovery

Keeping vLLM specifics here means the default (SGLang) path stays unchanged.
"""
from __future__ import annotations

import re

SERVER_TYPES = ("sglang", "vllm")


def detect_server_type(available) -> str:
    """Infer the inference-server backend from available Prometheus metric names.

    `available` is any iterable of metric-name strings (e.g. from
    /api/v1/label/__name__/values). Returns one of SERVER_TYPES, defaulting to
    "sglang" when nothing matches so existing behaviour is preserved.
    """
    names = list(available or [])
    if any(str(m).startswith("sglang") for m in names):
        return "sglang"
    if any(str(m).startswith("vllm") for m in names):
        return "vllm"
    return "sglang"


# vLLM -> canonical (sglang_) base-name translation.
# Maps a vLLM metric *base* name to the canonical base name the report layer
# expects. Histogram bases are listed without the _sum/_count/_bucket suffix;
# the caller appends suffixes. Gauges/counters map 1:1 to a canonical column.
# vLLM emits metrics with a `vllm:` prefix; downstream name-resolution accepts
# both colon and underscore spellings, so we key on the colon form vLLM emits.
VLLM_TO_CANONICAL = {
    # Latency / token histograms (base names; suffixes appended by caller)
    "vllm:time_to_first_token_seconds":   "sglang_time_to_first_token_seconds",
    "vllm:time_per_output_token_seconds": "sglang_inter_token_latency_seconds",
    "vllm:e2e_request_latency_seconds":   "sglang_e2e_request_latency_seconds",
    "vllm:request_queue_time_seconds":    "sglang_queue_time_seconds",
    "vllm:request_prompt_tokens":         "sglang_prompt_tokens_histogram",
    "vllm:request_generation_tokens":     "sglang_generation_tokens_histogram",
    # Gauges
    "vllm:num_requests_running": "sglang_num_running_reqs",
    "vllm:num_requests_waiting": "sglang_num_queue_reqs",
    "vllm:gpu_cache_usage_perc": "sglang_token_usage",
    # Counters
    "vllm:prompt_tokens_total":     "sglang_prompt_tokens_total",
    "vllm:generation_tokens_total": "sglang_generation_tokens_total",
    # Prefix-cache hits drive the token-weighted cache-hit numerator. The
    # denominator is sglang_prompt_tokens_total (from prompt_tokens_total), so
    # the existing delta(cached)/delta(prompt) cache-hit math computes
    # prefix_hits / prompt_tokens. vllm:prefix_cache_queries_total is
    # intentionally NOT mapped: it would collide with prompt_tokens_total on the
    # same canonical column and corrupt the master timeseries merge.
    "vllm:prefix_cache_hits_total":    "sglang_cached_tokens_total",
    # KV preemptions are the closest proxy to SGLang's eviction pressure.
    "vllm:num_preemptions_total": "sglang_evicted_tokens_total",
}

# Newer vLLM names for VLLM_TO_CANONICAL keys.  VLLM_TO_CANONICAL stays keyed on
# one name per canonical column (a second key would collide in the master
# merge); the Prometheus fetch tries the preferred name first and falls back to
# the key when the server does not export it.
VLLM_PREFERRED_NAMES = {
    # Renamed in vLLM >= 0.11.
    "vllm:time_per_output_token_seconds": "vllm:inter_token_latency_seconds",
    # Renamed in vLLM >= 0.10.
    "vllm:gpu_cache_usage_perc": "vllm:kv_cache_usage_perc",
    # prefix_cache_hits_total counts GPU (HBM) prefix hits only;
    # prompt_tokens_cached_total adds hits served by a KV connector
    # (CPU offload / LMCache), which is the cache-hit numerator wanted.
    "vllm:prefix_cache_hits_total": "vllm:prompt_tokens_cached_total",
}

# Histogram base names for percentile fetch (P50/P90/P99) for vLLM. Each entry
# mirrors the tuple shape in amoprof/percentiles.py HISTOGRAM_METRICS:
# (canonical_key, vllm_base, scale, unit, label).
VLLM_HISTOGRAM_METRICS = [
    ("ttft", "vllm:time_to_first_token_seconds",   1000.0, "ms",  "TTFT"),
    ("itl",  "vllm:time_per_output_token_seconds", 1000.0, "ms",  "ITL"),
    ("e2e",  "vllm:e2e_request_latency_seconds",   1000.0, "ms",  "E2E"),
    ("prompt_tokens", "vllm:request_prompt_tokens",     1.0, "tok", "Prompt tokens"),
    ("output_tokens", "vllm:request_generation_tokens", 1.0, "tok", "Output tokens"),
]


# vLLM histogram base names — fetched as _sum/_count counter pairs at
# collection time (and as _bucket for percentiles). Everything else in
# VLLM_TO_CANONICAL is a gauge or counter fetched directly.
VLLM_HISTOGRAM_BASES = (
    "vllm:time_to_first_token_seconds",
    "vllm:time_per_output_token_seconds",
    "vllm:e2e_request_latency_seconds",
    "vllm:request_queue_time_seconds",
    "vllm:request_prompt_tokens",
    "vllm:request_generation_tokens",
)


def canonical_for(server_type: str, metric: str) -> str:
    """Return the canonical (sglang_) name for a backend metric.

    For sglang (or anything not explicitly mapped) the name is returned
    unchanged. For vLLM histogram bases passed with a known suffix
    (_sum/_count/_bucket), the suffix is preserved on the canonical base.
    """
    if server_type != "vllm":
        return metric
    for suffix in ("_sum", "_count", "_bucket"):
        if metric.endswith(suffix):
            base = metric[: -len(suffix)]
            canon = VLLM_TO_CANONICAL.get(base)
            if canon:
                return canon + suffix
    return VLLM_TO_CANONICAL.get(metric, metric)


def vllm_job_candidates() -> list[str]:
    """Prometheus job names to prefer when discovering a vLLM target."""
    return ["vllm"]


# ─── vLLM local /metrics scrape → canonical sample keys ──────────────────────
#
# `amoprof collect` scrapes the server's /metrics directly (collectors/sglang.py)
# and writes one column per key into raw/sglang_timeseries.csv, keyed in the
# colon style `sglang:<name>[label=value]`.  translate_vllm_scrape() turns one
# vLLM scrape into those keys.
#
# Two rules the report layer imposes on the output:
#   * _delta_sum_metric() sums EVERY column whose name contains the base name,
#     so a metric is emitted either as labelled series or as one unlabelled
#     total — never both — or it is double counted.
#   * L1↔L2 KV movement uses SGLang HiCache semantics: evicted_tokens_total is
#     device→host, load_back_tokens_total is host→device.  backuped_tokens_total
#     means a write to L3 storage and is NOT used for vLLM CPU offload.
#
# vLLM metric            → canonical key
#   prompt_tokens_by_source_total{source=local_compute}
#                        → realtime_tokens_total[mode=prefill_compute]
#   ...{source=local_cache_hit}       → cached_tokens_total[source=device]  (L1 hit)
#   ...{source=external_kv_transfer}  → cached_tokens_total[source=host]    (L2 hit)
#   sum of the hit tiers              → realtime_tokens_total[mode=prefill_cache]
#   <latency histogram>_bucket{le=X}  → <canonical>_bucket[le=X]
#   generation_tokens_total → generation_tokens_total, realtime_tokens_total[mode=decode]
#   kv_offload_{store,load}_bytes_total / bytes_per_token
#                        → evicted_tokens_total / load_back_tokens_total
#   kv_offload_{store,load}_time_total + kv_offload_{store,load}_size_count
#                        → eviction_duration_seconds / load_back_duration_seconds
#   cache_config_info{kv_cache_size_tokens} → max_total_num_tokens       (L1 capacity)
#   cache_config_info{kv_offloading_size}   → hicache_host_total_tokens  (L2 capacity)
#
# vLLM does not export L2 occupancy: kv_offload_cpu_cache_usage_perc is the
# fraction pinned by in-flight transfers, not resident data.  For the native
# backend hicache_host_used_tokens is estimated as min(bytes stored, capacity)
# ÷ bytes/token (see below); for other connectors it is left absent.

_VLLM_LOCAL_HISTOGRAMS = {
    "vllm:time_to_first_token_seconds":   "sglang:time_to_first_token_seconds",
    "vllm:inter_token_latency_seconds":   "sglang:inter_token_latency_seconds",
    "vllm:e2e_request_latency_seconds":   "sglang:e2e_request_latency_seconds",
    "vllm:request_queue_time_seconds":    "sglang:queue_time_seconds",
    "vllm:request_prompt_tokens":         "sglang:prompt_tokens_histogram",
    "vllm:request_generation_tokens":     "sglang:generation_tokens_histogram",
}
# Pre-0.11 name, used only when inter_token_latency_seconds is absent.
_VLLM_LEGACY_ITL = "vllm:time_per_output_token_seconds"

_VLLM_LOCAL_SCALARS = {
    "vllm:num_requests_running":  "sglang:num_running_reqs",
    "vllm:num_requests_waiting":  "sglang:num_queue_reqs",
    "vllm:prompt_tokens_total":   "sglang:prompt_tokens_total",
    "vllm:generation_tokens_total": "sglang:generation_tokens_total",
    "vllm:num_preemptions_total": "sglang:num_preemptions_total",
}

_VLLM_SOURCE_TO_CANONICAL = {
    "local_compute":        "sglang:realtime_tokens_total[mode=prefill_compute]",
    "local_cache_hit":      "sglang:cached_tokens_total[source=device]",
    "external_kv_transfer": "sglang:cached_tokens_total[source=host]",
}

_VLLM_LINE_RE = re.compile(r'^\s*(vllm:\w+)(?:\{([^}]*)\})?\s+(\S+)')
_LABEL_RE = re.compile(r'(\w+)="([^"]*)"')


def is_vllm_metric_line(line: str) -> bool:
    return line.lstrip().startswith("vllm:")


_DTYPE_BYTES = {"float32": 4, "fp32": 4, "float16": 2, "fp16": 2, "half": 2,
                "bfloat16": 2, "bf16": 2, "fp8": 1, "fp8_e4m3": 1, "fp8_e5m2": 1,
                "int8": 1}


def _offload_native(info: dict) -> bool:
    """True for vLLM's built-in CPU offload, whose eviction is plain LRU."""
    return str(info.get("kv_offloading_backend", "")).lower() == "native"


def vllm_kv_elems_per_token(model_config: dict) -> int:
    """K+V elements stored per token across all layers, from a model config.json
    as returned by cli._read_model_config().  0 when the config is incomplete."""
    try:
        return int(model_config["num_hidden_layers"]) * int(model_config["num_key_value_heads"]) \
            * int(model_config["head_dim"]) * 2
    except (KeyError, TypeError, ValueError):
        return 0


def translate_vllm_scrape(lines, kv_elems_per_token: int = 0,
                          model_dtype: str = "bfloat16") -> dict:
    """Translate the `vllm:` lines of one /metrics scrape into canonical keys.

    `lines` is any iterable of exposition-format lines (non-vLLM lines are
    ignored).  `kv_elems_per_token` (see vllm_kv_elems_per_token) and the
    element size give KV bytes per token; the element size is vLLM's own
    cache_dtype when it is explicit (e.g. fp8), otherwise `model_dtype`.  When
    kv_elems_per_token is 0, byte-based KV movement and the L2 capacity are
    reported in bytes only, without token conversions.

    Series that differ only in labels with no canonical meaning (engine,
    model_name) are summed, so data-parallel engines add up.
    """
    raw: dict[str, float] = {}
    by_label: dict[tuple[str, str, str], float] = {}
    buckets: dict[tuple[str, str, str], float] = {}
    info: dict[str, str] = {}

    for line in lines:
        if not is_vllm_metric_line(line):
            continue
        m = _VLLM_LINE_RE.match(line)
        if not m:
            continue
        name, labels_s, value_s = m.group(1), m.group(2) or "", m.group(3)
        if name.endswith("_created"):
            continue
        try:
            value = float(value_s)
        except ValueError:
            continue
        if value != value:  # NaN
            continue
        labels = dict(_LABEL_RE.findall(labels_s)) if labels_s else {}
        if name == "vllm:cache_config_info":
            info = labels
            continue
        if name.endswith("_bucket"):
            base = name[: -len("_bucket")]
            if (base in _VLLM_LOCAL_HISTOGRAMS or base == _VLLM_LEGACY_ITL) and "le" in labels:
                key = (base, "le", labels["le"])
                buckets[key] = buckets.get(key, 0.0) + value
            continue
        raw[name] = raw.get(name, 0.0) + value
        for lk in ("source", "transfer_type"):
            if lk in labels:
                key = (name, lk, labels[lk])
                by_label[key] = by_label.get(key, 0.0) + value

    out: dict[str, float] = {}

    cache_dtype = str(info.get("cache_dtype", "auto")).lower()
    elem_bytes = _DTYPE_BYTES.get(cache_dtype) or _DTYPE_BYTES.get(str(model_dtype).lower(), 2)
    bytes_per_token = float(kv_elems_per_token * elem_bytes)

    for vname, canon in _VLLM_LOCAL_HISTOGRAMS.items():
        for sfx in ("_sum", "_count"):
            if vname + sfx in raw:
                out[canon + sfx] = raw[vname + sfx]
    legacy_itl = "sglang:inter_token_latency_seconds_count" not in out
    if legacy_itl:
        for sfx in ("_sum", "_count"):
            if _VLLM_LEGACY_ITL + sfx in raw:
                out["sglang:inter_token_latency_seconds" + sfx] = raw[_VLLM_LEGACY_ITL + sfx]
    # Buckets as `<canon>_bucket[le=X]` — the form common_kpis'
    # _window_quantile_ms reads for whole-window p50s; every other report path
    # excludes bucket columns.
    for (base, _lk, le), v in buckets.items():
        if base == _VLLM_LEGACY_ITL:
            if not legacy_itl:
                continue
            canon = "sglang:inter_token_latency_seconds"
        else:
            canon = _VLLM_LOCAL_HISTOGRAMS[base]
        out[f"{canon}_bucket[le={le}]"] = v

    for vname, canon in _VLLM_LOCAL_SCALARS.items():
        if vname in raw:
            out[canon] = raw[vname]
    if "vllm:generation_tokens_total" in raw:
        out["sglang:realtime_tokens_total[mode=decode]"] = raw["vllm:generation_tokens_total"]

    usage = raw.get("vllm:kv_cache_usage_perc", raw.get("vllm:gpu_cache_usage_perc"))
    if usage is not None:
        out["sglang:token_usage"] = usage

    # Prompt tokens by where their KV came from.  Older builds without
    # prompt_tokens_by_source fall back to the prefix-cache hit counters.
    src_found = False
    for (name, lk, lv), v in by_label.items():
        if name == "vllm:prompt_tokens_by_source_total" and lv in _VLLM_SOURCE_TO_CANONICAL:
            out[_VLLM_SOURCE_TO_CANONICAL[lv]] = v
            src_found = True
    if not src_found:
        if "vllm:prefix_cache_hits_total" in raw:
            out["sglang:cached_tokens_total[source=device]"] = raw["vllm:prefix_cache_hits_total"]
        if "vllm:external_prefix_cache_hits_total" in raw:
            out["sglang:cached_tokens_total[source=host]"] = raw["vllm:external_prefix_cache_hits_total"]
    # SGLang exports prefill tokens served from cache a second time, as
    # realtime_tokens_total{mode=prefill_cache}; the common-KPI cache-hit rate
    # is prefill_cache / (prefill_cache + prefill_compute).  For vLLM that is
    # every tier's hits.
    hits = [v for k, v in out.items() if k.startswith("sglang:cached_tokens_total[")]
    if hits:
        out["sglang:realtime_tokens_total[mode=prefill_cache]"] = sum(hits)

    # L1 capacity from cache_config_info.
    def _info_float(k: str) -> float:
        try:
            return float(info.get(k, ""))
        except ValueError:
            return 0.0
    l1_cap = _info_float("kv_cache_size_tokens") or (
        _info_float("num_gpu_blocks") * _info_float("block_size"))
    if l1_cap > 0:
        out["sglang:max_total_num_tokens"] = l1_cap
        if usage is not None:
            out["sglang:num_used_tokens"] = usage * l1_cap
    if _info_float("block_size") > 0:
        out["sglang:page_size"] = _info_float("block_size")

    # L1↔L2 KV movement (vLLM native CPU offload).  Builds differ: some export
    # kv_offload_{store,load}_* counters, others only kv_offload_total_* split
    # by transfer_type.
    def _directional(store_name: str, load_name: str, total_name: str):
        store = raw.get(store_name)
        load = raw.get(load_name)
        if store is None:
            store = by_label.get((total_name, "transfer_type", "GPU_to_CPU"))
        if load is None:
            load = by_label.get((total_name, "transfer_type", "CPU_to_GPU"))
        return store, load

    st_b, ld_b = _directional("vllm:kv_offload_store_bytes_total",
                              "vllm:kv_offload_load_bytes_total",
                              "vllm:kv_offload_total_bytes_total")
    st_t, ld_t = _directional("vllm:kv_offload_store_time_total",
                              "vllm:kv_offload_load_time_total",
                              "vllm:kv_offload_total_time_total")
    st_n, ld_n = _directional("vllm:kv_offload_store_size_count",
                              "vllm:kv_offload_load_size_count",
                              "vllm:kv_offload_size_count")
    if st_b is not None:
        out["sglang:kv_offload_store_bytes_total"] = st_b
        if bytes_per_token > 0:
            out["sglang:evicted_tokens_total"] = st_b / bytes_per_token
    if ld_b is not None:
        out["sglang:kv_offload_load_bytes_total"] = ld_b
        if bytes_per_token > 0:
            out["sglang:load_back_tokens_total"] = ld_b / bytes_per_token
    if st_t is not None and st_n is not None:
        out["sglang:eviction_duration_seconds_sum"] = st_t
        out["sglang:eviction_duration_seconds_count"] = st_n
    if ld_t is not None and ld_n is not None:
        out["sglang:load_back_duration_seconds_sum"] = ld_t
        out["sglang:load_back_duration_seconds_count"] = ld_n

    l2_gib = _info_float("kv_offloading_size")
    if l2_gib > 0:
        l2_bytes = l2_gib * (1 << 30)
        out["sglang:kv_offload_capacity_bytes"] = l2_bytes
        if bytes_per_token > 0:
            out["sglang:hicache_host_total_tokens"] = l2_bytes / bytes_per_token
            # vLLM exports no L2 occupancy, but its native CPU offload keeps
            # every stored block until LRU eviction once the tier is full, so
            # residency = min(bytes stored since server start, capacity).  The
            # counter is absolute, not windowed: residency is server state.
            if st_b is not None and _offload_native(info):
                out["sglang:hicache_host_used_tokens"] = min(st_b, l2_bytes) / bytes_per_token
    if bytes_per_token > 0:
        out["sglang:kv_bytes_per_token"] = bytes_per_token

    return out


# ─── Mooncake (L3.5 disaggregated KV store) ──────────────────────────────────
#
# Mooncake is a disaggregated KV cache backend (Moonshot's mooncake-store /
# mooncake-transfer-engine).  When present, its Prometheus exporter fills the
# L3.5 role in AMOprof's memory hierarchy: read/write traffic tracked here is
# real backing-tier byte movement between the inference runtime and the
# disaggregated store.
#
# The report layer already reads canonical logical-L3.5 signals off
# sglang_prefetched_tokens_total (read/onboard) and sglang_backuped_tokens_total
# (write/offload).  We reuse those canonical columns rather than introducing
# a parallel schema, so all existing L3.5 charts / reconciliation code lights
# up without new chart functions.  Mooncake exposes bytes rather than tokens,
# so the translation is "prefer mooncake bytes when present; only use SGLang
# token counters when mooncake is absent".
#
# Mooncake-native mooncake_store_capacity_bytes / mooncake_store_used_bytes are
# stored under new canonical fields so the L3.5 capacity KPI tile can prefer
# the mooncake-reported value over configured/inferred defaults.
MOONCAKE_TO_CANONICAL = {
    # Transfer engine — byte counters.  Mooncake tracks read/write direction
    # separately; write = KV block offloaded from runtime to store, read =
    # loaded back from store to runtime.
    # The master exporter has no transfer-engine byte counters, but it does
    # publish cumulative byte totals that yield the same quantities:
    #
    #   READ  — bytes SERVED to clients on a cache hit, split by where the hit
    #           landed.  Summing the two gives total read bytes out of the
    #           store, and its delta over an interval is read bandwidth.
    #   WRITE — master_value_size_bytes_sum is the cumulative size of values
    #           PUT into the store (a histogram _sum), so its delta over an
    #           interval is write bandwidth.  _count is the number of puts.
    #
    # These are not the transfer engine's own counters, so they measure
    # logical bytes in/out of the store rather than wire bytes; RDMA framing
    # and any replication overhead are not included.
    "file_cache_hit_bytes_total":             "mooncake_read_bytes_file_total",
    "mem_cache_hit_bytes_total":              "mooncake_read_bytes_mem_total",
    "master_value_size_bytes_sum":            "mooncake_write_bytes_total",
    "master_promotion_completed_bytes_total": "mooncake_promoted_bytes_total",
    "master_evicted_size_bytes":              "mooncake_evicted_bytes",
    "segment_allocated_bytes":                "mooncake_segment_used_bytes",
    "segment_total_capacity_bytes":           "mooncake_segment_capacity_bytes",
    "mooncake_transfer_read_bytes_total":     "mooncake_read_bytes_total",
    "mooncake_transfer_written_bytes_total":  "mooncake_write_bytes_total",
    # Some exporter versions collapse read+write into a single counter with a
    # `direction` label.  We fetch both aliases; whichever exists wins.
    "mooncake_bytes_read_total":              "mooncake_read_bytes_total",
    "mooncake_bytes_written_total":           "mooncake_write_bytes_total",
    "mooncake_read_bytes_total":              "mooncake_read_bytes_total",
    "mooncake_written_bytes_total":           "mooncake_write_bytes_total",
    # Store capacity — fill L3.5 tier size KPI.
    "mooncake_store_capacity_bytes":          "mooncake_capacity_bytes",
    "mooncake_store_used_bytes":              "mooncake_used_bytes",
    "mooncake_store_fill_ratio":              "mooncake_fill_ratio",
    "mooncake_capacity_bytes":                "mooncake_capacity_bytes",
    "mooncake_used_bytes":                    "mooncake_used_bytes",
    # Topology / replica count.  Not charted; surfaced in setup panel + as a
    # gauge Prometheus can graph independently.
    "mooncake_replica_count":                 "mooncake_replica_count",
    "mooncake_node_count":                    "mooncake_node_count",
    "mooncake_store_nodes":                   "mooncake_node_count",
    # Request-level counters (optional; some exporters emit these).
    "mooncake_get_requests_total":            "mooncake_get_requests_total",
    "mooncake_put_requests_total":            "mooncake_put_requests_total",
    "mooncake_get_errors_total":              "mooncake_get_errors_total",
    "mooncake_put_errors_total":              "mooncake_put_errors_total",
}


# Mooncake histogram bases — Q→C style latency of the transfer engine.
# Feed L3.5 latency percentiles (P50/P90/P99) via the same histogram_quantile
# machinery percentiles.py already runs against SGLang / vLLM.
# The Mooncake *master* exporter publishes unprefixed names (no `mooncake_`
# namespace).  These are metadata-service metrics: capacity, occupancy, key
# counts and request rates.  Note there are no byte-throughput counters here —
# data movement happens client<->store over RDMA and is not visible to the
# master — so L3.5 bandwidth cannot be measured from this exporter and is not
# fabricated from it.
MOONCAKE_MASTER_TO_CANONICAL: dict[str, str] = {
    "master_allocated_bytes":            "mooncake_used_bytes",
    "master_total_capacity_bytes":       "mooncake_capacity_bytes",
    "segment_allocated_bytes":           "mooncake_segment_used_bytes",
    "segment_total_capacity_bytes":      "mooncake_segment_capacity_bytes",
    "master_allocated_file_size_bytes":  "mooncake_file_used_bytes",
    "master_total_file_capacity_bytes":  "mooncake_file_capacity_bytes",
    # Memory vs storage kept apart.  Mooncake accounts them separately —
    # mem_cache_hit_bytes_total beside file_cache_hit_bytes_total proves the
    # store knows which tier served a hit — so conflating their capacities
    # into one "L3.5 used" figure reports a percentage of the wrong total.
    "master_allocated_bytes":            "mooncake_mem_used_bytes",
    "master_allocated_file_size_bytes":  "mooncake_file_used_bytes",
    "master_key_count":                  "mooncake_key_count",
    "master_soft_pin_key_count":         "mooncake_soft_pin_key_count",
    "master_active_clients":             "mooncake_active_clients",
    "master_put_end_requests_total":     "mooncake_put_requests_total",
    "master_put_start_requests_total":   "mooncake_put_start_requests_total",
    "master_put_end_failures_total":     "mooncake_put_errors_total",
    # A replica-list request is a metadata lookup on the master ("where is
    # this key?"), not a data read — it can fire with no bytes moved.  It was
    # aliased to get_requests and presented as L3.5 read activity.  Kept under
    # its own name so it is not mistaken for data movement.
    "master_get_replica_list_requests_total": "mooncake_replica_lookups_total",
    "master_get_replica_list_failures_total": "mooncake_get_errors_total",
    "master_exist_key_requests_total":   "mooncake_exist_requests_total",
}

MOONCAKE_MASTER_HISTOGRAM_BASES = ("master_value_size_bytes",)

MOONCAKE_HISTOGRAM_BASES = (
    "mooncake_transfer_duration_seconds",
    "mooncake_get_duration_seconds",
    "mooncake_put_duration_seconds",
)


# Percentile-histogram spec for percentiles.py (canonical, base, scale, unit,
# label).  Emits keys `l3_5_transfer_p50_ms` etc. so they can coexist with the
# SGLang/vLLM request-level percentile keys already written to
# sglang_percentiles_timeseries.json.
MOONCAKE_HISTOGRAM_METRICS = [
    ("l3_5_transfer", "mooncake_transfer_duration_seconds", 1000.0, "ms",
     "L3.5 transfer duration"),
    ("l3_5_get",      "mooncake_get_duration_seconds",      1000.0, "ms",
     "L3.5 get duration"),
    ("l3_5_put",      "mooncake_put_duration_seconds",      1000.0, "ms",
     "L3.5 put duration"),
]


def mooncake_job_candidates() -> list[str]:
    """Prometheus job names to prefer when discovering a Mooncake target."""
    return ["mooncake", "mooncake_store", "mooncake_master"]

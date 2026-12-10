"""Engine-specific wording for finished report HTML.

The report layer is written against SGLang: formulas name canonical
`sglang_*` metrics and prose says "SGLang".  A vLLM run is translated into that
canonical schema at collection time (server_metrics.translate_vllm_scrape), so
the numbers are right but the text names an engine that was not running and
metrics that do not exist on it.  relabel_html() rewrites a finished report for
the engine that produced the data:

  * canonical metric names -> the vLLM metric each value was taken from
    (sglang_num_running_reqs -> vllm:num_requests_running, ...), or
    "<name> (not exported by vLLM)" for SGLang-only metrics;
  * raw file names -> the vllm_* copies writer.write_sglang_files() also writes;
  * SGLang-only launch advice -> the vLLM flag that does the same job;
  * the product name SGLang -> vLLM.

Text inside <script> only gets the product-name rewrite: identifiers and data
keys there may legitimately contain "sglang".  Documents embedded in srcdoc
attributes (the combined report's tabs) are unescaped, rewritten by the same
rules, and escaped again.
"""
from __future__ import annotations

import html as _html
import re

# Canonical base name (without the sglang_/sglang: prefix and without a
# _sum/_count/_bucket suffix) -> vLLM source, mirroring translate_vllm_scrape().
_VLLM_SOURCE = {
    "time_to_first_token_seconds":   "vllm:time_to_first_token_seconds",
    "inter_token_latency_seconds":   "vllm:inter_token_latency_seconds",
    "time_per_output_token_seconds": "vllm:inter_token_latency_seconds",
    "e2e_request_latency_seconds":   "vllm:e2e_request_latency_seconds",
    "queue_time_seconds":            "vllm:request_queue_time_seconds",
    "prompt_tokens_histogram":       "vllm:request_prompt_tokens",
    "generation_tokens_histogram":   "vllm:request_generation_tokens",
    "prompt_tokens":                 "vllm:request_prompt_tokens",
    "generation_tokens":             "vllm:request_generation_tokens",
    "prompt_tokens_total":           "vllm:prompt_tokens_total",
    "generation_tokens_total":       "vllm:generation_tokens_total",
    "num_running_reqs":              "vllm:num_requests_running",
    "num_queue_reqs":                "vllm:num_requests_waiting",
    "token_usage":                   "vllm:kv_cache_usage_perc",
    "full_token_usage":              "vllm:kv_cache_usage_perc",
    "num_used_tokens":               "vllm:kv_cache_usage_perc × kv_cache_size_tokens",
    "kv_used_tokens":                "vllm:kv_cache_usage_perc × kv_cache_size_tokens",
    "max_total_num_tokens":          "vllm:cache_config_info{kv_cache_size_tokens}",
    "page_size":                     "vllm:cache_config_info{block_size}",
    "cached_tokens_total":           "vllm:prompt_tokens_cached_total",
    "realtime_tokens_total":         "vllm:prompt_tokens_by_source_total",
    "evicted_tokens_total":          "vllm:kv_offload_total_bytes_total{transfer_type=GPU_to_CPU} ÷ KV bytes/token",
    "load_back_tokens_total":        "vllm:kv_offload_total_bytes_total{transfer_type=CPU_to_GPU} ÷ KV bytes/token",
    "eviction_duration_seconds_sum":   "vllm:kv_offload_total_time_total{transfer_type=GPU_to_CPU}",
    "eviction_duration_seconds_count": "vllm:kv_offload_size_count{transfer_type=GPU_to_CPU}",
    "eviction_duration_seconds":       "vllm:kv_offload_total_time_total{transfer_type=GPU_to_CPU}",
    "load_back_duration_seconds_sum":   "vllm:kv_offload_total_time_total{transfer_type=CPU_to_GPU}",
    "load_back_duration_seconds_count": "vllm:kv_offload_size_count{transfer_type=CPU_to_GPU}",
    "load_back_duration_seconds":       "vllm:kv_offload_total_time_total{transfer_type=CPU_to_GPU}",
    "hicache_host_total_tokens":     "vllm:cache_config_info{kv_offloading_size} ÷ KV bytes/token",
    "hicache_host_used_tokens":      "min(vllm:kv_offload_total_bytes_total{transfer_type=GPU_to_CPU}, "
                                     "kv_offloading_size) ÷ KV bytes/token (est.)",
    "num_preemptions_total":         "vllm:num_preemptions_total",
}

# realtime_tokens_total{mode=...} has a per-mode vLLM source.
_VLLM_MODE_SOURCE = {
    "prefill_cache":   "vllm:prompt_tokens_by_source_total{source=local_cache_hit|external_kv_transfer}",
    "prefill_compute": "vllm:prompt_tokens_by_source_total{source=local_compute}",
    "decode":          "vllm:generation_tokens_total",
}

# Raw files writer.write_sglang_files() also writes under a vllm_ name.
_FILES = ("sglang_timeseries.csv", "sglang_summary.json")

# SGLang launch advice whose vLLM equivalent is a different flag.
_PHRASES = [
    (re.compile(r"--chunked-prefill-size (\d+)(`?) in SGLang"), r"--max-num-batched-tokens \1\2 in vLLM"),
    (re.compile(r"--kv-cache-dtype fp8_e5m2(`?) in SGLang\s*(?:≥|&ge;|>=)\s*[\d.]+"), r"--kv-cache-dtype fp8\1 in vLLM"),
    (re.compile(r"SGLang RadixAttention prefix tree"), "vLLM automatic prefix cache"),
    (re.compile(r"RadixAttention"), "automatic prefix caching"),
    (re.compile(r"SGLang launch command"), "vLLM server configuration"),
    (re.compile(r"SGLang/vLLM|vLLM/SGLang"), "vLLM"),
]

_Q = r'(?:&amp;quot;|&quot;|"|\')?'
_MODE_RE = re.compile(
    r"(?<![A-Za-z0-9])(Δ)?sglang[_:]realtime_tokens_total\s*[\{\[]\s*mode\s*=\s*" + _Q +
    r"(prefill_cache|prefill_compute|decode)" + _Q + r"\s*[\}\]]")
# The same label after an elided metric name: "Δ…{mode="prefill_cache"}".
_BARE_MODE_RE = re.compile(
    r"([\{\[])\s*mode\s*=\s*" + _Q + r"(prefill_cache|prefill_compute)" + _Q + r"\s*([\}\]])")
_BARE_MODE_SOURCE = {"prefill_cache": "source=local_cache_hit|external_kv_transfer",
                     "prefill_compute": "source=local_compute"}
_METRIC_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:sglang[_:])+([a-z0-9_]+)(?![a-z0-9_]|\.(?:csv|json|jsonl|log|html))"
    r"(\[engine_type=unified\])?")
_KEYS_LONGEST_FIRST = sorted(_VLLM_SOURCE, key=len, reverse=True)
_SUFFIXES = ("_sum", "_count", "_bucket")
# A version-qualified mention is a statement about SGLang; it stays as is.
_PRODUCT_RE = re.compile(r"SGLang(?!\s*(?:≥|&ge;|>=|v)?\s*\d)")
_PRODUCT_LC_RE = re.compile(r"(?<![A-Za-z0-9_])sglang(?![A-Za-z0-9_:])")
# In scripts only a prose use ("sglang inference") is rewritten; a bare
# 'sglang' there may be a key.
_PRODUCT_LC_PROSE_RE = re.compile(r"(?<![A-Za-z0-9_])sglang(?= [a-z])")


def _metric_sub(m: "re.Match") -> str:
    name = m.group(1)
    for key in _KEYS_LONGEST_FIRST:
        if name == key or name.startswith(key + "_"):
            rest = name[len(key):]
            src = _VLLM_SOURCE[key]
            if not rest:
                return src
            if rest in _SUFFIXES and "{" not in src and " " not in src:
                return src + rest
            return f"{src} [{rest.lstrip('_')}]"
    return f"{name} (not exported by vLLM)"


def _rewrite_text(s: str) -> str:
    for f in _FILES:
        s = s.replace(f, "vllm_" + f[len("sglang_"):])
    s = re.sub(r"(?<![A-Za-z0-9_])sglang_summary(?![A-Za-z0-9_.])", "vllm_summary", s)
    for rx, rep in _PHRASES:
        s = rx.sub(rep, s)
    s = _MODE_RE.sub(lambda m: (m.group(1) or "") + _VLLM_MODE_SOURCE[m.group(2)], s)
    s = s.replace("mode=prefill_cache|prefill_compute",
                  "source=local_cache_hit|external_kv_transfer|local_compute")
    s = _BARE_MODE_RE.sub(lambda m: m.group(1) + _BARE_MODE_SOURCE[m.group(2)] + m.group(3), s)
    s = _METRIC_RE.sub(_metric_sub, s)
    return _rewrite_product(s)


def _rewrite_product(s: str, script: bool = False) -> str:
    s = _PRODUCT_RE.sub("vLLM", s)
    return (_PRODUCT_LC_PROSE_RE if script else _PRODUCT_LC_RE).sub("vllm", s)


_SCRIPT_RE = re.compile(r"(<script\b.*?</script>|<style\b.*?</style>)", re.S | re.I)
_SRCDOC_RE = re.compile(r'(\bsrcdoc=")([^"]*)(")', re.S)


def _relabel_vllm(doc: str) -> str:
    out = []
    for part in _SCRIPT_RE.split(doc):
        low = part[:7].lower()
        if low.startswith("<script"):
            out.append(_rewrite_product(part, script=True))
        elif low.startswith("<style"):
            out.append(part)
        else:
            # Embedded documents first, so their scripts keep the script rule;
            # the markup around them gets the full rewrite.
            pieces = []
            pos = 0
            for m in _SRCDOC_RE.finditer(part):
                pieces.append(_rewrite_text(part[pos:m.start()]))
                inner = _relabel_vllm(_html.unescape(m.group(2)))
                pieces.append(m.group(1) + _html.escape(inner, quote=True) + m.group(3))
                pos = m.end()
            pieces.append(_rewrite_text(part[pos:]))
            out.append("".join(pieces))
    return "".join(out)


def relabel_html(doc: str, server_type: str) -> str:
    """Return `doc` worded for `server_type`; unchanged unless it is "vllm"."""
    if (server_type or "").lower() != "vllm":
        return doc
    return _relabel_vllm(doc)

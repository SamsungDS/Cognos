"""report/engine_labels.relabel_html: vLLM wording for SGLang-worded reports."""
from __future__ import annotations

import html

from amoprof.report.engine_labels import relabel_html


def test_sglang_runs_are_untouched():
    doc = "<p>SGLang sglang_num_running_reqs</p>"
    assert relabel_html(doc, "sglang") == doc
    assert relabel_html(doc, "") == doc


def test_metric_names_map_to_vllm_sources():
    out = relabel_html(
        "<p>Δsglang_time_to_first_token_seconds_sum ÷ Δsglang_time_to_first_token_seconds_count; "
        "sglang_num_running_reqs[engine_type=unified]; sglang:token_usage; "
        "Δsglang_load_back_tokens_total × KV bytes; sglang_gen_throughput</p>", "vllm")
    assert "Δvllm:time_to_first_token_seconds_sum ÷ Δvllm:time_to_first_token_seconds_count" in out
    assert "vllm:num_requests_running;" in out
    assert "vllm:kv_cache_usage_perc" in out
    assert "vllm:kv_offload_total_bytes_total{transfer_type=CPU_to_GPU} ÷ KV bytes/token" in out
    assert "gen_throughput (not exported by vLLM)" in out
    assert "sglang" not in out.lower()


def test_mode_labels_map_to_prompt_token_sources():
    out = relabel_html('<p>Δsglang_realtime_tokens_total{mode=&quot;prefill_cache&quot;} / '
                       'sglang:realtime_tokens_total[mode=decode]</p>', "vllm")
    assert ("Δvllm:prompt_tokens_by_source_total{source=local_cache_hit|external_kv_transfer}"
            in out)
    assert "vllm:generation_tokens_total</p>" in out
    out = relabel_html('<p>Δ…{mode="prefill_cache"} + Δ…{mode=&quot;prefill_compute&quot;}</p>', "vllm")
    assert out == ("<p>Δ…{source=local_cache_hit|external_kv_transfer} + "
                   "Δ…{source=local_compute}</p>")


def test_files_phrases_and_product():
    out = relabel_html(
        "<p>sglang_timeseries.csv · sglang_summary.json · set `--chunked-prefill-size 4096` in "
        "SGLang · SGLang/vLLM scheduling · SGLang's gauge · In SGLang 0.5.10 the gauge</p>", "vllm")
    assert "vllm_timeseries.csv · vllm_summary.json" in out
    assert "`--max-num-batched-tokens 4096` in vLLM" in out
    assert "vLLM scheduling · vLLM's gauge" in out
    # A version-qualified statement is about SGLang and is kept.
    assert "In SGLang 0.5.10 the gauge" in out


def test_scripts_only_get_prose_rewrites():
    doc = ("<script>if(txt.includes('sglang inference')) x(d['sglang']); "
           "var t='SGLang Token Throughput'; d.sglang_summary;</script>")
    out = relabel_html(doc, "vllm")
    assert "txt.includes('vllm inference')" in out
    assert "d['sglang']" in out and "d.sglang_summary" in out
    assert "'vLLM Token Throughput'" in out


def test_srcdoc_documents_are_relabelled_with_the_same_rules():
    inner = ("<h3>SGLang Inference Metrics</h3><p>sglang_num_queue_reqs</p>"
             "<script>t.includes('sglang inference'); k['sglang'];</script>")
    doc = f'<iframe srcdoc="{html.escape(inner, quote=True)}"></iframe><p>SGLang</p>'
    out = relabel_html(doc, "vllm")
    got = html.unescape(out.split('srcdoc="', 1)[1].split('"', 1)[0])
    assert "<h3>vLLM Inference Metrics</h3>" in got
    assert "vllm:num_requests_waiting" in got
    assert "t.includes('vllm inference'); k['sglang'];" in got
    assert out.endswith("<p>vLLM</p>")
    # Idempotent: a second pass changes nothing.
    assert relabel_html(out, "vllm") == out

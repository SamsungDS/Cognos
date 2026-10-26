"""Hiding unconfigured L3 / L3.5 tiers in reports, and TP/DP defaults when
the inference server's launch did not set them."""
from __future__ import annotations

import argparse

from amoprof import cli
from amoprof.report import amoprof as end_report
from amoprof.report import combined, interactive


# ── TP / DP from the launch command ─────────────────────────────────────────

def test_parallel_sizes_default_to_one_when_not_set():
    argv = ["/opt/python/bin/vllm", "serve", "Qwen/Qwen2.5-7B-Instruct", "--port", "8000"]
    out = cli._parallel_sizes_from_argv(argv, "vllm")
    assert (out["tp_size"], out["dp_size"]) == (1, 1)
    assert out["_amoprof_tp_size_source"] == "vllm default (not set at launch)"


def test_parallel_sizes_from_explicit_flags():
    vllm = cli._parallel_sizes_from_argv(
        ["vllm", "serve", "m", "-tp", "4", "--data-parallel-size=2"], "vllm")
    assert (vllm["tp_size"], vllm["dp_size"]) == (4, 2)
    assert vllm["_amoprof_tp_size_source"] == "launch command"
    sgl = cli._parallel_sizes_from_argv(
        ["python", "-m", "sglang.launch_server", "--tp-size", "8"], "sglang")
    assert (sgl["tp_size"], sgl["dp_size"]) == (8, 1)


def test_engine_argv_is_not_a_shell_mentioning_it():
    assert cli._is_engine_argv(["/opt/python/bin/vllm", "serve", "m"], "vllm")
    assert cli._is_engine_argv(["python3", "-m", "sglang.launch_server"], "sglang")
    assert not cli._is_engine_argv(["bash", "-c", "pgrep -f 'vllm serve'"], "vllm")


def _args():
    return argparse.Namespace(sglang_host="127.0.0.1", sglang_port=8000, model="m")


def test_setup_tp_for_vllm_without_tp_flag():
    si = {"block_size": "16", "_amoprof_runtime": "vllm", "model": "m",
          "launch_command": "vllm serve m --port 8000"}
    s = cli._server_info_to_setup_details(si, _args())
    assert s["TP size"] == 1 and s["DP size"] == 1
    assert s["TP size source"] == "vllm default (not set at launch)"
    assert s["vLLM launch command"] == "vllm serve m --port 8000"


def test_setup_tp_for_sglang():
    reported = cli._server_info_to_setup_details({"tp_size": 8, "model_path": "m"}, _args())
    assert (reported["TP size"], reported["TP size source"]) == (8, "server_info")
    from_cmd = cli._server_info_to_setup_details(
        {"launch_command": "python -m sglang.launch_server --model-path m --tp-size 2"}, _args())
    assert (from_cmd["TP size"], from_cmd["TP size source"]) == (2, "launch command")
    default = cli._server_info_to_setup_details({"model_path": "m"}, _args())
    assert (default["TP size"], default["DP size"]) == (1, 1)
    assert default["TP size source"] == "sglang default (not set at launch)"


# ── Executive tab: which tiers are hidden ───────────────────────────────────

def test_hidden_tiers():
    assert combined._exec_hidden_tiers(False, False) == {"L3", "L3.5"}
    assert combined._exec_hidden_tiers(True, False) == {"L3.5"}
    assert combined._exec_hidden_tiers(True, True) == set()


def test_tier_labels_and_series():
    none = combined._exec_hidden_tiers(False, False)
    local = combined._exec_hidden_tiers(True, False)
    lbl = combined._exec_tier_label_hidden
    assert lbl("L3 KV utilization", none) and lbl("L3.5 node CPU util", none)
    assert not lbl("L2 KV residency (est.)", none)
    assert lbl("L3.5 node CPU util", local) and not lbl("L3 KV utilization", local)
    hid = combined._exec_tier_series_hidden
    # The local SSD rides the "L3.5" key, labelled through _TIER_NODE.
    ssd = {"tier": "L3.5", "label": "L3 local SSD storage BW"}
    assert hid(ssd, none) and not hid(ssd, local)
    assert hid({"tier": "L3.5", "label": "L3.5 node · CPU util"}, local)
    assert not hid({"tier": "L2", "label": "evict  L1→L2"}, none)


def test_renderer_drops_hidden_series_and_retitles():
    s = [{"tier": "L2", "label": "L2 DRAM read", "t": [0, 1, 2], "v": [1.0, 2.0, 3.0], "cap": 0,
          "color": "#fff"},
         {"tier": "L3.5", "label": "L3.5 node DRAM read", "t": [0, 1, 2], "v": [1.0, 2.0, 3.0],
          "cap": 0, "color": "#000"}]
    tok = combined._EXEC_HIDDEN_TIERS.set(frozenset({"L3", "L3.5"}))
    try:
        svg = combined._amoprof_exec_svg_tier_occupancy(
            s, mode="abs", title="DRAM read/write transactions over the run (L2 + L3.5)")
        assert "L2 DRAM read" in svg and "L3.5 node DRAM read" not in svg
        assert "over the run (L2)" in svg
        assert combined._amoprof_exec_svg_tier_occupancy(s[1:], mode="abs", title="x") == ""
    finally:
        combined._EXEC_HIDDEN_TIERS.reset(tok)
    # Outside the executive builder nothing is filtered.
    assert "L3.5 node DRAM read" in combined._amoprof_exec_svg_tier_occupancy(s, mode="abs", title="x")


# ── End Report and Interactive tab ──────────────────────────────────────────

def test_drop_marked_sections():
    html = ("<p>a</p>\n<!-- §G CROSS-LAYER KPIs -->\n<div class='card'><div>x</div>"
            "<details><summary>s</summary></details></div>\n<!-- HBM BANDWIDTH -->\n<div>keep</div>"
            "<p>L2 is 10× slower<!-- L3 TIER COST SENTENCE --><span>, L3 is slower</span>.</p>")
    out = end_report._drop_marked_sections(html, end_report._L3_ONLY_SECTIONS)
    assert "CROSS-LAYER" not in out and "x</div>" not in out
    assert "<div>keep</div>" in out and "L2 is 10× slower.</p>" in out


def test_metrics_has_l3_tier():
    m = end_report.Metrics()
    m.l3_configured, m.l3_backend_class = True, "host_dram_only"
    assert not m.has_l3_tier
    m.l3_backend_class = "local_ssd"
    assert m.has_l3_tier


def test_interactive_charts_without_l3():
    rows = [{"time_sec": float(t), "sglang:evicted_tokens_total": t * 10.0,
             "sglang:load_back_tokens_total": t * 5.0, "sglang:backuped_tokens_total": t * 2.0}
            for t in range(4)]
    with_l3 = interactive._chart_eviction(rows)
    without = interactive._chart_eviction(rows, include_backup=False)
    assert any(tr["name"] == "Backup tok/s" for tr in with_l3["data"])
    assert not any(tr["name"] == "Backup tok/s" for tr in without["data"])
    assert "L3 (local storage)" in interactive._stack_overview_section()
    assert "L3 (local storage)" not in interactive._stack_overview_section(include_l3=False)


def test_launch_tuning_matches_engine_and_tiers():
    html = ("<h2>Setup-aware SGLang launch tuning</h2><ul>"
            + "".join(interactive._SGLANG_TUNING) + interactive._L3_TUNING + "</ul>")
    out = interactive._tune_corr_sections(html, vllm=True, has_l3=False)
    assert "vLLM launch tuning" in out and "--gpu-memory-utilization" in out
    assert "--kv-offloading-size" in out and "--max-num-batched-tokens" in out
    assert "--mem-fraction-static" not in out and "--hicache-size" not in out
    assert "--file-storage-path" not in out and "L3" not in out
    sgl = interactive._tune_corr_sections(html, vllm=False, has_l3=True)
    assert sgl == html

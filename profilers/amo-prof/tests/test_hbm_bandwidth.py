"""HBM bandwidth is DCGM's measurement, or a weights-only estimate -- never >100%.

The End Report estimated HBM read bandwidth as 85% of HBM *used* per decode
step.  HBM used is mostly the reserved KV pool, so Qwen2.5-0.5B (about 1 GB
of weights) on a 37 GB GPU "read" 31 GB per output token: 646% of a peak
that was itself a fixed 2000 GB/s on a 1555 GB/s A100 40 GB.
"""
import json
import pathlib
import sys

import pytest

from amoprof.report.metric_kernels import (
    gpu_hbm_bandwidth_gbs, hbm_bandwidth_from_activity, model_params_from_name)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

A100_40 = 1555.0


def _rows(act_pct=40.0, busy=1, n=10, n_gpu=8):
    return [{"time_sec": t * 15.0, "gpu_idx": g,
             "gpu_util": 60.0 if g == busy else 0.0,
             "mem_used": 36_000.0 if g == busy else 0.0, "mem_total": 40960.0,
             "hbm_bw_pct": act_pct if g == busy else 0.0}
            for t in range(n) for g in range(n_gpu)]


def test_activity_is_averaged_over_the_serving_gpus():
    r = hbm_bandwidth_from_activity(_rows(), [1], A100_40)
    assert r["util_pct"] == pytest.approx(40.0)
    assert r["bw_gbs"] == pytest.approx(0.4 * A100_40)
    # Over all eight GPUs the same run would read 5%.
    assert hbm_bandwidth_from_activity(_rows(), None, A100_40)["util_pct"] == pytest.approx(5.0)


def test_no_activity_means_not_measured():
    assert hbm_bandwidth_from_activity(_rows(act_pct=0.0), [1], A100_40) == {}
    assert hbm_bandwidth_from_activity([{"gpu_idx": 0, "time_sec": 0}], [0], A100_40) == {}


def test_params_from_model_name():
    assert model_params_from_name("Qwen/Qwen2.5-0.5B-Instruct") == pytest.approx(0.5e9)
    assert model_params_from_name("google/gemma-4-31b-it") == pytest.approx(31e9)
    assert model_params_from_name("meta-llama/Llama-3.1-8B-Instruct") == pytest.approx(8e9)
    assert model_params_from_name("deepseek-r1-distill-llama-70b") == pytest.approx(70e9)
    assert model_params_from_name("mistral-instruct") == 0.0


def test_spec_table_covers_the_executive_models():
    assert gpu_hbm_bandwidth_gbs("NVIDIA A100-PCIE-80GB", 80)[0] == 1935.0
    assert gpu_hbm_bandwidth_gbs("NVIDIA A100-SXM4-80GB", 80)[0] == 2039.0
    assert gpu_hbm_bandwidth_gbs("NVIDIA H200", 141)[0] == 4800.0
    assert gpu_hbm_bandwidth_gbs("NVIDIA L40", 48)[0] == 864.0


def _raw(tmp_path, *, model="Qwen/Qwen2.5-0.5B-Instruct", act_pct=40.0, with_activity=True):
    from test_hbm_serving_gpus import _raw as _base
    raw = _base(tmp_path)
    sd = json.loads(raw.joinpath("setup_details.json").read_text())
    sd["Model"] = model
    raw.joinpath("setup_details.json").write_text(json.dumps(sd))
    cols = ["time_sec", "gpu_idx", "gpu_util", "mem_used", "mem_total"] + (
        ["hbm_bw_pct"] if with_activity else [])
    raw.joinpath("gpu_timeseries.csv").write_text(
        ",".join(cols) + "\n"
        + "\n".join(",".join(str(r[c]) for c in cols) for r in _rows(act_pct)) + "\n")
    return raw


def _metrics(raw):
    from amoprof.report.amoprof import extract_metrics, load_raw_dir
    return extract_metrics(load_raw_dir(raw))


def test_measured_activity_wins(tmp_path):
    m = _metrics(_raw(tmp_path))
    assert m.hbm_bw_source == "measured"
    assert m.hbm_peak_bw_gbs == A100_40 and "A100 40 GB" in m.hbm_peak_label
    assert m.hbm_bw_util_pct == pytest.approx(40.0)
    assert m.hbm_read_bw_gbs == pytest.approx(0.4 * A100_40, abs=0.1)
    assert m.hbm_write_bw_gbs == 0.0                      # DRAM_ACTIVE does not split
    assert "serving GPU(s) [1]" in m.hbm_bw_note


def test_estimate_counts_weights_not_hbm_used(tmp_path):
    m = _metrics(_raw(tmp_path, with_activity=False))
    assert m.hbm_bw_source == "estimate"
    want = 0.5e9 * 2 / 1 / (m.tpot_ms / 1000) / 1e9       # 0.5B bf16, TP=1
    assert m.hbm_read_bw_gbs == pytest.approx(want, abs=0.1)
    assert m.hbm_bw_util_pct <= 100
    # The old rule: 85% of 36,000 MiB per output token.
    assert m.hbm_read_bw_gbs < 36_000 * 1048576 * 0.85 / (m.tpot_ms / 1000) / 1e9 / 10


def test_an_estimate_above_the_device_peak_is_not_shown(tmp_path):
    m = _metrics(_raw(tmp_path, model="meta-llama/Llama-3.1-405B", with_activity=False))
    assert m.hbm_bw_source == ""
    assert m.hbm_read_bw_gbs == 0 and m.hbm_bw_util_pct == 0
    assert "exceeds" in m.hbm_bw_note


def test_hover_stats_describe_the_serving_gpus(tmp_path):
    # The End Report's hover strip read gpu_summary's node-wide means
    # ("HBM used 10.8 GB · DCGM active 1%") beside tiles reading 37.1 GB / 5.8%.
    from amoprof.report.enhancer import _build_tooltip_data
    tt = _build_tooltip_data(_raw(tmp_path))
    bw = tt["hbm (gpu) bandwidth"]
    assert "DCGM DRAM active 40.0%" in bw
    assert "37.7 GB/GPU mean" in bw and "serving GPU(s) [1]" in bw
    assert "<b>HBM</b> 37.7 GB" in tt["gpu utilisation"]

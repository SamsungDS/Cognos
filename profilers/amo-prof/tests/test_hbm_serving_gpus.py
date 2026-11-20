"""L1 HBM used counts the GPUs the server runs on, not the node average.

TP=1 on an 8-GPU node, the server on GPU 1 holding ~36 GB: the tile read
"4.4 GB / 40 GB" because gpu_summary's mean covers all eight GPUs (seven at
0 MiB) and was then multiplied by one serving GPU.
"""
import json
import pathlib
import re
import sys

import pytest

from amoprof.report.metric_kernels import resolve_gpu_hbm, serving_gpu_hbm

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

USED_MIB = 36_000.0
N_GPU = 8
GB = USED_MIB * 1048576 / 1e9          # 37.7 GB


def _rows(n_samples=10, busy=(1,)):
    rows = []
    for t in range(n_samples):
        for g in range(N_GPU):
            on = g in busy
            rows.append({"time_sec": t * 15.0, "gpu_idx": g,
                         "gpu_util": 60.0 if on else 0.0,
                         "mem_used": USED_MIB if on else 0.0, "mem_total": 40960.0})
    return rows


def test_serving_gpu_is_selected_by_activity_not_index():
    r = serving_gpu_hbm(_rows(), 1)
    assert r["gpu_idx"] == [1] and r["gpus_present"] == N_GPU
    assert r["per_gpu_used_mib"] == USED_MIB


def test_all_gpus_serving_keeps_the_node_mean():
    r = serving_gpu_hbm(_rows(busy=range(N_GPU)), 8)
    assert r["gpu_idx"] == list(range(N_GPU)) and r["per_gpu_used_mib"] == USED_MIB


def test_resolver_uses_the_serving_gpus():
    summary = {"hbm_used_mb_mean": USED_MIB / N_GPU, "gpu_count": N_GPU}
    h = resolve_gpu_hbm(summary, {"TP size": 1}, {"hbm_per_gpu_gb": 40.0, "gpu_count": 8},
                        gpu_rows=_rows())
    assert h["gpu_count"] == 1
    assert h["used_gb"] == pytest.approx(GB)
    assert "[1] of 8" in h["used_source"]
    # Without per-GPU rows the summary is all there is.
    h0 = resolve_gpu_hbm(summary, {"TP size": 1}, {"hbm_per_gpu_gb": 40.0})
    assert h0["used_gb"] == pytest.approx(GB / N_GPU)


def _raw(tmp_path):
    from test_l35_report_consistency import _mk
    raw = _mk(tmp_path / "r", backend="mooncake")
    sd = json.loads(raw.joinpath("setup_details.json").read_text())
    sd["TP size"] = 1
    raw.joinpath("setup_details.json").write_text(json.dumps(sd))
    raw.joinpath("gpu_summary.json").write_text(json.dumps(
        {"gpu_count": N_GPU, "hbm_used_mb_mean": USED_MIB / N_GPU,
         "hbm_total_mb_per_gpu": 40960.0, "hbm_util_pct_mean": 11.0, "gpu_util_mean": 7.5}))
    raw.joinpath("gpu_config.json").write_text(json.dumps(
        {"gpu_name": "NVIDIA A100-SXM4-40GB", "gpu_count": N_GPU, "hbm_per_gpu_gb": 40.0,
         "gpus": [{"index": i, "name": "NVIDIA A100-SXM4-40GB", "memory_total_mib": 40960.0}
                  for i in range(N_GPU)]}))
    cols = ["time_sec", "gpu_idx", "gpu_util", "mem_used", "mem_total"]
    raw.joinpath("gpu_timeseries.csv").write_text(
        ",".join(cols) + "\n"
        + "\n".join(",".join(str(r[c]) for c in cols) for r in _rows()) + "\n")
    return raw


def test_executive_tile(tmp_path):
    from amoprof.report.combined import build_executive_summary_html
    html = build_executive_summary_html(_raw(tmp_path).parent, run_label="t")
    i = html.find("L1 HBM used — raw (all GPUs)")
    seg = re.sub(r"<[^>]+>", " ", html[i:i + 1500])
    m = re.search(r"([\d.]+) GB / ([\d.]+) GB", seg)
    assert m and float(m.group(1)) == pytest.approx(GB, abs=0.06), seg[:300]
    assert "serving GPU(s) [1] of 8" in seg


def test_interactive_tile(tmp_path):
    from amoprof.report.interactive import build_report
    raw = _raw(tmp_path)
    page = pathlib.Path(build_report(raw, tmp_path / "i.html", run_label="t")).read_text(encoding="utf-8")
    i = page.find("HBM used (all GPUs)")
    seg = re.sub(r"<[^>]+>", " ", page[i:i + 1500])
    m = re.search(r"([\d.]+) / ([\d.]+)", seg)
    assert m and float(m.group(1)) == pytest.approx(GB, abs=0.06), seg[:300]


def test_end_report_metrics(tmp_path):
    from amoprof.report.amoprof import extract_metrics, load_raw_dir
    m = extract_metrics(load_raw_dir(_raw(tmp_path)))
    assert m.hbm_used_mb_mean == pytest.approx(USED_MIB, rel=1e-6)
    assert m.hbm_util_pct == pytest.approx(USED_MIB / 40960 * 100, abs=0.1)

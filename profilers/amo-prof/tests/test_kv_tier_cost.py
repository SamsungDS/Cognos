"""The KV$ Per Cache Tier cost card: one calculation, rendered once.

What it got wrong:
  * the tiles costed total context tokens while the formula printed the
    cached-token count, so text and tiles disagreed by 1.29x;
  * L2 used the AMDuProf DRAM bandwidth reading -- a utilisation, on the
    wrong path (L2 reaches the GPU over PCIe);
  * L1 was a fixed 2000 GB/s (A100 40 GB HBM2 is 1555 GB/s) and L3 a fixed
    3.5 GB/s NVMe figure even on a Mooncake (L3.5) run;
  * TP was ignored, the "TTFT" scenarios were whole-run totals set beside a
    per-request mean, and the mix was weighted by a cumulative backup counter.
"""
import json
import pathlib
import re
import sys
import types

import pytest

from amoprof.report.metric_kernels import (
    gpu_hbm_bandwidth_gbs, kv_tier_read_cost, pcie_bandwidth_gbs)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

KVB = 983_040          # 60 layers x 16 heads x 256 dim x 2 (K,V) x 2 bytes


def test_hbm_spec_comes_from_the_gpu_model():
    assert gpu_hbm_bandwidth_gbs("NVIDIA A100-SXM4-40GB", 40.0)[0] == 1555.0
    assert gpu_hbm_bandwidth_gbs("NVIDIA A100-SXM4-80GB", 80.0)[0] == 2039.0
    assert gpu_hbm_bandwidth_gbs("NVIDIA H100 80GB HBM3", 80.0)[0] == 3350.0
    assert gpu_hbm_bandwidth_gbs("Mystery GPU", 40.0) == (0.0, "")


def test_pcie_spec():
    assert pcie_bandwidth_gbs("4", "16") == (31.5, "PCIe Gen4 x16 spec")
    assert pcie_bandwidth_gbs("", "16") == (0.0, "")


def _tiers(l3_bw=0.0):
    return [
        {"key": "L1", "name": "L1 HBM", "path": "p", "bw_gbs": 1555.0, "bw_label": "x",
         "parallel": True, "resident_tokens": 150_000, "capacity_tokens": 196_153},
        {"key": "L2", "name": "L2 host DRAM", "path": "p", "bw_gbs": 31.5, "bw_label": "x",
         "parallel": True, "resident_tokens": 900_000, "capacity_tokens": 392_307},
        {"key": "L3.5", "name": "L3.5 Mooncake", "path": "p", "bw_gbs": l3_bw, "bw_label": "x",
         "parallel": False, "resident_tokens": 5e6, "capacity_tokens": 0,
         "reason": "network link bandwidth not given"},
    ]


def test_tp_scales_hbm_and_pcie_not_the_network_link():
    r = kv_tier_read_cost(kv_bytes_per_token=KVB, tp=8, tiers=_tiers(l3_bw=25.0),
                          cached_tokens=1e6, requests=100, ttft_ms=900.0)
    by = {t["key"]: t for t in r["tiers"]}
    assert by["L1"]["per_token_ms"] == pytest.approx(KVB / (1555e9 * 8) * 1e3)
    assert by["L2"]["per_token_ms"] == pytest.approx(KVB / (31.5e9 * 8) * 1e3)
    assert by["L3.5"]["per_token_ms"] == pytest.approx(KVB / 25e9 * 1e3)


def test_per_request_scenarios_and_actual_mix_reproduce_observed_ttft():
    r = kv_tier_read_cost(kv_bytes_per_token=KVB, tp=8, tiers=_tiers(),
                          cached_tokens=1_000_000, requests=100, ttft_ms=900.0)
    assert r["mean_cached_per_request"] == 10_000
    by = {t["key"]: t for t in r["tiers"]}
    assert by["L2"]["per_request_ms"] == pytest.approx(10_000 * by["L2"]["per_token_ms"])
    assert r["non_cache_ms"] + r["actual_cache_ms"] == pytest.approx(900.0)
    assert by["L1"]["ttft_ms"] < 900.0 < by["L2"]["ttft_ms"]


def test_weights_are_resident_tokens_capped_and_omitted_tiers_drop_out():
    r = kv_tier_read_cost(kv_bytes_per_token=KVB, tp=8, tiers=_tiers(),
                          cached_tokens=1e6, requests=100, ttft_ms=900.0)
    by = {t["key"]: t for t in r["tiers"]}
    assert by["L2"]["resident_tokens"] == 392_307          # capped at capacity
    assert by["L3.5"]["per_token_ms"] == 0 and by["L3.5"]["ttft_ms"] == 0
    assert by["L3.5"]["share"] == 0
    want = (150_000 * by["L1"]["per_token_ms"] + 392_307 * by["L2"]["per_token_ms"]) / 542_307
    assert r["weighted_per_token_ms"] == pytest.approx(want)


# ---- the rendered card ------------------------------------------------------

def _section(r, kvb=KVB):
    from amoprof.report.amoprof import kv_tier_cost_section_html
    return kv_tier_cost_section_html(types.SimpleNamespace(kv_tier_cost=r, kv_bytes_per_token=kvb))


def _tier_cost_failures(section):
    import validate_report
    res = validate_report.validate_html(section, "t")
    checks = [f for f in res.failures if "tier cost" in f]
    return checks, res


def test_section_text_tiles_and_formula_agree():
    r = kv_tier_read_cost(kv_bytes_per_token=KVB, tp=8, tiers=_tiers(),
                          cached_tokens=1_234_567, requests=1_000, ttft_ms=812.3)
    s = _section(r)
    fails, res = _tier_cost_failures(s)
    assert not fails, fails
    # the per-request and mean checks actually ran
    assert sum(1 for _ in re.finditer(r"From L", s)) == 2
    assert 'data-selfcheck="ok"' in s
    assert "1,235" in s                                     # mean cached / request
    assert "L3.5 Mooncake</b> is omitted" in s and "L3.5 link GB/s" not in s.split("omitted")[0]
    for stale in ("AMDuProf", "570", "10&times; slower", "A100 HBM2e spec", "NVMe-only"):
        assert stale not in s


def test_validator_catches_a_formula_that_does_not_multiply_out():
    r = kv_tier_read_cost(kv_bytes_per_token=KVB, tp=8, tiers=_tiers(),
                          cached_tokens=1_000_000, requests=100, ttft_ms=900.0)
    s = re.sub(r"(From L2 host DRAM\s+: )10,000", r"\g<1>12,880", _section(r))
    fails, _ = _tier_cost_failures(s)
    assert any("L2 host DRAM" in f for f in fails), fails


# ---- end to end through extract_metrics --------------------------------------

# A backing tier is costed when the setup declares one, as real setup files do.
DECLARED_L35 = {"L3 storage type": "AI Memory Node (Mooncake)"}


def _raw(tmp_path, backend, **setup_extra):
    from test_l35_report_consistency import _mk
    raw = _mk(tmp_path / backend, backend=backend)
    sd = json.loads(raw.joinpath("setup_details.json").read_text())
    sd.update(setup_extra)
    raw.joinpath("setup_details.json").write_text(json.dumps(sd))
    raw.joinpath("gpu_config.json").write_text(json.dumps({
        "gpu_name": "NVIDIA A100-SXM4-40GB", "hbm_per_gpu_gb": 40.0, "gpu_count": 8,
        "gpus": [{"index": i, "name": "NVIDIA A100-SXM4-40GB", "pcie_gen_max": "4",
                  "pcie_width_max": "16"} for i in range(8)]}))
    # A busy AMDuProf DRAM reading must not become the L2 bandwidth.
    raw.joinpath("dram_bw_summary.json").write_text(json.dumps({"dram_total_bw_gbs": 180.0}))
    return raw


def _metrics(raw):
    from amoprof.report.amoprof import extract_metrics, load_raw_dir
    return extract_metrics(load_raw_dir(raw))


def test_mooncake_run_costs_l1_l2_and_omits_l35_without_a_link_figure(tmp_path):
    m = _metrics(_raw(tmp_path, "mooncake", **DECLARED_L35))
    r = m.kv_tier_cost
    by = {t["key"]: t for t in r["tiers"]}
    assert r["tp"] == 8
    assert by["L1"]["bw_gbs"] == 1555.0 and by["L1"]["links"] == 8
    assert by["L2"]["bw_gbs"] == 31.5 and by["L2"]["links"] == 8
    assert m.kv_l2_bw_gbs == pytest.approx(31.5 * 8)
    assert "L3" not in by
    assert by["L3.5"]["per_token_ms"] == 0 and "L3.5 link GB/s" in by["L3.5"]["reason"]
    assert r["cached_tokens"] == m.reuse_reused_tokens
    assert r["requests"] == 1000
    assert m.kv_ttft_l1_ms == pytest.approx(by["L1"]["ttft_ms"], abs=0.1)


def test_l35_link_from_setup_is_costed_on_one_link(tmp_path):
    m = _metrics(_raw(tmp_path, "mooncake", **DECLARED_L35, **{"L3.5 link GB/s": 25}))
    l35 = next(t for t in m.kv_tier_cost["tiers"] if t["key"] == "L3.5")
    assert l35["links"] == 1
    assert l35["per_token_ms"] == pytest.approx(m.kv_bytes_per_token / 25e9 * 1e3)


def test_an_undeclared_backing_tier_is_not_costed(tmp_path):
    # Without an explicit L3 / L3.5 declaration the report hides the backing
    # tier's sections (Metrics.has_l3_tier); the cost section follows it.
    m = _metrics(_raw(tmp_path, "mooncake"))
    assert not m.has_l3_tier
    assert [t["key"] for t in m.kv_tier_cost["tiers"]] == ["L1", "L2"]

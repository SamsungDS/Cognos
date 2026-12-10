"""Formula notes name the divisor their value is computed with.

Sizes are decimal across the report (KB = 1e3, MB = 1e6, GB = 1e9).  The
"L2 KV residency (est.)" tile read 21.4 GB / 40 GB -- 1,743,255 tokens x
12,288 B / 1e9 -- under a note saying "÷ 1024³ [GB]", which recomputes to
19.95 / 37.30 GiB.  Fourteen registry notes made the same claim.
"""
import json
import pathlib
import re
import sys

import pytest

from amoprof.report import metric_formulas

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402

_BINARY = re.compile(r"÷ 1024(?:³| ·|\s)[^\[\]]{0,80}\[(?:KB|MB|GB)(?:/s|/GPU)?\]")


def _registry():
    reg = {}
    for name in dir(metric_formulas):
        v = getattr(metric_formulas, name)
        if isinstance(v, dict) and v and all(isinstance(x, str) for x in v.values()):
            reg.update(v)
    return reg


def test_no_registry_note_divides_by_1024_into_a_decimal_unit():
    bad = {k: v for k, v in _registry().items() if _BINARY.search(v)}
    assert not bad, bad


def test_l2_residency_note_matches_its_value(tmp_path):
    raw = _mk(tmp_path / "r", backend="mooncake")
    (raw / "model_config.json").write_text(json.dumps(
        {"num_hidden_layers": 24, "num_key_value_heads": 2, "head_dim": 64,
         "torch_dtype": "bfloat16"}))                         # 12,288 B/token
    from amoprof.report.combined import build_executive_summary_html
    html = build_executive_summary_html(raw.parent, run_label="t")
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    i = txt.find("L2 KV residency (est.)")
    tile = txt[i:i + 600]
    assert "KV_bytes_per_token ÷ 1e9 [GB]" in tile and "1024³" not in tile
    m = re.search(r"\(est\.\) ([\d.]+) GB / ([\d,]+) GB", tile)
    # Fixture: host total 392,307 tokens x 12,288 B / 1e9 = 4.82 GB, the
    # timeseries gauge -- the same pool the "L2 KV utilization" tile reads.
    assert m and float(m.group(2).replace(",", "")) == pytest.approx(392_307 * 12_288 / 1e9, abs=0.6)


def test_validator_flags_a_binary_divisor_note():
    import validate_report
    body = "<p>tokens × KV_bytes_per_token ÷ 1024³ [GB] · note</p>" * 50
    res = validate_report.validate_html(body, "t")
    assert any("decimal divisor" in f for f in res.failures)


def test_residency_and_kv_utilization_size_the_same_pool(tmp_path):
    # The summary here has no HiCache gauges; both tiles must still read the
    # timeseries pool (392,307 tokens) -- residency once fell back to the
    # host's whole DRAM (1,082 GB) beside a utilization of the 392K pool.
    raw = _mk(tmp_path / "u", backend="mooncake")
    (raw / "model_config.json").write_text(json.dumps(
        {"num_hidden_layers": 24, "num_key_value_heads": 2, "head_dim": 64,
         "torch_dtype": "bfloat16"}))
    from amoprof.report.combined import build_executive_summary_html
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", build_executive_summary_html(raw.parent, run_label="t")))
    j = txt.find("L2 KV utilization")
    assert "/ 392K tok" in txt[j:j + 400]
    i = txt.find("L2 KV residency (est.)")
    cap = float(re.search(r"\(est\.\) [\d.]+ GB / ([\d,.]+) GB", txt[i:i + 120]).group(1).replace(",", ""))
    assert cap == pytest.approx(392_307 * 12_288 / 1e9, abs=0.6)

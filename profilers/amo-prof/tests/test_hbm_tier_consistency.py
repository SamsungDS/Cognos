"""The cache-tier line and the L1 HBM tile describe the same device.

The line read "L1 (HBM: 112 GB)" -- the KV pool -- above an "L1 HBM used
271.0 GB / 344 GB" tile, which looked like two answers to one question.  The
pool is part of HBM used; the line now names both and the tile shows the split.
"""
import pathlib
import re
import sys

import validate_report as vr
from amoprof.report.combined import build_executive_summary_html

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402


def _num(s):
    return float(s.replace(",", ""))


def _report(tmp_path):
    html = build_executive_summary_html(_mk(tmp_path / "r").parent, run_label="t")
    unesc = html.replace("&amp;", "&")
    tier = re.search(r"Inference Cache Tier \(KV Pool\)</b>: ([^<]+)", unesc).group(1)
    tile = next((v, n) for l, v, n in vr._tiles(html) if l.lower().startswith("l1 hbm used"))
    return html, tier, tile


def test_tier_line_names_usage_device_total_and_kv_pool(tmp_path):
    _html, tier, (val, _note) = _report(tmp_path)
    m = re.search(r"L1 \(HBM total usage ([\d,.]+) of ([\d,.]+) GB \[model weights ([\d,.]+) \+ "
                  r"KV pool ([\d,.]+) \+ activations/runtime ([\d,.]+)\], KV pool ([\d,.]+) GB\)", tier)
    assert m, tier
    used, cap = (_num(x) for x in re.match(r"([\d,.]+) GB / ([\d,.]+) GB", val).groups())
    assert m.group(1) == val.split(" GB")[0]                  # the tile's figure, as printed
    assert abs(_num(m.group(2)) - cap) <= 1                  # same device total
    wts, pool_in, other, pool = (_num(m.group(i)) for i in (3, 4, 5, 6))
    assert abs(wts + pool_in + other - used) < 0.2           # total usage = its parts
    assert abs(pool_in - pool) < 1 and pool <= used           # KV pool shown on its own too
    assert "L2 (DRAM KV pool: " in tier


def test_tile_splits_hbm_used_into_its_parts(tmp_path):
    _html, tier, (val, note) = _report(tmp_path)
    pool_tier = _num(re.search(r"KV pool ([\d,.]+) GB\)", tier).group(1))
    m = re.search(r"([\d,.]+) GB used = KV pool ([\d,.]+) GB .*?\+ (?:weights ([\d,.]+) GB \+ "
                  r"activations / runtime|weights, activations / runtime) ([\d,.]+) GB", note)
    assert m, note
    used, pool, wts, other = (_num(x) if x else 0.0 for x in m.groups())
    assert abs(used - _num(val.split(" GB")[0])) < 0.1      # the tile's own figure
    assert abs(pool - pool_tier) < 1                         # the tier line's pool
    assert abs(pool + wts + other - used) < 0.2              # parts add up


def test_validator_passes_the_report_and_catches_a_mismatch(tmp_path):
    html, _tier, _tile = _report(tmp_path)
    names = lambda h: {f.split(" — ")[0] for f in vr.validate_html(h, "t").failures}  # noqa: E731
    checks = ("TILES L1 KV pool in the cache tier fits inside L1 HBM used",
              "TILES cache-tier L1 HBM total equals the L1 HBM tile's capacity",
              "TILES cache-tier L1 HBM used equals the L1 HBM tile",
              "TILES cache-tier L1 usage parts add up to its total")
    assert not names(html) & set(checks)
    bad = (re.sub(r"L1 \(HBM total usage [\d,.]+ of [\d,.]+ GB \[[^\]]*\], KV pool [\d,.]+ GB\)",
                  "L1 (HBM total usage 1.0 of 999 GB [model weights 5.0 + KV pool 9,999.0 "
                  "+ activations/runtime 1.0], KV pool 9,999 GB)", html, count=1))
    assert set(checks) <= names(bad)

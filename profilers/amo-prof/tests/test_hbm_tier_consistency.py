"""The cache-tier line and the L1 HBM tile describe the same device.

The line read "L1 (HBM: 112 GB)" -- the KV pool -- above an "L1 HBM used
271.0 GB / 344 GB" tile, with nothing saying the first was part of the
second.  The line is labelled "Inference Cache Tier (KV Pool)" and shows each
tier's KV pool; the tile shows total usage and its breakdown, the same KV
pool included.
"""
import pathlib
import re
import sys

import validate_report as vr
from amoprof.report.combined import build_executive_summary_html

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402

SPLIT = (r"Total usage ([\d,.]+) GB = model weights ([\d,.]+) GB \+ KV pool ([\d,.]+) GB "
         r"\+ activations / runtime ([\d,.]+) GB")


def _num(s):
    return float(s.replace(",", ""))


def _report(tmp_path):
    html = build_executive_summary_html(_mk(tmp_path / "r").parent, run_label="t")
    unesc = html.replace("&amp;", "&")
    tier = re.search(r"Inference Cache Tier \(KV Pool\)</b>: ([^<]+)", unesc).group(1)
    tile = next((v, n) for l, v, n in vr._tiles(html) if l.lower().startswith("l1 hbm used"))
    return html, tier, tile


def test_tier_line_shows_only_the_kv_pool(tmp_path):
    _html, tier, (val, note) = _report(tmp_path)
    m = re.search(r"Enabled · L1 \(HBM: ([\d,.]+) GB\) \+ L2 \(DRAM: ([\d,.]+) GB\)", tier)
    assert m, tier
    assert "total usage" not in tier.lower() and "weights" not in tier
    pool_tile = _num(re.search(SPLIT, note).group(3))
    assert abs(_num(m.group(1)) - pool_tile) < 1             # the tile's KV pool, rounded


def test_tile_breaks_total_usage_into_its_parts(tmp_path):
    _html, _tier, (val, note) = _report(tmp_path)
    m = re.search(SPLIT, note)
    assert m, note
    # The breakdown leads the note (after the "formula" badge text).
    assert re.sub(r"^formula\s+", "", note).startswith("Total usage"), note
    tot, wts, pool, other = (_num(x) for x in m.groups())
    assert abs(tot - _num(val.split(" GB")[0])) < 0.1        # the tile's own value
    assert abs(wts + pool + other - tot) < 0.2               # parts add up
    assert pool <= tot


def test_validator_passes_the_report_and_catches_a_mismatch(tmp_path):
    html, _tier, _tile = _report(tmp_path)
    names = lambda h: {f.split(" — ")[0] for f in vr.validate_html(h, "t").failures}  # noqa: E731
    checks = ("TILES L1 KV pool in the cache tier fits inside L1 HBM used",
              "TILES cache-tier L1 KV pool equals the HBM tile's KV pool",
              "TILES L1 HBM tile's usage parts add up to its total")
    assert not names(html) & set(checks)
    bad = re.sub(r"(Enabled · L1 \(HBM: )[\d,.]+( GB\))", r"\g<1>9,999\g<2>", html, count=1)
    bad = re.sub(r"(activations / runtime )[\d,.]+( GB)", r"\g<1>5,000.0\g<2>", bad, count=1)
    assert set(checks) <= names(bad)

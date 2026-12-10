"""Output-throughput notes describe the filter the value is computed with.

"Output throughput mean / p50" read 2,415.4 / 2,430.4 tok/s under a note
saying "over samples with sglang_num_running_reqs > 0".  The value is the
mean / median over samples with sglang_gen_throughput > 0 (72 samples); the
num_running_reqs filter keeps 10 more -- requests running, nothing generated
-- and gives 2,120.9 / 2,093.3.
"""
import csv
import html as _html
import pathlib
import re
import statistics
import sys

import pytest

from amoprof.report.common_kpis import compute_common_kpis
from amoprof.report.metric_formulas import formula_for

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402

# gen_throughput, num_running_reqs per sample: three running-but-idle samples.
SAMPLES = [(0, 0), (2400, 3), (2500, 4), (0, 2), (2300, 3), (0, 4), (2450, 2), (0, 1),
           (2600, 5), (2350, 3), (0, 0), (2420, 2)]
ACTIVE = [g for g, _ in SAMPLES if g > 0]
RUNNING = [g for g, r in SAMPLES if r > 0]


def _add_throughput(raw):
    p = raw / "sglang_timeseries.csv"
    rows = list(csv.DictReader(p.open()))
    for i, r in enumerate(rows):
        g, n = SAMPLES[i % len(SAMPLES)]
        r["sglang_gen_throughput"] = str(g)
        r["sglang_num_running_reqs"] = str(n)
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return raw


def test_notes_name_the_generation_active_filter():
    for lab in ("throughput mean", "throughput p50"):
        txt = formula_for(lab)
        assert "sglang_gen_throughput > 0" in txt and "num_running_reqs" not in txt, txt


def test_value_is_the_generation_active_mean(tmp_path):
    raw = _add_throughput(_mk(tmp_path / "r", backend="mooncake"))
    rows = list(csv.DictReader((raw / "sglang_timeseries.csv").open()))
    act = [float(r["sglang_gen_throughput"]) for r in rows if float(r["sglang_gen_throughput"]) > 0]
    run = [float(r["sglang_gen_throughput"]) for r in rows if float(r["sglang_num_running_reqs"]) > 0]
    k = compute_common_kpis(raw)
    assert k["throughput_mean"] == pytest.approx(statistics.mean(act))
    assert k["throughput_p50"] == pytest.approx(statistics.median(act))
    assert statistics.mean(run) != pytest.approx(statistics.mean(act))   # the filters do differ


def test_rendered_tiles_show_the_same_filter():
    # The tiles' note is the registry formula, written in by the shared-KPI
    # rewrite (the screenshot's wording); the End Report cards' own notes say
    # the same.
    from amoprof.report.amoprof import kv_card
    from amoprof.report.common_kpis import _replace_kpi_value_by_label
    for lab, key in (("Output throughput mean", "throughput_mean"),
                     ("Output throughput p50", "throughput_p50")):
        tile = _replace_kpi_value_by_label(kv_card(lab, "1", "tok/s", sub="x"),
                                           [lab], key, 2415.4, {key: 2415.4})
        txt = _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", tile)))
        assert "2415.4" in txt
        assert "sglang_gen_throughput > 0" in txt and "num_running_reqs" not in txt, txt
    src = pathlib.Path(__file__).resolve().parents[1] / "amoprof" / "report" / "amoprof.py"
    body = src.read_text(encoding="utf-8")
    assert "mean of sglang_gen_throughput over samples > 0 (generation-active)" in body
    assert "median of sglang_gen_throughput over samples > 0 (generation-active)" in body

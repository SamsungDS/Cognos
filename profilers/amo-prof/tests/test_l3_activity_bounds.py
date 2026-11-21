"""L3 activity never reports KV movement it cannot have done.

A TP=8 run's finding read "Backed up to L3: 222,246,912 tokens = 735.7% of
the KV generated" and "prefetched ... 201.2% of the reused prompt tokens".
Divided by 8 both are plausible (92% write-through, 25% of reuse): the eight
per-rank counters, each counting the same tokens, had been added up.
"""
import csv
import pathlib
import re
import sys

from amoprof.report.metric_kernels import rank_combine_rule, window_counter_delta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import COMPUTE, DECODE, _mk  # noqa: E402

TP = 8


def test_ranks_of_one_dp_rank_are_counted_once_even_when_they_drift():
    drift = [1_000_000, 1_000_000, 960_000, 1_000_000]       # one rank missed a scrape
    assert rank_combine_rule(drift)["rule"] == "sum"          # topology unknown: data decides
    r = rank_combine_rule(drift, replicas=True)
    assert r["rule"] == "max" and "drifted 4.0%" in r["reason"]


def test_csv_label_sets_naming_dp_rank_are_replicas():
    cols = [f"sglang_backuped_tokens_total[dp_rank=0,tp_rank={k}]" for k in range(TP)]
    rows = []
    for i in range(10):
        r = {"time_sec": str(i * 15.0)}
        for k, c in enumerate(cols):
            # rank 7 is missing from the first scrapes: its window delta is 1/3 lower
            r[c] = str(i * 100_000) if (k != 7 or i >= 3) else ""
        rows.append(r)
    assert window_counter_delta(rows, ["backuped_tokens_total"]) == 900_000


def _raw_summed(tmp_path):
    """The fixture run with backup and prefetch counters 8x what they moved."""
    raw = _mk(tmp_path / "r", backend="mooncake")
    p = raw / "sglang_timeseries.csv"
    rows = list(csv.DictReader(p.open()))
    n = len(rows)
    for i, r in enumerate(rows):
        f = i / (n - 1)
        r["sglang_backuped_tokens_total"] = str(int(0.9 * (COMPUTE + DECODE) * TP * f))
    with p.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return raw


def _finding(html):
    i = html.find("ACTIVITY ·")
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html[i:i + 6000]))


def test_finding_flags_a_counter_past_its_physical_bound(tmp_path):
    from amoprof.report.combined import build_executive_summary_html
    import validate_report
    html = build_executive_summary_html(_raw_summed(tmp_path).parent, run_label="t")
    txt = _finding(html)
    assert "of the KV generated" not in txt.split("prefetched")[0]
    assert "more than the" in txt and "which the counter cannot reach" in txt
    assert f"close to TP={TP}" in txt
    assert "counted once it would be" in txt and "= 90.0%" in txt
    res = validate_report.validate_html(html, "t")
    assert not [f for f in res.failures if "L3 activity" in f]


def test_a_plausible_counter_is_still_reported_as_a_ratio(tmp_path):
    from amoprof.report.combined import build_executive_summary_html
    html = build_executive_summary_html(_mk(tmp_path / "ok", backend="mooncake").parent, run_label="t")
    txt = _finding(html)
    assert re.search(r"Backed up to [^:]+: [\d,]+ tokens = [\d.]+% of the KV generated", txt)
    assert "cannot reach" not in txt

"""End Report request percentiles are per-request, from the histogram.

The "Request E2E Latency Percentiles" chart read p50 / p90 / p99 = 0.43 /
0.48 / 0.55 s where Grafana's histogram_quantile showed p90 >= 0.695 s and
p99 >= 0.935 s.  The End Report computed each sampling interval's MEAN latency
(Δsum ÷ Δcount) and took quantiles of those means -- a far narrower spread
than requests have -- and wrote them over the histogram percentiles it had
already read.  With a server restart in the window and a counter split by
is_streaming, the same path printed E2E p99 8,571 s and 28,547,856 input
tokens per request.
"""
import csv
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402

HIST = {"server_e2e_p50_ms": 198.6, "server_e2e_p90_ms": 547.2, "server_e2e_p99_ms": 1006.0,
        "prompt_tokens_p50": 11313.7, "prompt_tokens_p90": 12364.7, "prompt_tokens_p99": 25756.7,
        "output_tokens_p50": 50.0, "output_tokens_p90": 90.0, "output_tokens_p99": 99.0}


def _metrics(raw):
    from amoprof.report.amoprof import extract_metrics, load_raw_dir
    return extract_metrics(load_raw_dir(raw))


def _with_summary(raw, extra):
    p = raw / "sglang_summary.json"
    s = json.loads(p.read_text()) if p.exists() else {}
    s.update(extra)
    p.write_text(json.dumps(s))
    return raw


def _split_and_reset(raw):
    """prompt/generation split by is_streaming (one flat), a request counter,
    and a restart
    halfway: every counter drops back to near zero and climbs again."""
    p = raw / "sglang_timeseries.csv"
    rows = list(csv.DictReader(p.open()))
    for r in rows:
        r["sglang_num_requests_total"] = r["sglang_e2e_request_latency_seconds_count"]
    cols = list(rows[0])
    out_cols = []
    for c in cols:
        if c in ("sglang_prompt_tokens_total", "sglang_generation_tokens_total",
                 "sglang_num_requests_total"):
            out_cols += [f"{c}[is_streaming=false]", f"{c}[is_streaming=true]"]
        else:
            out_cols.append(c)
    half = len(rows) // 2
    out = []
    for i, r in enumerate(rows):
        new = {}
        for c in cols:
            v = r[c]
            if c != "time_sec" and i >= half:
                try:
                    v = str(float(v) - float(rows[half - 1][c]) * 0.98)   # restart
                except ValueError:
                    pass
            if c in ("sglang_prompt_tokens_total", "sglang_generation_tokens_total",
                 "sglang_num_requests_total"):
                new[f"{c}[is_streaming=false]"] = "6"
                new[f"{c}[is_streaming=true]"] = v
            else:
                new[c] = v
        out.append(new)
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=out_cols)
        w.writeheader()
        w.writerows(out)
    return raw


def test_histogram_percentiles_are_kept(tmp_path):
    raw = _with_summary(_mk(tmp_path / "r", with_cumulative=True), HIST)
    m = _metrics(raw)
    assert (m.sess_e2e_p50_s, m.sess_e2e_p90_s, m.sess_e2e_p99_s) == pytest.approx((0.1986, 0.5472, 1.006))
    assert (m.sess_input_tok_p50, m.sess_input_tok_p90, m.sess_input_tok_p99) == pytest.approx(
        (11313.7, 12364.7, 25756.7))
    assert (m.sess_output_tok_p50, m.sess_output_tok_p90, m.sess_output_tok_p99) == pytest.approx(
        (50.0, 90.0, 99.0))


def test_split_counters_and_a_restart_give_sane_per_request_means(tmp_path):
    raw = _split_and_reset(_with_summary(_mk(tmp_path / "s", with_cumulative=True), HIST))
    m = _metrics(raw)
    # Percentiles still the histogram's ...
    assert m.sess_e2e_p99_s == pytest.approx(1.006)
    assert m.sess_input_tok_p99 == pytest.approx(25756.7)
    # ... and the interval-derived means are per-request, not one label
    # set's sum over another's count.  The fixture moves 90M prompt tokens
    # over 1,000 requests: 90,000 per request, with or without the restart.
    assert m.sess_input_tok_mean == pytest.approx(90_000, rel=0.05)
    assert m.sess_e2e_mean_s < 100
    # The request count reads every is_streaming series: the flat =false one
    # alone once made a ~1,000-request window "1 request".  Across the restart
    # the counter is counted from zero again, as Prometheus increase() does.
    assert 900 <= m.sess_total_requests <= 1100
    # And the token histogram's percentiles survive the totals-based mean.
    assert (m.sess_input_tok_p50, m.sess_output_tok_p99) == pytest.approx((11313.7, 99.0))


def test_without_a_histogram_the_interval_stats_still_fill_in(tmp_path):
    m = _metrics(_mk(tmp_path / "n", with_cumulative=True))
    assert m.sess_e2e_p50_s > 0 and m.sess_e2e_p99_s >= m.sess_e2e_p50_s

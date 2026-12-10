"""Token_Reuse_Density is one value, from one definition, in every tab.

One run printed 256,407 reused tokens/GB in the Executive L3.5 finding and
439,552 in the End Report.  Two things differed: the KV bytes per token
(12 KB vs a mis-multiplied 7 KB) and the computed prompt tokens (Δprompt −
Δcached, counted at request completion, vs Δrealtime{prefill_compute},
counted as prefill runs, which is also the numerator's family).  The
definition is now the realtime family everywhere.
"""
import json
import pathlib
import re
import sys

import pytest

from amoprof.report.metric_kernels import token_reuse_inputs

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import CACHED, COMPUTE, DECODE, _mk  # noqa: E402

QWEN_CFG = {"num_hidden_layers": 24, "num_key_value_heads": 2, "num_attention_heads": 14,
            "hidden_size": 896, "head_dim": 64, "torch_dtype": "bfloat16",
            "model_type": "qwen2", "sliding_window": 32768, "max_window_layers": 21,
            "use_sliding_window": False}
KVB = 2 * 24 * 2 * 64 * 2            # 12,288 B


def test_inputs_come_from_the_realtime_family():
    rows = [{"time_sec": str(i * 15.0),
             "sglang_realtime_tokens_total[mode=prefill_cache]": str(i * 100),
             "sglang_realtime_tokens_total[mode=prefill_compute]": str(i * 10),
             "sglang_prompt_tokens_total": str(i * 200),          # not used
             "sglang_generation_tokens_total": str(i * 5)} for i in range(5)]
    r = token_reuse_inputs(rows)
    assert (r["reused"], r["computed"], r["output"]) == (400, 40, 20) and r["present"]


def _raw(tmp_path):
    # with_cumulative: prompt/generation counters exist and disagree with the
    # realtime ones, as on the real run.
    raw = _mk(tmp_path / "r", backend="mooncake", with_cumulative=True)
    sd = json.loads((raw / "setup_details.json").read_text())
    sd["Model"] = "Qwen/Qwen2.5-0.5B-Instruct"
    sd["TP size"] = 1
    (raw / "setup_details.json").write_text(json.dumps(sd))
    (raw / "model_config.json").write_text(json.dumps(QWEN_CFG))
    return raw


def test_every_tab_prints_the_same_density(tmp_path):
    from amoprof.report.amoprof import extract_metrics, load_raw_dir
    from amoprof.report.combined import build_executive_summary_html
    import validate_report
    raw = _raw(tmp_path)
    m = extract_metrics(load_raw_dir(raw))
    assert m.kv_bytes_per_token == KVB                    # use_sliding_window: false
    want = CACHED / ((COMPUTE + DECODE) * KVB / 1e9)
    assert m.token_reuse_density == pytest.approx(want, rel=1e-3)

    html = build_executive_summary_html(raw.parent, run_label="t")
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
    shown = {float(x.replace(",", "")) for x in
             re.findall(r"Token_Reuse_Density:?\s+([\d,]{2,})", txt)}
    assert shown and all(v == pytest.approx(m.token_reuse_density, rel=1e-3) for v in shown), shown
    # The KV-generated tile and the finding count computed prompt the same way.
    assert f"{COMPUTE:,} computed prompt (Δrealtime_tokens_total{{mode=prefill_compute}})" in txt
    assert f"KV generated in the run = {COMPUTE:,} computed prompt" in txt
    res = validate_report.validate_html(html, "t")
    assert not [f for f in res.failures if "Token_Reuse_Density" in f]


def test_validator_catches_two_values():
    import validate_report
    body = ("<p>Token_Reuse_Density: 256,407 reused tokens per GB</p>"
            "<p>Token_Reuse_Density 439,552 reused tokens per GB</p>")
    res = validate_report.validate_html(body * 10, "t")
    assert any("Token_Reuse_Density is one value" in f for f in res.failures)

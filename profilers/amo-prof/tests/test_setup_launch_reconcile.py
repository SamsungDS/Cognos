"""The setup table follows the launch command the server ran.

A setup file shipped with "default" placeholders and a stale
"HiCache page size: 1 token/page" beside a launch command carrying
--reasoning-parser gemma4 --tool-call-parser gemma4 --chunked-prefill-size 8192
--page-size 64.  The table printed the placeholders, contradicted its own
"Page size: 64" row, and the KV-block section used a fixed 16-token block.
"""
import json
import pathlib
import re
import sys

from amoprof.report.common_kpis import (
    SETUP_CONFLICT_KEY, _amoprof_augment_setup_from_launch, setup_display_value)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

LAUNCH = ("python3 -m sglang.launch_server --model google/gemma-4-31b-it --tensor-parallel-size 8 "
          "--reasoning-parser gemma4 --tool-call-parser gemma4 --enable-hierarchical-cache "
          "--hicache-ratio 2 --hicache-storage-backend mooncake --page-size 64 "
          "--chunked-prefill-size 8192 --max-prefill-tokens 8192")

SETUP = {
    "Launch command": LAUNCH,
    "Reasoning parser": "default", "Tool call parser": "default",
    "Chunked prefill size": "default", "Max running requests": "default",
    "Page size": "64", "HiCache page size": "1 token/page (live page_size)",
    "HiCache size": "L2 DRAM 392,307 tokens (ratio 2.0, page_size 1; L1 196,153)",
}


def test_launch_flags_replace_placeholders():
    out = _amoprof_augment_setup_from_launch(SETUP)
    assert out["Reasoning parser"] == "gemma4"
    assert out["Tool call parser"] == "gemma4"
    assert out["Chunked prefill size"] == "8192"
    assert out["Max prefill tokens"] == "8192"
    # Not in the launch command: SGLang chooses it, and the row says so.
    assert out["Max running requests"] == "default"


def test_a_contradicting_value_is_replaced_and_both_are_shown():
    out = _amoprof_augment_setup_from_launch(SETUP)
    assert out["HiCache page size"] == "64"
    c = out[SETUP_CONFLICT_KEY]
    assert "HiCache page size: launch command --page-size 64" in c
    assert "1 token/page (live page_size)" in c
    assert "assumes page_size 1, launch command --page-size 64" in c
    assert not re.search(r"(^|; )Page size:", c)                     # 64 == 64


def test_live_server_info_disagreeing_with_the_launch_command_is_flagged():
    s = dict(SETUP, **{"SGLang server_info raw": {"page_size": 1, "chunked_prefill_size": 8192}})
    c = _amoprof_augment_setup_from_launch(s)[SETUP_CONFLICT_KEY]
    assert "live server_info page_size = 1" in c
    assert "chunked_prefill_size" not in c


def test_reference_profile_command_never_overrides():
    s = {"Reference launch command": "python -m sglang.launch_server --tp-size 8 "
                                     "--reasoning-parser deepseek-r1 --hicache-size 50",
         "TP size": "4", "Reasoning parser": ""}
    out = _amoprof_augment_setup_from_launch(s)
    assert out["TP size"] == "4"
    assert out["Reasoning parser"] == "deepseek-r1"       # a blank may be filled
    assert SETUP_CONFLICT_KEY not in out


def test_launch_value_clears_a_defaulted_mark():
    s = dict(SETUP, **{"HiCache storage backend": "file",
                       "Defaulted fields": "HiCache storage backend, Attention backend",
                       "Attention backend": "triton"})
    out = _amoprof_augment_setup_from_launch(s)
    assert out["HiCache storage backend"] == "mooncake"
    assert out["Defaulted fields"] == "Attention backend"
    assert "says “file”" not in out.get(SETUP_CONFLICT_KEY, "")    # a default is not a statement
    assert setup_display_value(out, "Attention backend", "triton").startswith("triton (defaulted")
    assert setup_display_value(out, "Reasoning parser", "gemma4") == "gemma4"


def test_reconcile_is_idempotent():
    once = _amoprof_augment_setup_from_launch(SETUP)
    assert _amoprof_augment_setup_from_launch(once) == once


def _raw(tmp_path):
    from test_l35_report_consistency import _mk
    raw = _mk(tmp_path / "r", backend="mooncake")
    sd = json.loads(raw.joinpath("setup_details.json").read_text())
    sd.update({k: v for k, v in SETUP.items() if k != "Launch command"})
    sd["Launch command"] = LAUNCH
    raw.joinpath("setup_details.json").write_text(json.dumps(sd))
    return raw


def test_kv_block_is_the_page_size(tmp_path):
    from amoprof.report.amoprof import extract_metrics, load_raw_dir
    m = extract_metrics(load_raw_dir(_raw(tmp_path)))
    assert m.kvb_block_size_tokens == 64
    assert "page-size" in m.kvb_block_size_source
    assert m.setup_details["Chunked prefill size"] == "8192"


def test_executive_setup_rows(tmp_path):
    from amoprof.report.combined import build_executive_summary_html
    html = build_executive_summary_html(_raw(tmp_path).parent, run_label="t")

    def row(k):
        m = re.search(r'td-key">' + re.escape(k) + r"</td>\s*<td>([^<]*)<", html)
        return m.group(1) if m else None
    assert row("Reasoning parser") == "gemma4"
    assert row("Chunked prefill size") == "8192"
    assert row("HiCache page size") == "64"
    assert "launch command --page-size 64" in (row("⚠ Setup sources disagree") or "")


def test_every_tab_checks_the_launch_command_against_live_server_info(tmp_path):
    from amoprof.report.combined import build_executive_summary_html
    from amoprof.report.interactive import build_report
    raw = _raw(tmp_path)
    sd = json.loads(raw.joinpath("setup_details.json").read_text())
    sd["SGLang server_info raw"] = {"page_size": 64, "hicache_write_policy": "write_back"}
    sd["Launch command"] = LAUNCH + " --hicache-write-policy write_through"
    raw.joinpath("setup_details.json").write_text(json.dumps(sd))
    pages = {"executive": build_executive_summary_html(raw.parent, run_label="t"),
             "interactive": pathlib.Path(build_report(raw, tmp_path / "i.html", run_label="t"))
             .read_text(encoding="utf-8")}
    for tab, page in pages.items():
        assert "live server_info hicache_write_policy = write_back" in page, tab

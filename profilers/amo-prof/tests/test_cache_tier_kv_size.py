"""The Inference Cache Tier line sizes KV pools from the model's real KV size.

Qwen2.5-0.5B-Instruct, TP=1, no --model-path: the model matched no table
entry, the report assumed a nominal 335 KB/token (the model's is 12 KB), and
the header read "L1 (HBM: 909 GB) + L2 (DRAM: 1,091 GB)" on one 40 GB A100.
With --model-path the same run read 33 GB / 40 GB.
"""
import argparse
import json
import pathlib
import re
import sys

import pytest

from amoprof import cli
from amoprof.report.metric_kernels import resolve_kv_bytes_per_token

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402

QWEN = "Qwen/Qwen2.5-0.5B-Instruct"
QWEN_CFG = {"num_hidden_layers": 24, "num_key_value_heads": 2, "num_attention_heads": 14,
            "hidden_size": 896, "torch_dtype": "bfloat16", "model_type": "qwen2",
            "_name_or_path": QWEN}
POOL, HOST = 196_153, 392_307          # the fixture's max_total / hicache_host_total tokens


def test_qwen25_small_models_are_in_the_architecture_table():
    r = resolve_kv_bytes_per_token(QWEN, "bf16")
    assert r["exact"] and r["bytes"] == 2 * 24 * 2 * 64 * 2       # 12,288 B
    assert resolve_kv_bytes_per_token("Qwen/Qwen2.5-7B-Instruct", "bf16")["bytes"] == 2 * 28 * 4 * 128 * 2
    assert resolve_kv_bytes_per_token("Qwen/Qwen2.5-72B-Instruct", "bf16")["bytes"] == 2 * 80 * 8 * 128 * 2


def _hf_cache(tmp_path, monkeypatch):
    snap = tmp_path / "hub" / "models--Qwen--Qwen2.5-0.5B-Instruct" / "snapshots" / "abc123"
    snap.mkdir(parents=True)
    (snap / "config.json").write_text(json.dumps(QWEN_CFG))
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))
    return snap


def test_served_model_config_is_taken_from_the_local_hf_cache(tmp_path, monkeypatch):
    snap = _hf_cache(tmp_path, monkeypatch)
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "setup_details.json").write_text(json.dumps({"Model": QWEN}))
    cfg = cli._write_model_config(raw, argparse.Namespace(model_path=""))
    assert cfg["num_hidden_layers"] == 24 and cfg["head_dim"] == 64
    saved = json.loads((raw / "model_config.json").read_text())
    assert saved["_amoprof_source"] == str(snap / "config.json")
    assert "local HuggingFace cache" in saved["_amoprof_model_name_source"]


def test_an_existing_model_config_is_not_replaced(tmp_path, monkeypatch):
    _hf_cache(tmp_path, monkeypatch)
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "setup_details.json").write_text(json.dumps({"Model": QWEN}))
    (raw / "model_config.json").write_text(json.dumps({"num_hidden_layers": 99}))
    assert cli._write_model_config(raw, argparse.Namespace(model_path="")) == {}
    assert json.loads((raw / "model_config.json").read_text())["num_hidden_layers"] == 99


def test_a_name_is_never_read_as_a_path(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "empty"))
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "setup_details.json").write_text(json.dumps({"Model": "/etc/passwd"}))
    assert cli._write_model_config(raw, argparse.Namespace(model_path="")) == {}
    assert not (raw / "model_config.json").exists()


def _run(tmp_path, model, keep_config):
    raw = _mk(tmp_path / model.replace("/", "_"), backend="mooncake")
    sd = json.loads((raw / "setup_details.json").read_text())
    sd["Model"] = model
    (raw / "setup_details.json").write_text(json.dumps(sd))
    if not keep_config:
        (raw / "model_config.json").unlink()
    from amoprof.report.combined import build_executive_summary_html
    html = build_executive_summary_html(raw.parent, run_label="t")
    m = re.search(r"Inference Cache Tier(?: \(KV Pool\))?</b>:\s*([^<]+)", html)
    return m.group(1).strip()


def test_tier_line_uses_the_real_kv_size(tmp_path):
    line = _run(tmp_path, QWEN, keep_config=False)          # resolved by the table
    l1 = float(re.search(r"L1 \(HBM: ([\d.,]+) GB\)", line).group(1))
    l2 = float(re.search(r"L2 \(DRAM: ([\d.,]+) GB\)", line).group(1))
    assert l1 == pytest.approx(POOL * 12_288 / 1e9, abs=0.06)
    assert l2 == pytest.approx(HOST * 12_288 / 1e9, abs=0.06)


def test_tier_line_gives_tokens_when_the_kv_size_is_a_guess(tmp_path):
    line = _run(tmp_path, "acme/mystery-model", keep_config=False)
    assert "L1 (HBM: 196,153 tokens)" in line
    assert "L2 (DRAM: 392,307 tokens)" in line
    assert "KV bytes/token is not known" in line and "--model-path" in line
    assert not re.search(r"L[12] \([A-Z]+: [\d.,]+ GB\)", line)

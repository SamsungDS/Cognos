"""The report describes the analysed server, not another one on the same Prometheus.

A Qwen TP=1 run on testhost202 (analyze --prom-instance testhost202.domain.com:30000
--setup-details-override) was reported with testhost201's gemma model path and host,
"8x A100" in the End Report title, and TP=8 taken from the live SGLang on
the machine doing the analysis.
"""
import argparse
import json
import subprocess

from amoprof import cli
from amoprof.report import amoprof as A

SEL = '{job="sglang", instance="testhost202.domain.com:30000"}'
TESTHOST201 = {"model_name": "google/gemma-4-31b-it", "instance": "testhost201.domain.com:30000",
        "tp_rank": "7", "engine_type": "unified"}
TESTHOST202 = {"model_name": "Qwen/Qwen2.5-0.5B-Instruct", "instance": "testhost202.domain.com:30000",
        "tp_rank": "0", "engine_type": "unified"}


class _Resp:
    def __init__(self, rows):
        self._rows = rows

    def raise_for_status(self):
        pass

    def json(self):
        return {"status": "success", "data": {"result": [{"metric": r} for r in self._rows]}}


def _fake_prom(monkeypatch, seen):
    import requests

    def get(url, params=None, timeout=0):
        q = params["query"]
        seen.append(q)
        if "cache_config_info" in q:
            return _Resp([])
        # Unscoped, testhost201 answers first -- what produced the wrong report.
        return _Resp([TESTHOST202] if "testhost202" in q else [TESTHOST201, TESTHOST202])
    monkeypatch.setattr(requests, "get", get)


def test_label_identity_is_scoped_to_the_selector(monkeypatch):
    seen = []
    _fake_prom(monkeypatch, seen)
    info = A._prom_extract_server_info("http://prom:9090", 0, 600, selector=SEL)
    assert info["Model path"] == "Qwen/Qwen2.5-0.5B-Instruct"
    assert info["Host"] == "testhost202.domain.com"
    assert info["TP size"] == "1"                       # testhost201's tp_rank=7 not counted
    assert all(q.endswith(SEL) for q in seen)


def test_live_server_info_is_asked_of_the_analysed_host(monkeypatch):
    import urllib.request
    asked = []

    def urlopen(req, timeout=0):
        asked.append(req.full_url if hasattr(req, "full_url") else req)
        raise OSError("unreachable")
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    args = argparse.Namespace(server_info_url="", sglang_host="", sglang_port=None,
                              prom_instance="testhost202.domain.com:30000")
    cli._fetch_sglang_server_info(args)
    assert asked and asked[0].startswith("http://testhost202.domain.com:30000/")
    assert not any("127.0.0.1" in u for u in asked)


def test_override_tp_decides_gpus_in_use(tmp_path, monkeypatch):
    smi = "\n".join(f"{i}, NVIDIA A100-SXM4-40GB, GPU-{i}, 40960, Default, 4, 16, 1410"
                    for i in range(8))
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: smi.encode())
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "server_info.json").write_text(json.dumps({"tp_size": 8}))   # the wrong live server
    setup = tmp_path / "setup.json"
    setup.write_text(json.dumps({"TP size": 1, "DP size": 1}))
    args = argparse.Namespace(setup_details=str(setup), setup_details_override=True, tp_size=0)
    cfg = cli._write_gpu_config(raw, args)
    assert cfg["gpus_in_use"] == 1 and cfg["tp_size"] == 1
    # Without the override, server_info still wins, as before.
    args.setup_details_override = False
    assert cli._write_gpu_config(raw, args)["gpus_in_use"] == 8


def test_title_counts_gpus_in_use_and_names_the_model(tmp_path):
    (tmp_path / "gpu_config.json").write_text(json.dumps({"gpu_name": "NVIDIA H100 80GB HBM3"}))
    m = A.Metrics()
    m.gpu_count = 8
    m.setup_details = {"TP size": "1", "DP size": "1"}
    m._amoprof_raw_dir = str(tmp_path)
    assert A._title_gpus(m) == "1&times; H100"
    m.setup_details = {}
    assert A._title_gpus(m) == "8&times; H100"           # no TP: the host's devices


def test_report_is_named_after_the_analysed_host(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "gpu_config.json").write_text(json.dumps({"hostname": "testhost201"}))
    (raw / "sglang_summary.json").write_text(json.dumps(
        {"prometheus_server_info": {"Host": "testhost202.domain.com"}}))
    assert "testhost202" in cli.report_filename(raw, "combined")

"""collect / analyze warn at start about parameters left to a default.

A report was produced without --output-dir or --model-path and nobody knew
until reading it.  Nothing becomes mandatory; the run says so up front.
"""
from amoprof import cli


def _warnings(argv, raw_dir=None, monkeypatch=None):
    if monkeypatch is not None:
        monkeypatch.delenv("AMOPROF_MODEL_PATH", raising=False)
    args = cli._build_parser().parse_args(argv)
    args._given_opts = {t.split("=", 1)[0] for t in argv if t.startswith("--")}
    return cli._warn_missing_params(args, argv[0], raw_dir)


def test_collect_without_output_dir_or_model_path(monkeypatch):
    msgs = _warnings(["collect", "--duration-s", "1"], monkeypatch=monkeypatch)
    assert any(m.startswith("no --output-dir") and "amoprof_results" in m for m in msgs)
    assert any(m.startswith("no --model-path") and "estimated" in m for m in msgs)


def test_collect_with_both_is_silent(tmp_path, monkeypatch):
    assert _warnings(["collect", "--output-dir", str(tmp_path), "--model-path",
                      str(tmp_path / "config.json")], monkeypatch=monkeypatch) == []


def test_analyze_prometheus_defaults_are_named(monkeypatch):
    msgs = _warnings(["analyze", "--prometheus", "http://prom:9090"], monkeypatch=monkeypatch)
    text = " | ".join(msgs)
    assert "no --output-dir" in text and "no --model-path" in text
    assert "amoprof_model_config_* metrics" in text
    assert "no --start/--end: the last hour" in text
    assert "no --prom-instance" in text


def test_analyze_run_dir_with_its_model_config_needs_no_model_path(tmp_path, monkeypatch):
    raw = tmp_path / "run" / "raw"
    raw.mkdir(parents=True)
    (raw / "model_config.json").write_text("{}")
    msgs = _warnings(["analyze", "--run-dir", str(tmp_path / "run"),
                      "--output-dir", str(tmp_path / "out")], raw_dir=raw, monkeypatch=monkeypatch)
    assert msgs == []


def test_env_model_path_counts_as_given(tmp_path, monkeypatch):
    monkeypatch.setenv("AMOPROF_MODEL_PATH", str(tmp_path / "config.json"))
    args = cli._build_parser().parse_args(["collect", "--output-dir", str(tmp_path)])
    args._given_opts = {"--output-dir"}
    assert cli._warn_missing_params(args, "collect") == []


def test_warnings_do_not_stop_the_command(tmp_path, monkeypatch, caplog):
    # analyze --run-dir with nothing to analyse fails later for its own reason,
    # not because a parameter was missing.
    monkeypatch.delenv("AMOPROF_MODEL_PATH", raising=False)
    (tmp_path / "run" / "raw").mkdir(parents=True)
    cli.main(["analyze", "--run-dir", str(tmp_path / "run")])
    assert "Parameter not provided — no --output-dir" in caplog.text

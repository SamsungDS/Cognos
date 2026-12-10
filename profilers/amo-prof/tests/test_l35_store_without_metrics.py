"""L3.5 tiles on a store that publishes no accounting say so, by name.

A cama_v2 AI Memory Node runs amoprof's own service, which exports host
metrics (CPU, DRAM, network) and nothing from the store.  The Executive
"L3.5 memory used — raw" and "L3.5 KV utilization" tiles told the reader to
check that Mooncake's master exporter was scraped, and that mooncake_* /
master_* metrics were absent -- advice about an exporter this backend does not
have.  No value is invented: the tiles still show none, and say why.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402


def _tile(html, label):
    i = html.find(label)
    assert i >= 0, label
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html[i:i + 1600]))


def _exec(tmp_path, backend, store_accounting=True):
    from amoprof.report.combined import build_executive_summary_html
    raw = _mk(tmp_path / backend, backend=backend)
    if not store_accounting:
        # A cama_v2 node: host metrics (l35_storage_timeseries.csv) but no
        # store-side used / capacity bytes.
        (raw / "l35_store_capacity.csv").unlink()
    return build_executive_summary_html(raw.parent, run_label="t")


def test_cama_v2_tiles_name_the_backend_and_the_reason(tmp_path):
    html = _exec(tmp_path, "cama_v2", store_accounting=False)
    mem = _tile(html, "L3.5 memory used — raw")
    assert "not collected" in mem
    assert "cama_v2 exports no store metrics" in mem
    assert "master exporter was scraped" not in mem
    kv = _tile(html, "L3.5 KV utilization")
    assert "not reported by cama_v2" in kv
    assert "cama_v2 publishes no KV occupancy" in kv
    assert "mooncake_*" not in kv
    assert not re.search(r"L3\.5 KV utilization \S* ?[\d.]+ %", kv)     # no number invented


def test_mooncake_keeps_its_exporter_guidance(tmp_path):
    html = _exec(tmp_path, "mooncake")
    mem = _tile(html, "L3.5 memory used — raw")
    assert "exports no store metrics" not in mem
    kv = _tile(html, "L3.5 KV utilization")
    assert "not reported by" not in kv


def test_measured_store_bytes_are_never_replaced_by_the_reason(tmp_path):
    # Whatever the backend is called, a store that did report keeps its numbers.
    html = _exec(tmp_path, "cama_v2", store_accounting=True)
    mem = _tile(html, "L3.5 memory used — raw")
    assert re.search(r"[\d.]+ / [\d,]+ GB", mem) and "exports no store metrics" not in mem
    assert "publishes no KV occupancy" not in _tile(html, "L3.5 KV utilization")

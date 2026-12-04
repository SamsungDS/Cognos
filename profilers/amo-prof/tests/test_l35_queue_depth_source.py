"""The L3.5 node storage queue depth tile reports the L3.5 node, or says it can't.

A Mooncake / cama_v2 run with no queue-depth counter from the memory node
showed "L3.5 node storage queue depth: 0.03 mean / 1 peak".  The figure was
the GPU node's own nvme1n1 avgqu_sz (no blktrace summary, so the device
fallback ran), the 0.5748 peak was rounded to "1", and the note said that
same avgqu_sz series "is not used here".
"""
import html as _html
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_l35_report_consistency import _mk  # noqa: E402

N = 20


def _gpu_node_nvme(raw, peak=0.5748):
    """The GPU node's local disk: avgqu_sz mean ~0.03, peak 0.5748."""
    vals = [0.0] * N
    vals[5] = peak
    vals[6] = 0.0548
    (raw / "nvme_driver_timeseries.csv").write_text(
        "time_sec,rd_bw_mbs,wr_bw_mbs,rd_iops,wr_iops,avgqu_sz,util_pct\n"
        + "\n".join(f"{i * 90.0},0.0,1.0,0,4,{vals[i]},0.5" for i in range(N)) + "\n")


def _node_without_queue_depth(raw):
    """The memory node exported only CPU / DRAM / network, as on the ticket's run."""
    (raw / "l35_storage_timeseries.csv").write_text(
        "time_sec,l35_cpu_util_pct,l35_dram_rd_gbs,l35_dram_wr_gbs,l35_net_rx_mbs\n"
        + "\n".join(f"{i * 90.0},2.5,0.1,0.1,5.0" for i in range(N)) + "\n")


def _tile(raw, label):
    from amoprof.report.combined import build_executive_summary_html
    txt = _html.unescape(re.sub(r"\s+", " ", re.sub(
        r"<[^>]+>", " ", build_executive_summary_html(raw.parent, run_label="t"))))
    i = txt.find(label)
    return txt[i:i + 700] if i >= 0 else ""


def test_l35_tile_uses_the_memory_nodes_queue_depth(tmp_path):
    raw = _mk(tmp_path / "node", backend="mooncake")       # l35_avgqu_sz 0.34, one 1.0
    _gpu_node_nvme(raw)
    t = _tile(raw, "L3.5 node storage queue depth")
    assert t and "l35_avgqu_sz" in t
    assert "0.575" not in t and "0.5748" not in t           # not the GPU node's disk


def test_l35_tile_says_not_collected_and_names_the_gpu_nodes_reading(tmp_path):
    raw = _mk(tmp_path / "none", backend="mooncake")
    _node_without_queue_depth(raw)
    _gpu_node_nvme(raw)
    t = _tile(raw, "L3.5 node storage queue depth")
    assert "L3.5 node storage queue depth not collected" in t
    assert "GPU node's own NVMe read" in t and "0.57 peak" in t
    assert "not the L3.5 tier" in t
    assert "is not used here" not in t


def test_local_l3_shows_the_local_disk_at_the_means_precision(tmp_path):
    raw = _mk(tmp_path / "local", backend="file")
    _gpu_node_nvme(raw)
    (raw / "l35_storage_timeseries.csv").unlink()           # no second node on a local run
    t = _tile(raw, "storage queue depth")
    assert re.search(r"0\.0\d mean / 0\.57 peak", t), t[:300]
    assert "is not used here" not in t                      # the fallback IS avgqu_sz

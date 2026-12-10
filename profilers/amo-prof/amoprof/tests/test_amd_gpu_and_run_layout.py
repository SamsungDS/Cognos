"""AMD GPU (amd-smi) collection paths and analyze's run/raw dir resolution.

amd-smi output is trimmed from an AMD Instinct MI210 (ROCm 7.2, amd-smi 26.2).
"""
from __future__ import annotations

import json
import subprocess

from amoprof import cli
from amoprof.collectors import gpu as gpu_mod

_METRIC = {"gpu_data": [{
    "gpu": 0,
    "usage": {"gfx_activity": {"value": 87, "unit": "%"}, "umc_activity": {"value": 41, "unit": "%"},
              "mm_activity": "N/A"},
    "power": {"socket_power": {"value": 286, "unit": "W"}, "gfx_voltage": "N/A"},
    "temperature": {"edge": {"value": 61, "unit": "C"}, "hotspot": {"value": 70, "unit": "C"}},
    "mem_usage": {"total_vram": {"value": 65520, "unit": "MB"}, "used_vram": {"value": 56169, "unit": "MB"}},
}]}
_STATIC = {"gpu_data": [{
    "gpu": 0,
    "asic": {"market_name": "AMD Instinct MI210", "num_compute_units": 104,
             "target_graphics_version": "gfx90a"},
    "vram": {"type": "HBM", "size": {"value": 65520, "unit": "MB"}},
    "bus": {"bdf": "0000:17:00.0", "max_pcie_width": 16, "pcie_interface_version": "Gen 4"},
}]}


def _fake_check_output(cmd, *a, **kw):
    if cmd[:2] == ["amd-smi", "metric"]:
        return json.dumps(_METRIC) if kw.get("text") else json.dumps(_METRIC).encode()
    if cmd[:2] == ["amd-smi", "static"]:
        return json.dumps(_STATIC).encode()
    raise FileNotFoundError(cmd[0])


def test_amd_smi_metric_maps_to_nvidia_keys(monkeypatch):
    monkeypatch.setattr(subprocess, "check_output", _fake_check_output)
    rows = gpu_mod._amd_smi_query()
    assert rows == [{"gpu_idx": 0, "gpu_util": 87.0, "mem_util": 41.0, "mem_used": 56169.0,
                     "mem_total": 65520.0, "power": 286.0, "temp_c": 61.0}]


def test_gpu_monitor_falls_back_to_amd_smi(monkeypatch):
    monkeypatch.setattr(subprocess, "check_output", _fake_check_output)
    mon = gpu_mod.GpuMonitor(interval_s=1.0)
    assert mon._has_gpu() and mon.backend == "amd-smi"


def test_gpu_config_from_amd_smi(monkeypatch, tmp_path):
    monkeypatch.setattr(subprocess, "check_output", _fake_check_output)
    cfg = cli._write_gpu_config(tmp_path)
    assert cfg["gpu_name"] == "AMD Instinct MI210"
    assert cfg["gpu_count"] == 1 and cfg["hbm_per_gpu_gb"] == round(65520 / 1024, 3)
    assert cfg["_amoprof_source"] == "amd-smi static"
    assert (tmp_path / "gpu_config.json").exists()


def test_dram_used_counts_shmem(monkeypatch):
    # /proc/meminfo from testhost116 with vLLM's 200 GiB /dev/shm KV offload tier.
    import builtins, io
    from amoprof.collectors.dram import DramMonitor
    meminfo = ("MemTotal:       523500268 kB\nMemFree:        197429792 kB\n"
               "MemAvailable:   295551936 kB\nBuffers:           12000 kB\n"
               "Cached:         306835676 kB\nShmem:          210010388 kB\n")
    real_open = builtins.open
    monkeypatch.setattr(builtins, "open", lambda p, *a, **k:
                        io.StringIO(meminfo) if p == "/proc/meminfo" else real_open(p, *a, **k))
    s = DramMonitor()._read_meminfo()
    kb = 1024 * 1024
    assert s["shmem_gb"] == round(210010388 / kb, 2)
    assert abs(s["used_gb"] - (523500268 - 197429792 - 12000 - (306835676 - 210010388)) / kb) < 0.01
    assert s["used_gb"] > s["shmem_gb"]


def test_run_dir_with_top_level_markers_resolves_to_raw(tmp_path):
    # collect writes setup_details.json / collection_output_manifest.json at the
    # top of the run dir as well as raw/; the run dir must not be taken as raw/.
    run = tmp_path / "run"
    (run / "raw").mkdir(parents=True)
    (run / "raw" / "sglang_timeseries.csv").write_text("time_sec\n")
    (run / "setup_details.json").write_text("{}")
    (run / "collection_output_manifest.json").write_text("{}")
    run_dir, raw_dir, kind = cli._resolve_run_and_raw_dir(run)
    assert (run_dir, raw_dir, kind) == (run.resolve(), (run / "raw").resolve(), "output-dir/raw")
    # Passing raw/ itself still works.
    assert cli._resolve_run_and_raw_dir(run / "raw")[1:] == ((run / "raw").resolve(), "raw-dir")

"""GpuMonitor — extracted from collectors.py into its own module.

Part of the amoprof.collectors package.  Registers itself via
@register_collector at import time (populates CollectorRegistry).
"""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import signal  # noqa: F401  (used by some collectors' subprocess handling)
import statistics
import subprocess
import threading
import time
import urllib.request  # noqa: F401  (needed by http-based collectors)
from dataclasses import dataclass  # noqa: F401
from datetime import datetime, timezone  # noqa: F401
from pathlib import Path

from ..base import (
    AIStackLayer,
    BaseCollector,
    CollectorSpec,
    register_collector,
)
from ._sudo import _sudo_cmd, _sudo_check_output, _sudo_popen, _sudo_run  # noqa: F401

log = logging.getLogger("amoprof.collectors.gpu")


def _amd_val(node, default: float = 0.0) -> float:
    """amd-smi JSON values are {"value": x, "unit": u} or "N/A"."""
    if isinstance(node, dict):
        node = node.get("value")
    try:
        return float(node)
    except (TypeError, ValueError):
        return default


def _amd_smi_query() -> list[dict]:
    """One amd-smi sample per GPU, in the same keys the nvidia-smi path uses.

    gpu_util is GFX activity and mem_util is UMC (memory controller) activity,
    the closest equivalents of nvidia-smi utilization.gpu / utilization.memory.
    """
    out = subprocess.check_output(
        ["amd-smi", "metric", "-u", "-m", "-p", "-t", "--json"],
        stderr=subprocess.DEVNULL, text=True, timeout=10)
    data = json.loads(out)
    gpus = data.get("gpu_data", []) if isinstance(data, dict) else data
    rows = []
    for g in gpus or []:
        usage = g.get("usage", {}) or {}
        mem = g.get("mem_usage", {}) or {}
        power = g.get("power", {}) or {}
        temp = g.get("temperature", {}) or {}
        rows.append({
            "gpu_idx":   int(g.get("gpu", len(rows))),
            "gpu_util":  _amd_val(usage.get("gfx_activity")),
            "mem_util":  _amd_val(usage.get("umc_activity")),
            "mem_used":  _amd_val(mem.get("used_vram")),
            "mem_total": _amd_val(mem.get("total_vram")),
            "power":     _amd_val(power.get("socket_power")),
            "temp_c":    _amd_val(temp.get("edge")) or _amd_val(temp.get("hotspot")),
        })
    return rows


@register_collector
class GpuMonitor(BaseCollector):
    SPEC = CollectorSpec(
        name='gpu',
        layer=AIStackLayer.A4_GPU_HBM,
        is_ssd_scoped=False,
        is_pid_scoped=False,
        optional=False,
        enable_flag='',
        description='nvidia-smi/DCGM or amd-smi GPU utilization, HBM occupancy, temp',
    )
    @classmethod
    def for_host(cls, args, ctx: dict):
        return cls(ctx.get('interval_s', 1.0))

    """
    Polls nvidia-smi (or amd-smi on AMD Instinct hosts) for per-GPU:
      utilisation (%), HBM used/total (MB), power draw (W), temperature (°C)
    Aggregates to mean/peak across all GPUs.
    """

    def __init__(self, interval_s: float = 1.0):
        self.interval = interval_s
        self.samples: list[dict] = []
        self._thread = None
        self._stop   = threading.Event()
        self.backend = ""

    def _has_gpu(self) -> bool:
        try:
            subprocess.check_output(["nvidia-smi"], stderr=subprocess.DEVNULL)
            self.backend = "nvidia-smi"
            return True
        except Exception:
            pass
        try:
            if _amd_smi_query():
                self.backend = "amd-smi"
                return True
        except Exception:
            pass
        return False

    def _gpu_count(self) -> int:
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                stderr=subprocess.DEVNULL, text=True)
            return len(out.strip().splitlines())
        except Exception:
            return 0

    def start(self):
        if not self._has_gpu():
            return
        self._stop.clear()
        self.samples.clear()
        target = self._poll_amd if self.backend == "amd-smi" else self._poll
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()

    def _poll_amd(self):
        # amd-smi has no CSV loop mode comparable to nvidia-smi --loop-ms, so it
        # is invoked once per interval (~0.2 s per call); each row carries its
        # own timestamp so the call time does not skew the time axis.
        while not self._stop.is_set():
            t = time.time()
            try:
                rows = _amd_smi_query()
            except Exception as e:
                log.debug("amd-smi poll failed: %s", e)
                rows = []
            for r in rows:
                r["ts"] = t
                self.samples.append(r)
            self._stop.wait(max(self.interval - (time.time() - t), 0.05))

    def _poll(self):
        cmd = [
            "nvidia-smi",
            "--query-gpu=index,utilization.gpu,utilization.memory,"
            "memory.used,memory.total,power.draw,temperature.gpu",
            "--format=csv,noheader,nounits",
            f"--loop-ms={int(self.interval * 1000)}",
        ]
        try:
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True)
            for line in proc.stdout:
                if self._stop.is_set():
                    proc.terminate()
                    break
                p = [x.strip() for x in line.split(",")]
                if len(p) >= 7:
                    try:
                        self.samples.append({
                            "gpu_idx":   int(p[0]),
                            "gpu_util":  float(p[1]),
                            "mem_util":  float(p[2]),
                            "mem_used":  float(p[3]),
                            "mem_total": float(p[4]),
                            "power":     float(p[5]) if p[5] != "N/A" else 0.0,
                            "temp_c":    float(p[6]) if p[6] != "N/A" else 0.0,
                        })
                    except ValueError:
                        pass
        except FileNotFoundError:
            pass

    def stop(self) -> dict:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        if not self.samples:
            return {"gpu_available": False}

        def m(k):  return round(statistics.mean(s[k] for s in self.samples), 2)
        def pk(k): return round(max(s[k] for s in self.samples), 2)

        gpu_indices = sorted(set(s["gpu_idx"] for s in self.samples))
        n_gpus      = len(gpu_indices)

        # Per-GPU peak HBM used (MB) and mean utilisation
        per_hbm_peak = []
        per_gpu_util = []
        for idx in gpu_indices:
            gs = [s for s in self.samples if s["gpu_idx"] == idx]
            if gs:
                per_hbm_peak.append(round(max(s["mem_used"] for s in gs), 0))
                per_gpu_util.append(round(statistics.mean(s["gpu_util"] for s in gs), 1))

        all_mem_used  = [s["mem_used"]  for s in self.samples]
        all_mem_total = [s["mem_total"] for s in self.samples]
        total_hbm_gb  = round(all_mem_total[0] / 1024 * n_gpus, 1) if all_mem_total else 0
        peak_hbm_used_all_gb = round(sum(per_hbm_peak) / 1024, 2) if per_hbm_peak else 0

        return {
            "gpu_available":          True,
            "gpu_backend":            self.backend,
            "gpu_count":              n_gpus,
            # Utilisation
            "gpu_util_mean":          m("gpu_util"),
            "gpu_util_peak":          pk("gpu_util"),
            "gpu_util_per_gpu":       per_gpu_util,
            # HBM (GPU memory)
            "hbm_util_mean":          m("mem_util"),
            "hbm_used_mb_mean":       m("mem_used"),
            "hbm_used_mb_peak":       pk("mem_used"),
            "hbm_used_gb_peak_all":   peak_hbm_used_all_gb,
            "hbm_total_mb_per_gpu":   round(statistics.mean(all_mem_total), 0) if all_mem_total else 0,
            "hbm_total_gb_all":       total_hbm_gb,
            "hbm_util_pct_mean":      round(m("mem_used") / max(statistics.mean(all_mem_total), 1) * 100, 1),
            "hbm_per_gpu_peak_mb":    per_hbm_peak,
            # Power
            "power_w_mean":           m("power"),
            "power_w_peak":           pk("power"),
            "power_all_gpus_w_mean":  round(m("power") * n_gpus, 1),
            # Temperature
            "gpu_temp_mean_c":        m("temp_c"),
            "gpu_temp_peak_c":        pk("temp_c"),
        }

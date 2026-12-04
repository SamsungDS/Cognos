#!/usr/bin/env python3
"""validate_report.py — validate a GENERATED AMOprof HTML report.

Operates on the artefact itself, not on the raw directory: point it at any
report file and it parses what was actually rendered.  That means it works on
reports produced by a different version, on another host, or months ago — and
it validates the thing you actually ship rather than re-deriving it.

    python3 validate_report.py report.html [more.html ...]
    python3 validate_report.py results/*/amoprof_*_combined.html
    python3 validate_report.py --render <raw_dir>    # render first, then check

Check groups:

  LAYOUT     structural integrity — expected sections present, no unsubstituted
             template placeholders, no truncation, no leaked traceback
  TIER       tier claims agree with tier evidence: a tier the config declares
             must either be charted or explicitly reported as not collected
  TILES      bounded quantities within bounds, used <= capacity, no NaN/Inf,
             HBM capacity consistent with the GPU count the report states
  CHARTS     every Pearson r within [-1, 1], every scatter n >= 3, every chart
             carrying hover coordinates, no chart drawn with no data
  CROSSTAB   a quantity shown on more than one tab must agree

Exit status is non-zero if any check fails, so it can gate a release.
"""
from __future__ import annotations

import html as _html
import math
import re
import sys
from pathlib import Path


def _text(x: str) -> str:
    return " ".join(_html.unescape(re.sub(r"<[^>]+>", " ", x)).split())


def _num(s: str):
    m = re.search(r"[-+]?[\d,]*\.?\d+", s or "")
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _tiles(html: str) -> list[tuple[str, str, str]]:
    """(label, value, note) for every KPI tile in the document."""
    out = []
    for m in re.finditer(r'kpi-label"?[^>]*>([^<]{2,70})<', html):
        seg = html[m.start():m.start() + 1400]
        v = re.search(r"kpi-value[^>]*>(.*?)</div>", seg, re.S)
        n = re.search(r"kpi-note[^>]*>(.*?)</div>", seg, re.S)
        if v:
            out.append((_html.unescape(m.group(1)).strip(),
                        _text(v.group(1)), _text(n.group(1)) if n else ""))
    return out


def _tabs(html: str) -> dict[str, str]:
    """Split a combined report into tabs; a single-surface file is one tab."""
    marks = {}
    for name, needle in (("executive", "Executive Summary"),
                         ("interactive", "Interactive Report"),
                         ("end", "End Report")):
        i = html.find(needle)
        if i >= 0:
            marks[name] = i
    if len(marks) < 2:
        return {"report": html}
    order = sorted(marks.items(), key=lambda kv: kv[1])
    out = {}
    for k, (name, start) in enumerate(order):
        end = order[k + 1][1] if k + 1 < len(order) else len(html)
        out[name] = html[start:end]
    return out


class Result:
    def __init__(self, label: str):
        self.label, self.failures, self.warnings, self.checks = label, [], [], 0

    def check(self, ok, name, detail=""):
        self.checks += 1
        if not ok:
            self.failures.append(f"{name}" + (f" — {detail}" if detail else ""))
        return ok

    def warn(self, cond, name, detail=""):
        if cond:
            self.warnings.append(f"{name}" + (f" — {detail}" if detail else ""))


def validate_html(html: str, label: str) -> Result:
    r = Result(label)
    unesc = _html.unescape(html)
    # A combined report embeds each tab in an iframe `srcdoc`, where the inner
    # markup survives with its quotes escaped.  Unescaping once gives the real
    # tab markup, so tile/chart checks see the same content a browser renders.
    if "srcdoc=" in html and html.count("kpi-label") < 4:
        html = unesc

    # ---- LAYOUT ------------------------------------------------------------
    r.check(len(html) > 50_000, "LAYOUT document is non-trivial", f"{len(html)} bytes")
    r.check(html.rstrip().endswith(("</html>", "</body>", "</div>", "</script>", ">")),
            "LAYOUT document is not truncated", repr(html.rstrip()[-40:]))
    # `metric{label}` in documentation text is PromQL, not an unsubstituted
    # placeholder, so require the brace to be preceded by whitespace or a tag.
    stray = {m.group(1) for m in
             re.finditer(r"(?:^|[\s>])\{(_?[a-z][a-z0-9_]{3,40})\}", html, re.M)
             if not m.group(1).startswith(("font", "margin", "grid", "flex",
                                           "text", "border"))}
    r.check(not stray, "LAYOUT no unsubstituted template placeholders",
            ", ".join(sorted(stray)[:5]))
    r.check("Correlation charts unavailable" not in html,
            "LAYOUT bottleneck section rendered without an internal error",
            _text(html[html.find("Correlation charts unavailable"):][:130])
            if "Correlation charts unavailable" in html else "")
    r.check("Bottleneck Analysis" in html, "LAYOUT Bottleneck Analysis section present")
    r.check("Traceback (most recent call last)" not in html,
            "LAYOUT no Python traceback leaked into the report")

    tiles = _tiles(html)
    r.check(len(tiles) >= 4, "LAYOUT summary tiles rendered", f"{len(tiles)} tiles")

    # ---- TIER --------------------------------------------------------------
    section = html.split("Bottleneck Analysis", 1)[-1]
    axes = {t: section.count(f"{t} &#183;") + section.count(f"{t} \u00b7")
            for t in ("L1", "L2", "L3", "L3.5", "NET")}
    axes["L3"] = max(0, axes["L3"] - axes["L3.5"])   # "L3.5" contains "L3"

    claims_l2 = bool(re.search(r"HiCache[^<]{0,40}(enabled|\d)", unesc, re.I))
    claims_l3 = bool(re.search(r"L3 (storage|Device|Mount)|hicache_storage_backend",
                               unesc, re.I))
    says_uncollected = bool(re.search(
        r"not collected in this run|no L2 charts|no L3 charts|NO TELEMETRY|"
        r"has no timeseries", unesc, re.I))

    r.check(axes["L1"] > 0, "TIER L1 (GPU/HBM) is charted", "no L1 axis references")
    if claims_l2:
        r.check(axes["L2"] > 0 or says_uncollected,
                "TIER L2 declared in config is charted or explicitly reported absent",
                f"{axes['L2']} L2 axis refs, no 'not collected' statement")
    if claims_l3:
        r.check(axes["L3"] > 0 or axes["L3.5"] > 0 or says_uncollected,
                "TIER L3 declared in config is charted or explicitly reported absent",
                f"{axes['L3']} L3 axis refs, no 'not collected' statement")
    r.warn(axes["L2"] == 0 and axes["L3"] == 0 and axes["L3.5"] == 0,
           "TIER only L1 charted — no memory or storage tier data in this run")

    # ---- TILES -------------------------------------------------------------
    for lab, val, _note in tiles:
        low = lab.lower()
        r.check("nan" not in val.lower() and "inf" not in val.lower().split(),
                f"TILES '{lab}' has no NaN/Inf", val[:30])
        n = _num(val)
        if n is None:
            continue
        if "%" in val or any(k in low for k in ("util", "hit", "fill")):
            r.check(-0.01 <= n <= 100.01, f"TILES '{lab}' is a valid percentage", f"{n}")
        if any(k in low for k in ("used", "bw", "throughput", "power", "tokens",
                                  "capacity", "latency", "ttft", "tpot", "count")):
            r.check(n >= 0, f"TILES '{lab}' is non-negative", f"{n}")
        if re.search(r"\br\s*/\s*w\b|read\s*/\s*write|\bin\s*/\s*out\b", lab, re.I):
            continue          # two independent quantities, not used/capacity
        m = re.match(r"\s*([\d.,]+)\s*(?:GB|MB|TB|%)?\s*/\s*([\d.,]+)", val)
        if m:
            a, b = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
            if b > 0:
                r.check(a <= b * 1.02, f"TILES '{lab}' used <= capacity", f"{a} / {b}")

    # Sizes are decimal SI throughout (1 GB = 1e9 bytes), so no tile shows a
    # binary unit, and the KV volume generated in the run reads the same on
    # the KPI and in the L3.5 finding (8,688.1 "GB" there was GiB; 9,367 GB here).
    _bin = sorted({lab for lab, val, _ in tiles if re.search(r"\b[KMGT]iB\b", val)})
    r.check(not _bin, "TILES sizes use decimal units (no GiB/MiB/KiB)", ", ".join(_bin[:5]))
    _kvg = next((_num(v) for l, v, _ in tiles if l.strip().lower() == "kv cache generated this run"
                 and "GB" in v), None)
    _fnd = re.search(r"KV generated in the run = .{0,200}?\(≈ ([\d.,]+) GB at", _text(unesc))
    if _kvg is not None and _fnd:
        _fv = float(_fnd.group(1).replace(",", ""))
        r.check(abs(_kvg - _fv) <= max(0.1, 0.0005 * _fv),
                "TILES KV generated agrees with the L3.5 finding",
                f"KPI {_kvg:,.1f} GB vs finding {_fv:,.1f} GB")

    # The GPU util headline is the overall mean its formula describes, not the
    # busy-only mean: that one read 99.4% for GPUs idle 80% of the window.
    for lab, val, note in tiles:
        if lab.strip().lower() != "gpu util":
            continue
        shown = _num(val)
        m_ov = re.search(r"overall\s+([\d.]+)\s*%", note)
        if shown is not None and m_ov:
            r.check(abs(shown - float(m_ov.group(1))) < 0.15,
                    "TILES 'GPU util' headline is the overall mean",
                    f"headline {shown} vs overall {m_ov.group(1)} in its note")

    # Compare the HBM tile's own capacity against the per-GPU capacity and GPU
    # count stated in that same tile's note — matching "N GB/GPU" anywhere in
    # the document picks up per-GPU *usage* figures from unrelated charts.
    _hbm = next(((v, n) for l, v, n in tiles if "hbm used" in l.lower()), None)
    if _hbm:
        _val, _note = _hbm
        m3 = re.search(r"/\s*([\d.,]+)", _val)
        m4 = re.search(r"([\d.]+)\s*GB\s*(?:/|per )GPU", _note)
        mg = re.search(r"(\d+)\s*GPU\(s\)", _note)
        if m3 and m4 and mg:
            shown = float(m3.group(1).replace(",", ""))
            per, cnt = float(m4.group(1)), float(mg.group(1))
            r.check(abs(shown - per * cnt) / max(shown, 1) < 0.05,
                    "TILES HBM capacity = per-GPU x GPU count stated in the tile",
                    f"shown={shown:.0f} GB, {per:.0f} x {cnt:g} = {per*cnt:.0f} GB")

    kv = re.search(r"KV = ([\d.]+) KB/token \(([^)]*)\)", unesc)
    if kv:
        kb, src = float(kv.group(1)), kv.group(2)
        r.check(1.0 <= kb <= 4096.0, "TILES KV bytes/token is plausible", f"{kb} KB")
        r.warn("ESTIMATE" in src or "UNRESOLVED" in src,
               "TILES KV bytes/token is estimated, not from model config", src[:50])

    # ---- CHARTS ------------------------------------------------------------
    rs = [float(x) for x in re.findall(r"Pearson r = ([+-][\d.]+)", html)]
    bad = [x for x in rs if math.isnan(x) or not (-1.0001 <= x <= 1.0001)]
    r.check(not bad, "CHARTS all Pearson r within [-1, 1]", f"{len(bad)} out of range")
    r.check(bool(rs), "CHARTS correlations were computed", f"{len(rs)} coefficients")

    ns = [int(x) for x in re.findall(r"n=(\d+) time-aligned", html)]
    if ns:
        r.check(min(ns) >= 3, "CHARTS every scatter has n >= 3", f"min n={min(ns)}")
        r.warn(min(ns) < 30, "CHARTS some scatters use very few samples",
               f"min n={min(ns)}")

    panels = re.findall(r'<div class="corr-chart[^"]*"[^>]*>(<svg.*?</svg>)', html, re.S)
    if panels:
        miss = sum(1 for p in panels if "<title>" not in p)
        r.check(miss == 0, "CHARTS every chart has hover coordinates",
                f"{miss}/{len(panels)} without")
        empty = sum(1 for p in panels
                    if p.count("<circle") + p.count("<rect") <= 2 and "<polyline" not in p)
        r.check(empty == 0, "CHARTS no chart drawn with no data",
                f"{empty}/{len(panels)} empty")

    # Per-request distribution charts: the completion-based ones count the
    # same requests, so their n must match; TTFT counts first tokens and may
    # differ by requests in flight at the window edges, which must be said.
    _ns = {}
    for m_t in re.finditer(r'font-weight="800">([^<]{3,60}?) — p50 / p90 / p99</text>', unesc):
        m_n = re.search(r"n=([\d,]+) ([a-z][^<]{2,60})</text>", unesc[m_t.end():m_t.end() + 8000])
        if m_n:
            _ns[m_t.group(1).strip()] = (int(m_n.group(1).replace(",", "")), m_n.group(2))
    _done = {k: v for k, v in _ns.items()
             if k in ("E2E request latency", "Input tokens / request", "Output tokens / request")}
    if len(_done) >= 2:
        r.check(len({n for n, _ in _done.values()}) == 1,
                "CHARTS completion-based request charts report the same n",
                ", ".join(f"{k} n={n}" for k, (n, _) in _done.items()))
    if "TTFT" in _ns and _done:
        n_ttft, n_done = _ns["TTFT"][0], next(iter(_done.values()))[0]
        r.check(n_ttft == n_done or "Why the n counts differ" in unesc,
                "CHARTS TTFT vs completed-request n difference is explained",
                f"TTFT n={n_ttft} vs completed n={n_done}, no explanation")
        r.check(all(lbl != "observations" for _, lbl in _ns.values()),
                "CHARTS distribution n says what it counts",
                ", ".join(f"{k}: {lbl}" for k, (_, lbl) in _ns.items() if lbl == "observations"))

    # The Inference Cache Tier line names every KV layer with its memory type
    # ("L1 (HBM: x GB) + ... + L3.5 (DRAM: a GB + CXL: b GB + ...)"), so a
    # report can be tied to its configuration from the header alone.
    m_tier = re.search(r"Inference Cache Tier(?: \(KV Pool\))?</b>:\s*([^<]+)", unesc)
    if m_tier and m_tier.group(1).strip().startswith("Enabled"):
        _line = m_tier.group(1)
        _layers = re.findall(r"(?:^|[·+]\s)(L(?:3\.5|1|2|3))\b", _line)
        _typed = re.findall(r"(?:^|[·+]\s)L(?:3\.5|1|2|3) \((?:HBM|DRAM|NVMe SSD|CXL|memory)", _line)
        r.check(bool(_layers) and "L1" in _layers and len(_typed) == len(_layers),
                "LAYOUT Inference Cache Tier names each layer's memory type",
                _line.strip()[:160])

        # The line's L1 KV pool and the L1 HBM tile describe one device: the
        # pool is part of HBM used, and the tile's breakdown (weights + KV
        # pool + activations/runtime) carries the same pool and adds up to
        # the tile's total.  The line once read "L1 (HBM: 112 GB)" over a tile
        # of 271 GB / 344 GB with nothing saying the first was part of the
        # second.  Older line forms ("L1 (HBM: D GB, KV pool P GB)" and
        # "... total usage U of D GB [...], KV pool P GB)") are still read.
        _hbm_tile = next(((v, n) for l, v, n in tiles
                          if l.strip().lower().startswith("l1 hbm used")), ("", ""))
        m_t = re.match(r"\s*([\d,.]+)\s*GB\s*/\s*([\d,.]+)\s*GB", _hbm_tile[0])
        m_old = re.search(r"L1 \(HBM[^)]*?, KV pool ([\d,.]+) GB\)", _line)
        m_new = re.search(r"L1 \(HBM: ([\d,.]+) GB\)", _line)
        _pool = float((m_old or m_new).group(1).replace(",", "")) if (m_old or m_new) else None
        m_split = re.search(r"Total usage ([\d,.]+) GB = (.*?KV pool ([\d,.]+) GB.*?"
                            r"activations / runtime ([\d,.]+) GB)", _hbm_tile[1])
        if m_t:
            used = float(m_t.group(1).replace(",", ""))
            if _pool is not None:
                r.check(_pool <= used * 1.02,
                        "TILES L1 KV pool in the cache tier fits inside L1 HBM used",
                        f"KV pool {_pool:g} GB vs HBM used {used:g} GB")
            if m_split:
                _tot = float(m_split.group(1).replace(",", ""))
                _parts = [float(x.replace(",", ""))
                          for x in re.findall(r"([\d,]+\.\d+) GB", m_split.group(2))]
                r.check(abs(_tot - used) <= max(0.1, 0.001 * used),
                        "TILES L1 HBM tile's total usage equals its value",
                        f"{_tot:g} vs {used:g} GB")
                r.check(abs(sum(_parts) - _tot) <= max(0.15, 0.002 * _tot),
                        "TILES L1 HBM tile's usage parts add up to its total",
                        f"{' + '.join(f'{p:g}' for p in _parts)} = {sum(_parts):.1f} vs {_tot:g} GB")
                if _pool is not None:
                    _kvp = float(m_split.group(3).replace(",", ""))
                    r.check(abs(_kvp - _pool) <= max(1.0, 0.01 * _pool),
                            "TILES cache-tier L1 KV pool equals the HBM tile's KV pool",
                            f"tier {_pool:g} GB vs tile {_kvp:g} GB")

    # HBM composition is a partition of the device: its bands must add up to
    # the capacity in the chart header.  KV in use was once counted twice,
    # giving 214.1 GB (119%) on a 179 GB card.
    i = unesc.find("HBM composition per GPU")
    if i >= 0:
        seg = _text(unesc[i:unesc.find("</svg>", i)])
        cap = re.search(r"used of ([\d.,]+) GB", seg)
        bands = [float(g.replace(",", ""))
                 for g in re.findall(r"— ([\d.,]+) GB \(\d+%\)", seg)]
        if cap and bands:
            dev = float(cap.group(1).replace(",", ""))
            # Bands are printed to 0.1 GB, so allow rounding per band.
            r.check(abs(sum(bands) - dev) <= max(0.06 * len(bands), dev * 0.01),
                    "CHARTS HBM composition bands sum to device capacity",
                    f"{' + '.join(f'{b:g}' for b in bands)} = {sum(bands):.1f} GB vs {dev:g} GB")

    # Sizes are decimal (KB = 1e3, MB = 1e6, GB = 1e9) and a formula note must
    # say the divisor the value was computed with.  "L2 KV residency (est.)
    # 21.4 GB / 40 GB" carried "÷ 1024³ [GB]"; recomputed by the note it is
    # 19.95 / 37.30 GiB.
    _bin_notes = sorted({m_.group(0)[:90] for m_ in re.finditer(
        r"÷ 1024(?:³| ·|\s)[^\[\]]{0,80}\[(?:KB|MB|GB)(?:/s|/GPU)?\]", _text(unesc))})
    r.check(not _bin_notes, "TILES formula notes state the decimal divisor the value uses",
            "; ".join(_bin_notes[:3]))

    # Token_Reuse_Density is one figure report-wide.  The Executive and End
    # Report once printed 256,407 and 439,552 for one run, from different KV
    # sizes and different computed-prompt counters.
    _trd_vals = sorted({float(x.replace(",", "")) for x in re.findall(
        r"Token_Reuse_Density:?\s+([\d,]{2,})", _text(unesc), re.I)})
    if len(_trd_vals) >= 2:
        r.check(_trd_vals[-1] - _trd_vals[0] <= max(1.0, 0.005 * _trd_vals[-1]),
                "CROSSTAB Token_Reuse_Density is one value report-wide",
                ", ".join(f"{v:,.0f}" for v in _trd_vals))

    # KV movement cannot exceed what it moves: backups are of KV already
    # computed, prefetch serves reused prompt tokens.  A TP=8 run printed
    # 735.7% and 201.2% -- per-rank counters added up eight times.
    _tu = _text(unesc)
    for mm in re.finditer(r"Backed up to [^:]{1,12}: [\d,]+ tokens = ([\d.]+)% of the KV generated", _tu):
        r.check(float(mm.group(1)) <= 110.0,
                "TILES L3 activity backups do not exceed the KV generated", mm.group(0)[:120])
    for mm in re.finditer(r"prefetched from [^:]{1,12}: [\d,]+ tokens = ([\d.]+)% of the [\d,]+ reused", _tu):
        r.check(float(mm.group(1)) <= 110.0,
                "TILES L3 activity prefetch does not exceed the reused tokens", mm.group(0)[:120])

    # The KV tier-cost card prints one calculation: the formula box's operands
    # multiply out to its results, and the tiles show those same results.
    # The formula once printed the cached-token count while the tiles had
    # used total context tokens, so text and tiles disagreed by 1.29x.
    i = unesc.find('class="kvtc-formula"')
    if i >= 0:
        _code = _html.unescape(unesc[i:unesc.find("</code>", i)])
        _ms = {"µs": 1e-3, "ms": 1.0, "s": 1e3}
        _from = {}
        for mm in re.finditer(r"From (.+?)\s+: ([\d,]+) × ([\d.]+) (µs|ms)\s+=\s+([\d.]+) (ms|s)", _code):
            name = mm.group(1).strip()
            n, c = float(mm.group(2).replace(",", "")), float(mm.group(3)) * _ms[mm.group(4)]
            res = float(mm.group(5)) * _ms[mm.group(6)]
            _from[name] = res
            r.check(abs(n * c - res) <= max(0.011, 0.01 * res),
                    f"TILES tier cost '{name}' per-request = mean cached × per-token",
                    f"{n:,.0f} × {c:g} ms = {n * c:.3f} ms vs printed {res:g} ms")
        m_mean = re.search(r"=\s*[\d,]+ / [\d,]+\s+=\s+([\d,]+)", _code)
        m_tile = re.search(r'data-tier="mean".*?font-family:monospace">([\d,]+)<', unesc, re.S)
        if m_mean and m_tile:
            r.check(m_mean.group(1) == m_tile.group(1),
                    "TILES tier cost mean cached tokens/request agrees in tile and formula",
                    f"tile {m_tile.group(1)} vs formula {m_mean.group(1)}")
        _one = r"(?:(?!kvtc-tile).)*?"     # stay inside one tile
        for mt in re.finditer(r'data-tier="(L[\d.]+)"' + _one + r'margin-bottom:3px">'
                              r'([^<]+) read cost<' + _one + r'per request: ([\d.]+) (ms|s)<',
                              unesc, re.S):
            name = _html.unescape(mt.group(2))
            if name in _from:
                v = float(mt.group(3)) * _ms[mt.group(4)]
                r.check(abs(v - _from[name]) <= max(0.011, 0.005 * v),
                        f"TILES tier cost '{name}' tile matches the formula",
                        f"tile {v:g} ms vs formula {_from[name]:g} ms")
        r.warn('data-selfcheck="mismatch"' in unesc,
               "TILES tier cost actual mix does not reproduce the observed TTFT",
               "cache read at the stated bandwidths exceeds the observed TTFT")

    # ---- CROSSTAB ----------------------------------------------------------
    tabs = _tabs(html)
    # Latency prints one way, like the KPI tiles (6730 ms): no thousands
    # separator, no scientific notation.  The Executive tab once showed one
    # TTFT p50 as 6,730 / 6,730.22 / 6,730.2 / 7.4e+03 beside tiles reading 6730.
    if "executive" in tabs:
        ex = _html.unescape(_html.unescape(tabs["executive"]))
        odd = sorted({m.group(0) for m in re.finditer(
            r"\b\d{1,3}(?:,\d{3})+(?:\.\d+)? ?ms\b|\b\d\.\d+e[+-]\d+ ?ms\b", ex)})
        r.check(not odd, "CROSSTAB Executive latencies use the tile format (no comma)",
                f"{len(odd)} e.g. {', '.join(odd[:3])}")
    if len(tabs) > 1:
        per_tab = {k: {l: v for l, v, _ in _tiles(t)} for k, t in tabs.items()}
        names = [n for n in ("executive", "interactive") if n in per_tab]
        if len(names) == 2:
            a_, b_ = per_tab[names[0]], per_tab[names[1]]
            for lab in sorted(set(a_) & set(b_)):
                x, y = _num(a_[lab]), _num(b_[lab])
                if x is None or y is None or max(abs(x), abs(y)) == 0:
                    continue
                r.check(abs(x - y) / max(abs(x), abs(y)) < 0.02,
                        f"CROSSTAB '{lab}' agrees across tabs",
                        f"{names[0]}={x} {names[1]}={y}")
    return r


def main(argv: list[str]) -> int:
    args = argv[1:]
    targets: list[tuple[str, str]] = []

    if args and args[0] == "--render":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from amoprof.report import combined as C
        for a in args[1:]:
            targets.append((f"{Path(a).name} (rendered)",
                            C.build_executive_summary_html(Path(a))))
    else:
        for a in args:
            p = Path(a)
            if not p.exists():
                print(f"{a}: NOT FOUND")
                return 2
            targets.append((p.name, p.read_text(encoding="utf-8", errors="replace")))

    if not targets:
        print(__doc__)
        return 2

    total = 0
    for name, html in targets:
        res = validate_html(html, name)
        status = "PASS" if not res.failures else f"FAIL ({len(res.failures)})"
        print(f"\n{'=' * 74}\n{res.label}\n  {res.checks} checks — {status}")
        for f in res.failures:
            print(f"  FAIL  {f}")
        for w in res.warnings:
            print(f"  warn  {w}")
        total += len(res.failures)

    print(f"\n{'=' * 74}")
    print("TOTAL: all checks passed" if not total else f"TOTAL: {total} failure(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

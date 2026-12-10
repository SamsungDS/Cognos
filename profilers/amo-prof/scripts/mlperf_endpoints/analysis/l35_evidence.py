#!/usr/bin/env python3
"""L3.5 non-participation evidence for one benchmark run.

usage: l35_evidence.py <label> <run_dir> <events.jsonl> <per_request_tokens.json> <t_start> <t_end>
Writes <run_dir>/l35_evidence.json and prints a summary.
"""
import json, sys, collections, statistics as st

label, rd, ev, per, A, B = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6])
L1, L2 = 196_096, 392_256          # tokens (server gauges)

def pct(v, p):
    s = sorted(v); return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))] if s else 0

# --- counters over the measured window ------------------------------------
def series(path, src, name, rank0=True):
    out = []
    for line in open(path):
        f = line.split()
        if len(f) < 4 or f[1] != src or not f[2].startswith(name):
            continue
        if rank0 and "{" in f[2] and 'tp_rank="0"' not in f[2]:
            continue
        t = int(f[0])
        if A <= t <= B:
            out.append((t, float(f[-1])))
    return out

def delta(path, src, name, rank0=True, mode=None):
    s = [x for x in series(path, src, name, rank0)]
    if mode:
        s = [x for x in (series(path, src, name, rank0)) ]
    return (s[-1][1] - s[0][1], s[-1][0] - s[0][0]) if len(s) > 1 else (0.0, 0)

sg, mc = f"{rd}/sglang_metrics.txt", f"{rd}/mooncake_metrics.txt"
def sg_mode(mode):
    v = [(int(l.split()[0]), float(l.split()[-1])) for l in open(sg)
         if 'realtime_tokens_total' in l and f'mode="{mode}"' in l and 'tp_rank="0"' in l and A <= int(l.split()[0]) <= B]
    return v[-1][1] - v[0][1] if len(v) > 1 else 0.0
comp, cache = sg_mode("prefill_compute"), sg_mode("prefill_cache")
dur = B - A
ev_b, _ = delta(mc, "mooncake", "master_evicted_size_bytes", rank0=False)
alloc = series(mc, "mooncake", "master_allocated_bytes", rank0=False)
alloc_end = alloc[-1][1] if alloc else 0
gets, _ = delta(mc, "mooncake", "master_batch_get_replica_list_items_total", rank0=False)
exist, _ = delta(mc, "mooncake", "master_batch_exist_key_items_total", rank0=False)

# --- per-request timings from the benchmark --------------------------------
issued, first = {}, {}
for line in open(ev):
    d = json.loads(line)
    k = (d.get("conversation_id"), d.get("turn"))
    if d["event_type"] == "sample.issued":
        issued[k] = d["timestamp_ns"]
    elif d["event_type"] == "sample.recv_first":
        first[k] = d["timestamp_ns"]
toks = {c: {k: (p, n) for k, p, n in v} for c, v in json.load(open(per)).items()}
# turn in events counts dataset rows; map to the c-th client request per conversation
reqs = []
by_conv = collections.defaultdict(list)
for (c, t), ti in issued.items():
    if (c, t) in first:
        by_conv[c].append((t, ti, first[(c, t)]))
for c, lst in by_conv.items():
    lst.sort()
    order = sorted(toks.get(c, {}).items())
    for i, (t, ti, tf) in enumerate(lst):
        # client turns are the user/tool rows in order; events carry the row turn
        prompt = new = None
        rank = sum(1 for x in lst if x[0] <= t)
        if 1 <= rank <= len(order):
            prompt, new = order[rank - 1][1]
        reqs.append({"conv": c, "turn": t, "ttft_s": (tf - ti) / 1e9, "prompt": prompt, "new": new})

ttft = [r["ttft_s"] for r in reqs]
rate_in = comp / dur if dur else 0                 # new KV tokens entering L1/L2 per second
l12_life = (L1 + L2) / rate_in if rate_in else 0   # seconds a prefix survives in L1+L2 (FIFO-ish)
l35_life = alloc_end / (ev_b / dur) if ev_b else float("inf")
expected_new = sum(r["new"] for r in reqs if r["new"])
expected_prompt = sum(r["prompt"] for r in reqs if r["prompt"])
ceiling = 1 - expected_new / expected_prompt if expected_prompt else 0
hit = cache / (cache + comp) if cache + comp else 0
recomputed_prefix = max(0.0, comp - (1 - ceiling) * (cache + comp))
waited_past_l12 = sum(1 for x in ttft if x > l12_life) / len(ttft) if ttft else 0
waited_within_l35 = sum(1 for x in ttft if l12_life < x <= l35_life) / len(ttft) if ttft else 0

res = dict(label=label, window_s=dur, requests=len(reqs),
           hit_rate=round(hit * 100, 2), ceiling=round(ceiling * 100, 2),
           prompt_tokens=int(cache + comp), computed_tokens=int(comp),
           recomputed_prefix_tokens=int(recomputed_prefix),
           ttft_s=dict(p50=round(pct(ttft, 50), 1), p90=round(pct(ttft, 90), 1), p99=round(pct(ttft, 99), 1), max=round(max(ttft), 1)),
           l12_prefix_lifetime_s=round(l12_life, 1), l35_page_lifetime_s=round(l35_life, 1),
           share_waited_longer_than_l12_lifetime=round(waited_past_l12 * 100, 1),
           share_evicted_from_l12_but_still_in_l35=round(waited_within_l35 * 100, 1),
           l35_pages_looked_up=int(exist), l35_pages_read=int(gets))
json.dump(dict(summary=res, requests=reqs), open(f"{rd}/l35_evidence.json", "w"))
print(json.dumps(res, indent=1))

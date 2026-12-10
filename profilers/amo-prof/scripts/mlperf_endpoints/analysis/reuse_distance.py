#!/usr/bin/env python3
"""Per-request reuse distance: distinct KV of OTHER sessions prefilled between a
session's previous turn and this one. If it exceeds L1+L2, LRU must have evicted
this session's prefix; if it is within L1+L2+L3.5, L3.5 should still hold it.

usage: reuse_distance.py <label> <events.jsonl> <per_request_tokens.json> <l35_tokens> <measured_start> <out.json>
"""
import json, sys, collections, bisect
label, ev, per, l35_tok, A, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]) * 10**9, sys.argv[6]
L12 = 196_096 + 392_256
issued, first = {}, {}
for line in open(ev):
    d = json.loads(line); k = (d.get("conversation_id"), d.get("turn"))
    if d["event_type"] == "sample.issued": issued[k] = d["timestamp_ns"]
    elif d["event_type"] == "sample.recv_first": first[k] = d["timestamp_ns"]
toks = {c: [p for _, p, _ in v] for c, v in json.load(open(per)).items()}
by_conv = collections.defaultdict(list)
for k, tf in first.items():
    by_conv[k[0]].append((k[1], tf))
events = []                                   # (t_first, conv, prompt_tokens)
for c, lst in by_conv.items():
    lst.sort()
    for i, (t, tf) in enumerate(lst):
        p = toks.get(c, [None] * (i + 1))[i] if i < len(toks.get(c, [])) else None
        if p: events.append((tf, c, p, issued[(c, t)]))
events.sort()
times = [e[0] for e in events]
prev = {}
rows = []
for i, (tf, c, p, ti) in enumerate(events):
    if c in prev and tf >= A:
        j0 = bisect.bisect_right(times, prev[c][0])
        latest = {}
        for tf2, c2, p2, _ in events[j0:i]:
            if c2 != c: latest[c2] = p2          # each other session counts once, at its largest context
        dist = sum(latest.values())
        prefix = prev[c][1]
        rows.append(dict(conv=c, reuse_distance=dist, prefix_tokens=prefix, wait_s=(tf - ti) / 1e9,
                         gap_s=(tf - prev[c][0]) / 1e9,
                         case=("fits L1+L2" if dist <= L12 else
                               "evicted from L1+L2, within L3.5" if dist <= L12 + l35_tok else
                               "evicted from L1+L2 and L3.5")))
    prev[c] = (tf, p)
cnt = collections.Counter(r["case"] for r in rows)
pref = collections.Counter()
for r in rows: pref[r["case"]] += r["prefix_tokens"]
ds = sorted(r["reuse_distance"] for r in rows)
print(f"{label}: {len(rows)} repeat-turn requests in the measured window; reuse distance p50 {ds[len(ds)//2]:,} p90 {ds[int(.9*len(ds))]:,} tokens; L1+L2 = {L12:,}; L3.5 = {l35_tok:,}")
for k in ("fits L1+L2", "evicted from L1+L2, within L3.5", "evicted from L1+L2 and L3.5"):
    print(f"  {k:34s} requests {cnt[k]:5d} ({100*cnt[k]/len(rows):5.1f} %)  prefix tokens {pref[k]:>12,}")
json.dump(dict(label=label, rows=rows), open(out, "w"))

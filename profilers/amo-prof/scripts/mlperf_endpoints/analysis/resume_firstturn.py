#!/usr/bin/env python3
"""First-request TTFT per session in phase A vs phase B of the resume test."""
import json, sys, statistics as st
def load(p):
    iss, fst = {}, {}
    for l in open(p):
        d = json.loads(l); k = (d.get("conversation_id"), d.get("turn"))
        if d["event_type"] == "sample.issued": iss[k] = d["timestamp_ns"]
        elif d["event_type"] == "sample.recv_first": fst[k] = d["timestamp_ns"]
    first = {}
    for (c, t), ti in iss.items():
        if (c, t) in fst and (c not in first or t < first[c][0]):
            first[c] = (t, (fst[(c, t)] - ti) / 1e9)
    allt = [(fst[k] - iss[k]) / 1e9 for k in iss if k in fst]
    return first, allt
for lab, p in (("A", sys.argv[1]), ("B", sys.argv[2])):
    f, a = load(p); v = sorted(x[1] for x in f.values())
    print(f"phase {lab}: requests {len(a)}, first-turn TTFT per session p50 {v[len(v)//2]:.2f}s max {max(v):.2f}s | all-request TTFT p50 {sorted(a)[len(a)//2]:.2f}s mean {st.mean(a):.2f}s")

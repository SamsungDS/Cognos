#!/usr/bin/env python3
"""Per-group (hot vs cold) request count and TTFT from an MLPerf-EndPoint events.jsonl."""
import json, sys, collections, statistics as st
iss, fst = {}, {}
for l in open(sys.argv[1]):
    d = json.loads(l); k = (d.get("conversation_id"), d.get("turn"))
    if d["event_type"] == "sample.issued": iss[k] = d["timestamp_ns"]
    elif d["event_type"] == "sample.recv_first": fst[k] = d["timestamp_ns"]
g = collections.defaultdict(list)
for k, t in iss.items():
    if k in fst and k[0]: g[k[0].split("-")[0]].append((fst[k] - t) / 1e9)
tot = sum(len(v) for v in g.values())
for tag in ("hot", "cold"):
    v = sorted(g.get(tag, []))
    if v: print(f"{tag}: requests {len(v)} ({100*len(v)/tot:.0f}%) | TTFT median {v[len(v)//2]:.1f}s mean {st.mean(v):.1f}s p90 {v[int(.9*len(v))]:.1f}s")

import json, sys
d = json.load(open(sys.argv[1]))["rows"]; life = float(sys.argv[2])
for case in ("fits L1+L2", "evicted from L1+L2, within L3.5"):
    r = [x for x in d if x["case"] == case]
    if not r: continue
    g = sorted(x["gap_s"] for x in r); w = sorted(x["wait_s"] for x in r)
    inl = [x for x in r if x["gap_s"] <= life]
    tok = sum(x["prefix_tokens"] for x in inl)
    print(f"{case}: n={len(r)} | gap since previous turn p50 {g[len(g)//2]:.0f}s p90 {g[int(.9*len(g))]:.0f}s | "
          f"queue wait p50 {w[len(w)//2]:.0f}s | gap <= L3.5 page life ({life:.0f}s): {len(inl)} ({100*len(inl)/len(r):.0f}%), prefix tokens {tok:,}")

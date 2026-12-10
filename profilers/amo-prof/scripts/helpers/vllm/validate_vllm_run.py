"""Compare amoprof outputs for a vLLM run against vLLM/bench ground truth."""
import csv, glob, html, json, re, sys

d = sys.argv[1]
rows = list(csv.DictReader(open(f"{d}/raw/sglang_timeseries.csv")))


def dlt(col):
    v = [float(r[col]) for r in rows if r.get(col) not in (None, "")]
    return v[-1] - v[0] if len(v) > 1 else 0.0


hbm = dlt("sglang:cached_tokens_total[source=device]")
dram = dlt("sglang:cached_tokens_total[source=host]")
comp = dlt("sglang:realtime_tokens_total[mode=prefill_compute]")
prompt = dlt("sglang:prompt_tokens_total")
bench = json.load(open(f"{d}/vllm_bench.json"))
print("GROUND TRUTH (vLLM counters over the window / bench JSON)")
print(f"  prompt tokens {prompt:,.0f}  HBM hits {hbm:,.0f} ({hbm/prompt:.1%})  "
      f"DRAM hits {dram:,.0f} ({dram/prompt:.1%})  computed {comp:,.0f}")
print(f"  total hit {(hbm+dram)/prompt:.2%}   L2->L1 load-back {dlt('sglang:load_back_tokens_total'):,.0f} tok  "
      f"L1->L2 store {dlt('sglang:evicted_tokens_total'):,.0f} tok")
print(f"  bench: TTFT mean {bench['mean_ttft_ms']:.0f} ms p50 {bench['median_ttft_ms']:.0f} ms | "
      f"ITL mean {bench['mean_itl_ms']:.1f} p50 {bench['median_itl_ms']:.1f} ms | dur {bench['duration']:.1f}s")

s = json.load(open(f"{d}/raw/sglang_summary.json"))
print("\nsglang_summary.json")
for k in ("server_type", "cache_hit_rate_realtime_pct", "cache_hit_calc_method", "server_ttft_ms",
          "server_itl_ms", "load_back_tokens_total", "evicted_tokens_total"):
    print(f"  {k} = {s.get(k)}")

log = open(glob.glob(f"{d}/*.analyze.log")[0]).read()
m = re.search(r"computed canonical common KPIs via common_kpis.py: (\{.*\})", log)
print("\ncommon KPIs:", m.group(1) if m else "not found")
for w in sorted(set(re.findall(r".*(?:WARN|ERROR|Traceback).*", log)))[:15]:
    print("  log:", w[:220])

t = open(glob.glob(f"{d}/*_combined.html")[0], encoding="utf-8", errors="replace").read()
t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
t = html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("&#10;", " ")
t = re.sub(r"\s+", " ", t)
print("\nREPORT TEXT")
for p in sys.argv[2:] or ["Default profile", "Runtime", "HiCache", "vLLM KV offloading", "Cache hit",
                          "Host DRAM only", "up vs", "restore BW (MB/s) Load-back", "GPU util", "TTFT p50"]:
    hits = sorted(set(x.group(0) for x in re.finditer(".{0,100}" + re.escape(p) + ".{0,140}", t)))
    hits = [h for h in hits if "GB/s L2 host DRAM ·" not in h]
    print(f"## {p} ({len(hits)})")
    for h in hits[:3]:
        print("    " + h)

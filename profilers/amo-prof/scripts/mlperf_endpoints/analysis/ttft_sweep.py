#!/usr/bin/env python3
"""TTFT for one prompt served three ways: recomputed (cold), from L1, from L3.5 (after /flush_cache).

usage: ttft_sweep.py <admin_key> <label> [lengths...]   (lengths in tokens, default 16k 32k 64k 128k)
Appends JSON lines to /root/mlperf_l35/ttft_sweep.jsonl.
"""
import json, random, sys, time, urllib.request, urllib.error
BASE, MC = "http://localhost:30000", "http://1.2.3.54:9003/metrics"
KEY, LABEL = sys.argv[1], sys.argv[2]
LENS = [int(x) for x in sys.argv[3:]] or [16000, 32000, 64000, 128000]
H = {"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"}
def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(), headers=H, method="POST")
    with urllib.request.urlopen(req, timeout=1800) as r:
        t = r.read().decode()
    try: return json.loads(t)
    except ValueError: return t
def metric(url, name, rank0=True):
    with urllib.request.urlopen(url, timeout=10) as r:
        for line in r.read().decode().splitlines():
            if line.startswith(name) and (not rank0 or 'tp_rank="0"' in line or "{" not in line):
                return float(line.rsplit(" ", 1)[1])
    return 0.0
def flush():
    for _ in range(60):
        try:
            call("/flush_cache"); return True
        except urllib.error.HTTPError:
            time.sleep(2)
    return False
def gen(body):
    t0 = time.perf_counter(); r = call("/generate", body); dt = time.perf_counter() - t0
    m = r.get("meta_info", {}); return dt, m.get("prompt_tokens"), m.get("cached_tokens"), m.get("cached_tokens_details")
out = open("/root/mlperf_l35/ttft_sweep.jsonl", "a")
for n in LENS:
    random.seed(time.time_ns())
    body = {"text": "probe " + " ".join(f"w{random.randrange(10**9)}" for _ in range(int(n / 9.9))),
            "sampling_params": {"max_new_tokens": 1, "temperature": 0}}
    flush(); time.sleep(2)
    cold = gen(body)
    l1 = gen(body)
    b0 = metric(BASE + "/metrics", "sglang:backuped_tokens_total")
    for _ in range(90):                       # let the write to L3.5 land
        time.sleep(2)
        if metric(BASE + "/metrics", "sglang:backuped_tokens_total") >= b0: break
    time.sleep(5)
    flush(); time.sleep(3)
    rb0, pf0 = metric(MC, "mem_cache_hit_bytes_total", False), metric(BASE + "/metrics", "sglang:prefetched_tokens_total")
    l35 = gen(body)
    time.sleep(2)
    rb, pf = metric(MC, "mem_cache_hit_bytes_total", False) - rb0, metric(BASE + "/metrics", "sglang:prefetched_tokens_total") - pf0
    rec = dict(label=LABEL, target_tokens=n, prompt_tokens=cold[1],
               cold_s=round(cold[0], 3), l1_s=round(l1[0], 3), l1_cached=l1[2],
               l35_s=round(l35[0], 3), l35_cached=l35[2], l35_details=l35[3],
               l35_bytes_read=int(rb), l35_prefetched_tokens=int(pf),
               l35_GBps=round(rb / 1e9 / l35[0], 2) if l35[0] else None,
               cold_tok_per_s=round((cold[1] or 0) / cold[0]))
    print(json.dumps(rec)); out.write(json.dumps(rec) + "\n"); out.flush()

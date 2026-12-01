#!/usr/bin/env python3
"""Deterministic L3.5 round-trip test against an idle SGLang server.

1. send a long, unique prompt (nothing cached anywhere)
2. wait for it to be backed up to L3.5
3. /flush_cache  (resets L1 + L2 radix tree; storage is a separate tier)
4. send the identical prompt again and report where its prefix came from
"""
import json, random, sys, time, urllib.request

BASE = "http://localhost:30000"
KEY = sys.argv[1] if len(sys.argv) > 1 else ""
MC = "http://1.2.3.54:9003/metrics"
H = {"Content-Type": "application/json", **({"Authorization": f"Bearer {KEY}"} if KEY else {})}

def call(path, body=None, method="POST"):
    req = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(),
                                 headers=H, method=method)
    with urllib.request.urlopen(req, timeout=600) as r:
        txt = r.read().decode()
    try:
        return json.loads(txt)
    except ValueError:
        return txt

def metric(url, name, rank0=True):
    with urllib.request.urlopen(url, timeout=10) as r:
        for line in r.read().decode().splitlines():
            if line.startswith(name) and (not rank0 or 'tp_rank="0"' in line or "{" not in line):
                return float(line.rsplit(" ", 1)[1])
    return 0.0

def snap():
    return {k: metric(BASE + "/metrics", "sglang:" + k) for k in
            ("prefetched_tokens_total", "backuped_tokens_total")} | \
           {k: metric(MC, k, rank0=False) for k in
            ("master_batch_get_replica_list_items_total", "master_batch_exist_key_items_total", "mem_cache_hit_bytes_total")}

random.seed(time.time())
words = [f"w{random.randrange(10**9)}" for _ in range(9000)]  # ~20k+ tokens, unique to this run
prompt = "L3.5 round-trip probe. " + " ".join(words)
body = {"text": prompt, "sampling_params": {"max_new_tokens": 1, "temperature": 0}}

s0 = snap()
r1 = call("/generate", body)
m1 = r1.get("meta_info", {})
print(f"request 1: prompt_tokens={m1.get('prompt_tokens')} cached_tokens={m1.get('cached_tokens')} details={m1.get('cached_tokens_details')}")
for _ in range(60):  # wait until backup to storage has landed
    time.sleep(2)
    s1 = snap()
    if s1["backuped_tokens_total"] - s0["backuped_tokens_total"] >= 0.9 * (m1.get("prompt_tokens") or 1):
        break
print(f"backed up to L3.5 after request 1: {s1['backuped_tokens_total'] - s0['backuped_tokens_total']:.0f} tokens")
print("flush_cache:", str(call("/flush_cache", method="POST"))[:120])
time.sleep(3)
s2 = snap()
r2 = call("/generate", body)
m2 = r2.get("meta_info", {})
time.sleep(3)
s3 = snap()
print(f"request 2: prompt_tokens={m2.get('prompt_tokens')} cached_tokens={m2.get('cached_tokens')} details={m2.get('cached_tokens_details')}")
for k in s3:
    print(f"  delta {k:45s} {s3[k] - s2[k]:.0f}")

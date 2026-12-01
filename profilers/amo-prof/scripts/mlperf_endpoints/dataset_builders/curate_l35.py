#!/usr/bin/env python3
"""Select Nex agentic sessions that exercise L3.5 and write them as a new JSONL.

Keeps a conversation when it has enough client turns to build and re-use a long
prefix, and no single prompt so large that it monopolises the ~209k-token GPU
KV pool. Rows are copied unchanged; conversation order is preserved.
"""
import argparse, collections, json

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("dst")
ap.add_argument("--tokenizer", required=True)
ap.add_argument("--min-requests", type=int, default=15)
ap.add_argument("--max-requests", type=int, default=100)
ap.add_argument("--max-prompt-tokens", type=int, default=100_000)
a = ap.parse_args()

from transformers import AutoTokenizer
tok = AutoTokenizer.from_pretrained(a.tokenizer)
count = lambda s: len(tok.encode(s, add_special_tokens=False))

def text(r):
    out = []
    for k in ("system", "content", "reasoning_content", "tools", "tool_calls", "tool_results"):
        v = r.get(k)
        if v:
            out.append(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
    return "\n".join(out)

convs = collections.OrderedDict()
lines = collections.defaultdict(list)
with open(a.src, encoding="utf-8") as f:
    for line in f:
        if line.strip():
            r = json.loads(line)
            convs.setdefault(r["conversation_id"], []).append(r)
            lines[r["conversation_id"]].append(line if line.endswith("\n") else line + "\n")

kept, why = [], collections.Counter()
for cid, rows in convs.items():
    ctx, n_req, peak = 0, 0, 0
    for r in sorted(rows, key=lambda r: r["turn"]):
        t = count(text(r))
        if r["role"] in ("user", "tool"):
            n_req += 1
            peak = max(peak, ctx + t)
        ctx += t
    if n_req < a.min_requests:
        why["too few requests"] += 1
    elif n_req > a.max_requests:
        why["too many requests"] += 1
    elif peak > a.max_prompt_tokens:
        why["prompt too large"] += 1
    else:
        kept.append(cid)

with open(a.dst, "w", encoding="utf-8") as f:
    for cid in kept:
        f.writelines(lines[cid])
print(f"kept {len(kept)} of {len(convs)} conversations -> {a.dst}; dropped: {dict(why)}")

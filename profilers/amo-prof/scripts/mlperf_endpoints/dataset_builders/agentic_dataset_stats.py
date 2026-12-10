#!/usr/bin/env python3
"""Characterise an MLPerf-EndPoint agentic JSONL dataset for KV-cache tiering.

Answers: how many requests per conversation, how big each prompt is, how many
tokens per request are NEW (cannot be a cache hit within one pass), the hit-rate
ceiling that implies, and at what target_concurrency the live working set
overflows L1 + L2 so that L3.5 has to serve prefixes.

Usage:
  python3 agentic_dataset_stats.py DATASET.jsonl \
      [--tokenizer /root/.cache/huggingface/hub/models--google--gemma-4-31b-it/snapshots/<rev>] \
      [--kv-kb-per-token 573] [--l1-tokens 196000] [--l2-tokens 392000] [--l35-gb 778]

Without --tokenizer, tokens are estimated as characters / 4.
"""
import argparse
import collections
import json
import statistics


def pct(vals, p):
    if not vals:
        return 0
    s = sorted(vals)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))]


def row_text(r):
    parts = []
    for k in ("system", "content", "reasoning_content"):
        if isinstance(r.get(k), str):
            parts.append(r[k])
        elif r.get(k):
            parts.append(json.dumps(r[k], ensure_ascii=False))
    for k in ("tools", "tool_calls", "tool_results"):
        if r.get(k):
            parts.append(json.dumps(r[k], ensure_ascii=False))
    return "\n".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--tokenizer", default="")
    ap.add_argument("--kv-kb-per-token", type=float, default=573.0)
    ap.add_argument("--l1-tokens", type=int, default=196_000)
    ap.add_argument("--l2-tokens", type=int, default=392_000)
    ap.add_argument("--l35-gb", type=float, default=778.0)
    a = ap.parse_args()

    count = lambda s: max(1, len(s) // 4)
    if a.tokenizer:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(a.tokenizer)
        count = lambda s: len(tok.encode(s, add_special_tokens=False))

    convs = collections.OrderedDict()
    with open(a.dataset, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                convs.setdefault(r["conversation_id"], []).append(r)

    req_in, req_new, sess_reqs, sess_final, sess_delay, roles = [], [], [], [], [], collections.Counter()
    sources = collections.Counter()
    for cid, rows in convs.items():
        rows.sort(key=lambda r: r["turn"])
        ctx, n_req, delay = 0, 0, 0.0
        sources[str(cid).split("_")[0].split("-")[0]] += 1
        for r in rows:
            roles[r["role"]] += 1
            t = count(row_text(r))
            if r["role"] in ("user", "tool"):
                # A request re-sends everything so far plus this row; only this
                # row (and the previous assistant output, already in KV after
                # decode) is new to the cache.
                req_in.append(ctx + t)
                req_new.append(t)
                n_req += 1
                delay += float(r.get("delay_seconds") or 0)
            ctx += t
        sess_reqs.append(n_req)
        sess_final.append(ctx)
        sess_delay.append(delay)

    kv_gb = lambda tokens: tokens * a.kv_kb_per_token * 1e3 / 1e9
    print(f"conversations          : {len(convs)}   rows by role: {dict(roles)}")
    print(f"conversation-id prefixes: {dict(sources.most_common(8))}")
    print(f"requests               : {len(req_in)}  per conversation p50 {pct(sess_reqs, 50)} "
          f"p90 {pct(sess_reqs, 90)} max {max(sess_reqs)}")
    print(f"prompt tokens/request  : mean {statistics.mean(req_in):,.0f}  p50 {pct(req_in, 50):,}  "
          f"p90 {pct(req_in, 90):,}  max {max(req_in):,}")
    print(f"new tokens/request     : mean {statistics.mean(req_new):,.0f}  p50 {pct(req_new, 50):,}  "
          f"p90 {pct(req_new, 90):,}")
    ceiling = 1 - sum(req_new) / sum(req_in)
    print(f"hit-rate ceiling, one pass (prefix reuse within each conversation): {ceiling * 100:.1f} %")
    print(f"final context/conv     : mean {statistics.mean(sess_final):,.0f}  p90 {pct(sess_final, 90):,} tok "
          f"= {kv_gb(statistics.mean(sess_final)):.1f} GB KV mean")
    print(f"recorded tool delay/conv: mean {statistics.mean(sess_delay):.1f} s  p90 {pct(sess_delay, 90):.1f} s")
    print(f"whole dataset unique KV: {kv_gb(sum(sess_final)) / 1e3:.2f} TB (one pass)")

    # Live working set: each in-progress conversation holds its current
    # context (on average about half its final size).
    avg_live = statistics.mean(sess_final) / 2
    l12 = a.l1_tokens + a.l2_tokens
    l35_tok = a.l35_gb * 1e9 / (a.kv_kb_per_token * 1e3)
    print(f"\nL1+L2 = {l12:,} tok ({kv_gb(l12):.0f} GB); L3.5 = {l35_tok:,.0f} tok ({a.l35_gb:.0f} GB)")
    print("target_concurrency  live working set   fits in")
    for c in (8, 16, 24, 32, 48, 64, 96, 128):
        ws = c * avg_live
        where = "L1+L2" if ws <= l12 else ("L1+L2+L3.5" if ws <= l12 + l35_tok else "exceeds L3.5")
        print(f"  {c:>4}              {ws:>12,.0f} tok  {where}")
    print(f"L3.5 starts serving prefixes above ~{l12 / avg_live:.0f} concurrent conversations; "
          f"L3.5 stops holding them above ~{(l12 + l35_tok) / avg_live:.0f}.")


if __name__ == "__main__":
    main()

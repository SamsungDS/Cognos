#!/usr/bin/env python3
"""Hot/cold long-context agentic dataset for MLPerf-EndPoint.

Contexts = groups of <docs_per_context> LooGLE documents (system prompt, shared across conversations).
A <hot_frac> share of the contexts is "hot" and receives <hot_share> of all conversations; the rest is "cold".
usage: mk_loogle_hotcold.py <out.jsonl> [docs_per_context=3] [hot_frac=0.6] [hot_share=0.85] [conversations=420] [qpc=6]
Writes <out>.contexts.json with each context's group, token estimate and conversation count.
"""
import json, sys, random, collections
SRC = "/root/git/cama/AIOps/benchmarks/datasets/loogle_wiki_qa.json"
out = sys.argv[1]; dpc = int(sys.argv[2]) if len(sys.argv) > 2 else 3
hot_frac = float(sys.argv[3]) if len(sys.argv) > 3 else 0.6; hot_share = float(sys.argv[4]) if len(sys.argv) > 4 else 0.85
n_conv = int(sys.argv[5]) if len(sys.argv) > 5 else 420; qpc = int(sys.argv[6]) if len(sys.argv) > 6 else 6
d = json.load(open(SRC)); rng = random.Random(1234)
byctx = collections.defaultdict(list)
for q in d["queries"]: byctx[q["context"]].append(q)
ids = sorted(byctx); rng.shuffle(ids)
groups = [ids[i:i + dpc] for i in range(0, len(ids), dpc)]
n_hot = round(len(groups) * hot_frac)
order = list(range(len(groups))); rng.shuffle(order)
hot = set(order[:n_hot])
conv_hot = round(n_conv * hot_share); conv_cold = n_conv - conv_hot
def split(total, k): return [total // k + (1 if i < total % k else 0) for i in range(k)]
per_ctx = {}
for gi, c in zip(sorted(hot), split(conv_hot, n_hot)): per_ctx[gi] = c
cold = [g for g in range(len(groups)) if g not in hot]
for gi, c in zip(cold, split(conv_cold, len(cold))): per_ctx[gi] = c
meta, n_req = [], 0
with open(out, "w", encoding="utf-8") as f:
    for gi, g in enumerate(groups):
        tag = "hot" if gi in hot else "cold"
        doc = "\n\n".join(f"<document id=\"{c}\">\n{d['contexts'][c].strip()}\n</document>" for c in g)
        system = "You are a helpful assistant. Answer each question using only the documents below. Be concise.\n\n" + doc
        pool = [q for c in g for q in byctx[c]]
        for ci in range(per_ctx[gi]):
            cid = f"{tag}-g{gi:03d}-c{ci:03d}"
            qs = rng.sample(pool, min(qpc, len(pool)))
            for k, q in enumerate(qs):
                row = {"conversation_id": cid, "turn": 2 * k + 1, "role": "user", "content": q["question"]}
                if k == 0: row["system"] = system
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.write(json.dumps({"conversation_id": cid, "turn": 2 * k + 2, "role": "assistant",
                                    "content": str(q.get("reference_answer", ""))}, ensure_ascii=False) + "\n")
                n_req += 1
        meta.append({"group": gi, "tag": tag, "conversations": per_ctx[gi], "system_chars": len(system)})
json.dump(meta, open(out + ".contexts.json", "w"), indent=1)
h = [m for m in meta if m["tag"] == "hot"]; c = [m for m in meta if m["tag"] == "cold"]
print(f"{out}: {len(groups)} contexts ({len(h)} hot / {len(c)} cold), {n_conv} conversations "
      f"({sum(m['conversations'] for m in h)} hot / {sum(m['conversations'] for m in c)} cold), {n_req} requests")

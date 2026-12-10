#!/usr/bin/env python3
"""Turn LooGLE (contexts + queries) into MLPerf-EndPoint agentic conversations.

Each conversation: system prompt = instruction + document(s) (shared across conversations because the
MLPerf salt goes after the system prompt), then up to Q question/answer turns (reference answers as the
recorded assistant replies).
usage: mk_loogle_agentic.py <out.jsonl> <docs_per_context> <questions_per_conversation>
"""
import json, sys, random, collections
SRC = "/root/git/cama/AIOps/benchmarks/datasets/loogle_wiki_qa.json"
out, dpc, qpc = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
d = json.load(open(SRC)); rng = random.Random(1234)
byctx = collections.defaultdict(list)
for q in d["queries"]: byctx[q["context"]].append(q)
ids = sorted(byctx); rng.shuffle(ids)
groups = [ids[i:i + dpc] for i in range(0, len(ids), dpc)]
n_conv = n_req = 0
with open(out, "w", encoding="utf-8") as f:
    for gi, g in enumerate(groups):
        doc = "\n\n".join(f"<document id=\"{c}\">\n{d['contexts'][c].strip()}\n</document>" for c in g)
        system = ("You are a helpful assistant. Answer each question using only the documents below. "
                  "Be concise.\n\n" + doc)
        qs = [q for c in g for q in byctx[c]]; rng.shuffle(qs)
        for ci in range(0, len(qs), qpc):
            cid = f"loogle-g{gi:03d}-c{ci // qpc:03d}"; turn = 0
            for k, q in enumerate(qs[ci:ci + qpc]):
                turn += 1
                row = {"conversation_id": cid, "turn": turn, "role": "user", "content": q["question"]}
                if k == 0: row["system"] = system
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                turn += 1
                f.write(json.dumps({"conversation_id": cid, "turn": turn, "role": "assistant",
                                    "content": str(q.get("reference_answer", ""))}, ensure_ascii=False) + "\n")
                n_req += 1
            n_conv += 1
print(f"{out}: {len(groups)} contexts, {n_conv} conversations, {n_req} requests")

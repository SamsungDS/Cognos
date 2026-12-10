import json, collections, random
src = "/root/git/mlperfep/endpoints/gemma4-dataset/agentic/nex_agentic_coding_l35.jsonl"
dst = "/root/git/mlperfep/endpoints/gemma4-dataset/agentic/nex_agentic_coding_resume24.jsonl"
per = json.load(open("/root/mlperf_l35/per_request_tokens_l35.json"))
lines = collections.OrderedDict()
for l in open(src, encoding="utf-8"):
    if l.strip():
        lines.setdefault(json.loads(l)["conversation_id"], []).append(l if l.endswith("\n") else l + "\n")
# long sessions: >= 50 requests, final prompt 40k-90k tokens
cand = [c for c, v in per.items() if len(v) >= 50 and 40000 <= v[-1][1] <= 90000 and c in lines]
random.Random(7).shuffle(cand)
pick = cand[:24]
with open(dst, "w", encoding="utf-8") as f:
    for c in pick:
        f.writelines(lines[c])
reqs = sum(len(per[c]) for c in pick); final = sum(per[c][-1][1] for c in pick)
print(f"{len(cand)} candidates; picked {len(pick)} sessions, {reqs} requests, final-context sum {final:,} tok (~{final*560e3/1e9:.0f} GB KV if run to the end)")

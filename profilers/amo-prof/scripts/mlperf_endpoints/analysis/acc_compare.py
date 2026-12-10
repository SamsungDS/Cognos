#!/usr/bin/env python3
"""Deterministic BF16-vs-FP8 output comparison on agentic prompts.

gen:     acc_compare.py gen <label> <admin_key> [n=100]   -> /root/mlperf_l35/acc_cmp/<label>.json
compare: acc_compare.py cmp <ref_label> <label> [...]
"""
import json, sys, random, os, difflib, collections, urllib.request, concurrent.futures as cf
DS = "/root/git/mlperfep/endpoints/gemma4-dataset/agentic/nex_agentic_coding_l35.jsonl"
PER = "/root/mlperf_l35/per_request_tokens_l35.json"
OUT = "/root/mlperf_l35/acc_cmp"; os.makedirs(OUT, exist_ok=True)

def pick(n):
    per = json.load(open(PER)); rng = random.Random(2026); items = []
    for c, v in per.items():
        for k, p, _ in v:
            if 3000 <= p <= 60000: items.append((c, k, p))
    items.sort(); rng.shuffle(items); return sorted(items[:n], key=lambda x: x[2])

def messages(rows, k):
    rows = sorted(rows, key=lambda r: r["turn"]); msgs, tools, client = [], None, 0
    for r in rows:
        if r["role"] in ("user", "tool"):
            client += 1
            if client > k: break
        if r["role"] == "user":
            if r.get("system"): msgs.append({"role": "system", "content": r["system"]})
            tools = tools or r.get("tools")
            msgs.append({"role": "user", "content": r.get("content") or ""})
        elif r["role"] == "assistant":
            m = {"role": "assistant", "content": r.get("content") or ""}
            if r.get("tool_calls"): m["tool_calls"] = r["tool_calls"]
            msgs.append(m)
        elif r["role"] == "tool":
            for t in r.get("tool_results") or []:
                msgs.append({"role": "tool", "tool_call_id": t.get("tool_call_id"), "content": t.get("content") if isinstance(t.get("content"), str) else json.dumps(t.get("content"))})
    return msgs, tools

def gen(label, key, n):
    want = pick(n); convs = collections.defaultdict(list)
    need = {c for c, _, _ in want}
    for l in open(DS, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r["conversation_id"] in need: convs[r["conversation_id"]].append(r)
    def one(item):
        c, k, p = item; msgs, tools = messages(convs[c], k)
        body = {"model": "google/gemma-4-31b-it", "messages": msgs, "temperature": 0, "max_tokens": 512,
                "chat_template_kwargs": {"enable_thinking": False}}
        if tools: body["tools"] = tools
        req = urllib.request.Request("http://localhost:30000/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
        try:
            with urllib.request.urlopen(req, timeout=900) as r: m = json.loads(r.read())["choices"][0]["message"]
        except Exception as e: m = {"error": str(e)}
        tc = [(t["function"]["name"], t["function"].get("arguments", "")) for t in (m.get("tool_calls") or [])]
        return dict(conv=c, turn=k, prompt_tokens=p, content=m.get("content") or "", tool_calls=tc, error=m.get("error"))
    with cf.ThreadPoolExecutor(8) as ex: res = list(ex.map(one, want))
    json.dump(res, open(f"{OUT}/{label}.json", "w")); print(f"{label}: {len(res)} prompts, {sum(1 for r in res if r['error'])} errors")

def norm_args(a):
    try: return json.dumps(json.loads(a), sort_keys=True)
    except Exception: return a.strip()

def cmp(ref, others):
    R = {(r["conv"], r["turn"]): r for r in json.load(open(f"{OUT}/{ref}.json"))}
    for o in others:
        O = {(r["conv"], r["turn"]): r for r in json.load(open(f"{OUT}/{o}.json"))}
        ks = [k for k in R if k in O and not R[k]["error"] and not O[k]["error"]]
        same_kind = same_name = same_args = exact = 0; sims = []
        for k in ks:
            a, b = R[k], O[k]
            if bool(a["tool_calls"]) == bool(b["tool_calls"]): same_kind += 1
            if [x[0] for x in a["tool_calls"]] == [x[0] for x in b["tool_calls"]]: same_name += 1
            if [(x[0], norm_args(x[1])) for x in a["tool_calls"]] == [(x[0], norm_args(x[1])) for x in b["tool_calls"]]: same_args += 1
            sa = a["content"] + json.dumps(a["tool_calls"]); sb = b["content"] + json.dumps(b["tool_calls"])
            if sa == sb: exact += 1
            sims.append(difflib.SequenceMatcher(None, sa, sb).ratio())
        n = len(ks)
        print(f"{ref} vs {o}: n={n} | same action type {100*same_kind/n:.0f}% | same tool names {100*same_name/n:.0f}% | "
              f"same tool calls incl. args {100*same_args/n:.0f}% | identical output {100*exact/n:.0f}% | mean similarity {sum(sims)/n:.3f}")

if __name__ == "__main__":
    if sys.argv[1] == "gen": gen(sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 100)
    else: cmp(sys.argv[2], sys.argv[3:])

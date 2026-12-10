import json, collections, sys
from transformers import AutoTokenizer
ds, tokdir = sys.argv[1], sys.argv[2]
tok = AutoTokenizer.from_pretrained(tokdir)
n = lambda s: len(tok.encode(s, add_special_tokens=False))
def text(r):
    out = []
    for k in ("system", "content", "reasoning_content", "tools", "tool_calls", "tool_results"):
        v = r.get(k)
        if v: out.append(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
    return "\n".join(out)
convs = collections.OrderedDict()
for l in open(ds, encoding="utf-8"):
    if l.strip():
        r = json.loads(l); convs.setdefault(r["conversation_id"], []).append(r)
tot = new_strict = new_user_tool = 0
per = {}
for cid, rows in convs.items():
    ctx = 0; prev = 0; k = 0; lst = []
    for r in sorted(rows, key=lambda r: r["turn"]):
        t = n(text(r))
        if r["role"] in ("user", "tool"):
            p = ctx + t; k += 1
            tot += p; new_strict += p - prev; new_user_tool += t
            lst.append((k, p, p - prev)); prev = p
        ctx += t
    per[cid] = lst
print(f"requests={sum(len(v) for v in per.values())}  prompt_tokens={tot:,}")
print(f"ceiling if previous turn's generated output were reusable : {100*(1-new_user_tool/tot):.1f} %")
print(f"ceiling with recorded-history replay (reuse = previous prompt only): {100*(1-new_strict/tot):.1f} %")
json.dump(per, open(sys.argv[3], "w"))

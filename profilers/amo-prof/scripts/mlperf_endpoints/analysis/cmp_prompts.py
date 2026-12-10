import json, sys, hashlib
def load(p):
    out = {}
    for l in open(p):
        d = json.loads(l)
        if d["event_type"] == "sample.issued":
            msgs = d["data"][3] if isinstance(d["data"], list) and len(d["data"]) > 3 else None
            out[(d["conversation_id"], d["turn"])] = msgs
    return out
A, B = load(sys.argv[1]), load(sys.argv[2])
common = sorted(set(A) & set(B), key=lambda k: (k[0], k[1]))
same = diff = 0; ex = None
for k in common:
    a, b = json.dumps(A[k], sort_keys=True), json.dumps(B[k], sort_keys=True)
    if a == b: same += 1
    else:
        diff += 1
        if ex is None: ex = (k, a, b)
print(f"common (conversation, turn) requests: {len(common)}  identical prompts: {same}  different: {diff}")
if ex:
    k, a, b = ex
    i = next((j for j in range(min(len(a), len(b))) if a[j] != b[j]), min(len(a), len(b)))
    print(f"first difference for {k} at char {i} of {len(a)}/{len(b)}:")
    print("  A:", a[max(0, i-150):i+150].replace("\n", " "))
    print("  B:", b[max(0, i-150):i+150].replace("\n", " "))

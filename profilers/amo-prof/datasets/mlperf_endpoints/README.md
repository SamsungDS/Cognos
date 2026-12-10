# MLPerf-EndPoint agentic datasets for KV-cache tiering (L1/L2/L3.5) studies


Datasets in the MLPerf-EndPoint `agentic_inference` JSONL format (one row per message: `conversation_id`, `turn`,
`role`, plus `system` / `content` / `tools` / `tool_calls` / `tool_results`). Used for the Gemma 4 31B + SGLang +
Mooncake L3.5 study of 2026-11-25 to 2026-12-01 ("L3.5 with MLPerf-EndPoint - Results Report (2026-11-26)").

Decompress before use: `gunzip -k *.jsonl.gz` and point the benchmark YAML `datasets[0].path` at the `.jsonl`.

| File | Built by | Conversations / requests | Prompt tokens (mean / max) | Purpose |
|---|---|---|---|---|
| `nex_agentic_coding_l35.jsonl.gz` | `scripts/mlperf_endpoints/dataset_builders/curate_l35.py` | 263 / 11,313 | 28.6 K / 99.7 K | Nex agentic coding, curated (15–100 requests per session, prompts ≤ 100 K) |
| `nex_agentic_coding_warmup_30.jsonl.gz` | Nex runbook set (disjoint from the measured sessions) | 30 / 1,441 | — | 10-min warm-up before measured Nex runs |
| `nex_agentic_coding_resume24.jsonl.gz` | `dataset_builders/mk_resume.py` | 24 / 1,620 | 40–90 K final context | Resume-after-restart test (phase A → restart SGLang → phase B) |
| `loogle_agentic.jsonl.gz` | `dataset_builders/mk_loogle_agentic.py out 1 6` | 447 / 2,410 | 22 K / 56 K | LooGLE: each document is the system prompt of ~4 conversations, 6 questions each |
| `loogle_agentic_long.jsonl.gz` | `mk_loogle_agentic.py out 3 6` | 418 / 2,410 | 65 K / 101 K | Same, 3 documents per context (long context) |
| `loogle_hotcold_long.jsonl.gz` (+ `.contexts.json`) | `dataset_builders/mk_loogle_hotcold.py out 3 0.6 0.85 420 6` | 420 / 2,520 | 62–67 K | 21 hot contexts (60 %) get 85 % of conversations, 14 cold (40 %) get 15 %; ids prefixed `hot-` / `cold-` |
| `per_request_tokens_l35.json.gz` | `analysis/ceiling.py` | — | — | Per-request prompt / new-token counts for the curated Nex set (used by `l35_evidence.py`, `reuse_distance.py`) |
| `sources/loogle_wiki_qa.json.gz` | LooGLE (105 documents, 2,410 questions) | — | 18 K docs (2.24 M tokens total) | Input of the LooGLE builders |

## Why the LooGLE sets are built this way

- The long document is placed in the **system prompt**. MLPerf-EndPoint's anti-cache salt is inserted *after* the system
  prompt (`[salt: repeat]\n\n{system}\n\n[salt: conversation]`), so the document stays shareable across conversations while
  every conversation is still unique — the property that makes L3.5 useful.
- Unique context (2.24 M tokens ≈ 380 GB BF16 KV) is ~4× L1+L2 and fits a 778 GB L3.5.
- Conversations are shuffled by the benchmark, so a document recurs after other traffic has evicted it from L1/L2.

All builders are deterministic (fixed seeds); re-running them with the same arguments reproduces these files.

## Provenance and licences

- **Nex Agent-SFT** (`agentic_coding.jsonl`, huggingface.co/datasets/Aoneesh/agent-sft, ODC-By), converted with the
  runbook's `convert_nex_agentic.py`, then curated here. Attribution required.
- **LooGLE** (long-document QA, bigai-nlco/LooGLE; `loogle_wiki_qa.json` as used by the CAMA long-context benchmark) —
  derived files inherit LooGLE's licence; confirm it before any external use. Internal use only.
- Not the official MLPerf agentic dataset (Kimi/Qwen/DeepSeek traces).

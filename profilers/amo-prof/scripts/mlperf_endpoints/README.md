# MLPerf-EndPoint + SGLang + Mooncake L3.5 — reproduction kit


Scripts and configs used to measure L3.5 (AI Memory Node) participation with the MLPerf-EndPoint agentic benchmark on
Gemma 4 31B (SGLang, TP=8, testhost201) with a Mooncake memory node (testhost304), profiled with AMOProf.
Results: "L3.5 with MLPerf-EndPoint - Results Report (2026-11-26)".
Datasets: `../../datasets/mlperf_endpoints/` (see its README).

## Layout

| Directory | Contents |
|---|---|
| `dataset_builders/` | `curate_l35.py` (Nex subset), `mk_resume.py` (resume test), `mk_loogle_agentic.py` (LooGLE → agentic), `mk_loogle_hotcold.py` (60/40 hot/cold), `agentic_dataset_stats.py` (size a dataset against L1/L2/L3.5) |
| `benchmark/configs/` | MLPerf-EndPoint YAMLs: Nex (`*_nex_l35*.yaml`), resume (`*_resume24_A/B.yaml`), LooGLE (`*_loogle_*.yaml`), accuracy (`*_acc.yaml`) |
| `benchmark/` | Run wrappers: `run-mlperfep-nex-l35.sh` (warm-up + measured), `lc_phase.sh` (one measured run + monitor), `resume_phase.sh` (one resume phase), `drive_run*.sh` |
| `sglang/env/` | SGLang env variants (merged over the CAMA `sglang_current.env`); admin key redacted (`<SGLANG_ADMIN_API_KEY>`) |
| `sglang/compose/` | Compose overrides selecting image + env variant: `compose_0519_<variant>.yml` |
| `sglang/config/` | CAMA flag maps (`sglang_config_0519_retry.yaml` adds the 0.5.19 prefetch-retry flags; `..._noL35.yaml` drops storage flags), targeted debug logging, Mooncake client configs (1 NIC, 2 NIC per-rank) |
| `memory_node/` | testhost304 `l3_compose.env` for the 778 GB DRAM + CMM-D store |
| `monitoring/` | `l35_monitor.sh` (15-s SGLang + Mooncake counters, container log), `l35_summary.sh` (window deltas, revoke counts) |
| `analysis/` | `ttft_sweep.py` (cold / L1 / L3.5 TTFT per prompt length), `l35_roundtrip_test.py`, `hotcold_split.py`, `reuse_distance.py`, `l35_evidence.py`, `ceiling.py`, `resume_firstturn.py`, `cmp_prompts.py`, `acc_compare.py`, `run_compares.sh` (`amoprof compare`) |
| `orchestration/` | Laptop-side chains that run variants end to end via the jump host (`r.sh`), e.g. `chain_hotcold2.sh` |

## Required settings (each was needed for L3.5 to serve reads)

| Setting | Value | Why |
|---|---|---|
| HiCache write policy | `--hicache-write-policy write_through` | With `write_back`, KV written to Mooncake is never found again (0 hits) |
| SGLang | 0.5.19 + `--hicache-storage-prefetch-retry-poll-interval 100 --hicache-storage-prefetch-retry-max-attempts 64` | 0.5.17 checks L3.5 only when a request is queued |
| Mooncake versions | SGLang image client **= store version** (0.3.12.post1 here) | Mismatch → `Warmup put failed after 10 attempts` / `put_start RPC_FAIL` |
| L2 size | `--hicache-ratio 3.5` (≈1.85× default; 5 is OOM-killed — host pool is NUMA-local) | KV fetched from L3.5 is staged in L2 and must survive until its request runs |
| Prefetch policy | `wait_complete` | `timeout` gave no gain |
| Scheduling | `--schedule-policy lpm` | fcfs: hit rate 35–40 %, −45 % throughput |
| Store hygiene | Empty the store when the KV dtype changes (keys carry no dtype) | BF16/FP8 pages would be mixed |

## Reproduce

Prerequisites: CAMA repo on both nodes, MLPerf-EndPoint
venv on testhost201 (`inference-endpoint`), AMOProf service on both nodes, Prometheus scraping SGLang, `testhost304:9003`
(Mooncake master) and `testhost304:9101` (AMOProf).

1. **AMOProf network monitoring** — list the L3.5 RDMA ports in `/etc/amoprof/amoprof.env` and restart the service:
   testhost201 `AMOPROF_NET_IFACE=enp225s0f0np0,enp97s0f0np0`, testhost304 `AMOPROF_NET_IFACE=ens7f0np0,ens7f1np1`.
2. **Memory node (testhost304)** — copy `memory_node/l3_compose_778GB_dram_cmmd.env` to `cama/AIOps/config/l3_compose/l3_compose.env`
   (`NUMA_NODES="all"`, segment 725 GB, watermark 0.90, NIC `mlx5_0`), then
   `./AIOps/deploy.sh start --ai-memory-node` and check `curl -s localhost:9003/metrics | grep master_total_capacity_bytes`
   → `778462822400`. Make sure no other Mooncake stack is running on testhost304.
3. **SGLang image (testhost201)** — an image with SGLang 0.5.19 and `mooncake-transfer-engine` 0.3.12.post1; verify with
   `docker run --rm --entrypoint bash <image> -c "pip list | grep -iE '^mooncake|^sglang '"`, then tag it
   `cognos-sglang:0.5.19-mc0312`.
4. **SGLang config (testhost201)** — copy `sglang/config/*` to `/root/.cache/huggingface/` (mounted into the container),
   `sglang/env/*.env` to `cama/AIOps/config/sglang_compose/` and set the admin key, `sglang/compose/*.yml` to a working dir.
   Start a variant from `cama/AIOps/config`:
   `docker compose -f sglang_compose.yml -f <dir>/compose_0519_l35_hr6.yml up -d` (env files are merged — override keys,
   do not delete them). Variants: `l35_hr6` (recommended: L3.5 + L2 ×1.85), `noL35_hr6` (control), `override`
   (L3.5, default L2), `noL35`, `l35_fp8` / `noL35_fp8` (FP8 KV — changes tool calls, see report), `l35_2nic`, `l35_hr6_timeout`.
5. **Datasets and configs (testhost201)** — `gunzip` the datasets into `mlperfep/endpoints/gemma4-dataset/agentic/`, copy
   `benchmark/configs/*.yaml` to `mlperfep/gemma4/` (paths inside the YAMLs are absolute — adjust).
6. **Run** — one measured run with the L3.5 monitor:
   `benchmark/lc_phase.sh /root/git/mlperfep/gemma4/gemma4_31b_loogle_hotcold_long.yaml <out_dir>`
   (Nex with warm-up: `run-mlperfep-nex-l35.sh new`; resume test: `resume_phase.sh A <out>` → restart SGLang → `resume_phase.sh B <out>`).
   Always empty the store (step 2 stop/start) before each run and run a no-L3.5 control on the same dataset.
7. **Analyse** — `amoprof analyze --prometheus <url> --start <S> --end <E> --setup-details <json> --prom-instance testhost201.domain.com:30000 --l35-instance testhost304.domain.com:9003 --l35-job mooncake --l35-storage-instance testhost304.domain.com:9101 --combined-report ...`
   (S/E from `run.out`); `monitoring/l35_summary.sh <out>/mon S E`; `analysis/hotcold_split.py <out>/report/events.jsonl`;
   `amoprof compare --run "label:<raw_dir>:S:E" ...` (see `analysis/run_compares.sh`).
8. **Per-request check** — `analysis/ttft_sweep.py <admin_key> <label>` (cold / L1 / L3.5 TTFT at 16 K–128 K) and
   `analysis/l35_roundtrip_test.py <admin_key>` (does L3.5 serve a flushed prefix at all?).

Orchestration (optional, from a workstation): set `JUMP_USER`, `SSH_KEY` (and `JUMP_HOST`) for `orchestration/r.sh`, then
e.g. `orchestration/chain_hotcold2.sh`. The chains abort if another SGLang or Mooncake deployment is running, or if the
pinned image is missing — check the test hosts are free before starting.

## Metrics to report

Requests/s, recomputed prompt tokens per request (`realtime_tokens_total{mode="prefill_compute"}` ÷ requests), GPU-seconds
per request, TTFT median/mean/p90 (hot vs cold when applicable), cache hit rate, L3.5 bytes read (`mem_cache_hit_bytes_total`)
and prefetched tokens. GPU utilisation stays ~99 % in closed-loop mode and cannot show the saving.

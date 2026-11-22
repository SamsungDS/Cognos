#!/bin/bash
for i in $(seq 1 120); do curl -s -m 3 localhost:8000/v1/models | grep -q "\"id\"" && break; sleep 5; done
curl -s localhost:8000/metrics | grep -E "^vllm:prompt_tokens_total"
LABEL=vllm_hbm_dram_prefix_reuse_v6 /root/amoprof_vllm_run.sh

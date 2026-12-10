#!/bin/bash
# Runs vllm bench serve from a separate client container (no GPU) against the server on localhost:8000.
# Usage: ./run_bench.sh [extra vllm bench serve args...]   e.g. ./run_bench.sh --max-concurrency 64
MODEL=${MODEL:-Qwen/Qwen2.5-7B-Instruct}
mkdir -p /root/vllm_work/bench_results
docker run --rm --network host \
  -v /root/vllm_work/hf_cache:/root/.cache/huggingface \
  -v /root/vllm_work/bench_results:/results \
  -e HF_TOKEN=${HF_TOKEN:-} \
  -e https_proxy=http://network-proxy.domain.com:3128/ -e HTTPS_PROXY=http://network-proxy.domain.com:3128/ \
  -e no_proxy=localhost,127.0.0.1 -e NO_PROXY=localhost,127.0.0.1 \
  rocm/vllm:latest vllm bench serve \
    --backend vllm --model "$MODEL" --base-url http://localhost:8000 \
    --dataset-name random --random-input-len ${IN:-512} --random-output-len ${OUT:-256} \
    --num-prompts ${N:-200} --max-concurrency ${CONC:-32} \
    --save-result --result-dir /results "$@"

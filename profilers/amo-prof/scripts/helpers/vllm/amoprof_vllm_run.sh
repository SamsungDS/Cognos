#!/bin/bash
# amoprof collect -> vllm bench serve (prefix-reuse workload overflowing HBM into
# the vLLM DRAM tier) -> stop collect -> amoprof analyze on the local run dir.
set -u
LABEL=${LABEL:-vllm_hbm_dram_prefix_reuse}
OUT=/root/amoprof_runs/${LABEL}_$(date +%Y%m%d_%H%M%S); mkdir -p $OUT
# amoprof collect writes the run (raw/, summaries) directly into --output-dir.
RUN_DIR=$OUT
STOP=/tmp/amoprof_${LABEL}.stop; rm -f $STOP
MODEL=Qwen/Qwen2.5-7B-Instruct
MODEL_CFG=$(ls /root/vllm_work/hf_cache/hub/models--Qwen--Qwen2.5-7B-Instruct/snapshots/*/config.json | head -1)
AMOPROF=/opt/amoprof_venv/bin/amoprof

echo "=== collect start $(date)"
$AMOPROF collect --output-dir $OUT --label $LABEL --interval-s 1 --stop-file $STOP --max-duration-s 3600 \
  --sglang-host 127.0.0.1 --sglang-port 8000 --model $MODEL --model-path $MODEL_CFG \
  --ssd-device /dev/nvme0n1 --enable-dram --dram-tool intel-pcm --intel-pcm-memory-bin /usr/sbin/pcm-memory \
  --no-sudo > $OUT/${LABEL}.collect.log 2>&1 &
CPID=$!
sleep 20
echo "=== run dir: $RUN_DIR"
[ -d "$RUN_DIR/raw" ] && kill -0 $CPID 2>/dev/null || { echo "collector did not start; see $OUT/${LABEL}.collect.log"; exit 1; }

echo "=== bench start $(date)"
docker run --rm --network host -v /root/vllm_work/hf_cache:/root/.cache/huggingface -v $RUN_DIR:/results \
  -e no_proxy=localhost,127.0.0.1 -e NO_PROXY=localhost,127.0.0.1 -e HF_HUB_OFFLINE=1 \
  rocm/vllm:latest vllm bench serve --backend vllm --model $MODEL --base-url http://localhost:8000 \
  --dataset-name prefix_repetition --prefix-repetition-prefix-len 4096 --prefix-repetition-suffix-len 128 \
  --prefix-repetition-num-prefixes 400 --prefix-repetition-output-len 32 --num-prompts 1600 --max-concurrency 32 --seed 42 \
  --save-result --result-dir /results --result-filename vllm_bench.json > $RUN_DIR/vllm_bench.log 2>&1
echo "=== bench done rc=$? $(date)"
sleep 10   # let the collector see the idle tail

touch $STOP
wait $CPID; echo "=== collect exited rc=$? $(date)"

echo "=== analyze start $(date)"
$AMOPROF analyze --run-dir $RUN_DIR --bench-summary $RUN_DIR/vllm_bench.json --model-path $MODEL_CFG \
  --combined-report > $OUT/${LABEL}.analyze.log 2>&1
echo "=== analyze rc=$? $(date)"
echo "RUN_DIR=$RUN_DIR"

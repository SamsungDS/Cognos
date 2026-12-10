#!/bin/bash
# Usage: ./start_vllm.sh [model] [extra vllm serve args...]
MODEL=${1:-Qwen/Qwen2.5-7B-Instruct}; shift
docker rm -f vllm-server >/dev/null 2>&1
docker run -d --name vllm-server --device=/dev/kfd --device=/dev/dri --group-add video \
  --ipc=host --security-opt seccomp=unconfined --shm-size 16g -p 8000:8000 \
  -v /root/vllm_work/hf_cache:/root/.cache/huggingface \
  -e HF_TOKEN=${HF_TOKEN:-} \
  -e http_proxy=http://network-proxy.domain.com:3128/ -e https_proxy=http://network-proxy.domain.com:3128/ \
  -e HTTP_PROXY=http://network-proxy.domain.com:3128/ -e HTTPS_PROXY=http://network-proxy.domain.com:3128/ \
  -e no_proxy=localhost,127.0.0.1 -e NO_PROXY=localhost,127.0.0.1 \
  rocm/vllm:latest vllm serve "$MODEL" --host 0.0.0.0 --port 8000 --gpu-memory-utilization 0.9 "$@"
echo "Started. Follow logs: docker logs -f vllm-server"

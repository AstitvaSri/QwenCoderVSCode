#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/scripts/activate_env.sh"

MODEL="${MODEL:-Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8}"
HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-18765}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-8192}"
GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.90}"

if [[ ! -x "${VLLM}" ]]; then
  echo "ERROR: vllm not found at ${VLLM}" >&2
  echo "  Install with: bash setup.sh" >&2
  exit 1
fi

echo "Starting vLLM server for ${MODEL}"
echo "  env=${QWEN_ENV_DIR}"
echo "  host=${HOST}  port=${PORT}  max_model_len=${MAX_MODEL_LEN}  gpu_mem=${GPU_MEM_UTIL}"
echo "  vllm=$(${PYTHON} -c 'import vllm; print(vllm.__version__)')"

exec "${VLLM}" serve "${MODEL}" \
  --host "${HOST}" \
  --port "${PORT}" \
  --max-model-len "${MAX_MODEL_LEN}" \
  --gpu-memory-utilization "${GPU_MEM_UTIL}" \
  --dtype auto \
  --trust-remote-code \
  --enable-auto-tool-choice \
  --tool-call-parser qwen3_coder \
  "$@"

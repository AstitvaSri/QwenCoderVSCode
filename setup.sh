#!/usr/bin/env bash
# One-shot environment setup with pinned dependencies.
set -euo pipefail

ENV_NAME="qwen3-coder"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Ignore global pip config (ngc mirror causes hangs).
export PIP_CONFIG_FILE=/dev/null
export QWEN_TEMP_DIR="${SCRIPT_DIR}/TEMP"
mkdir -p "${QWEN_TEMP_DIR}"
export TMPDIR="${QWEN_TEMP_DIR}"
export TEMP="${QWEN_TEMP_DIR}"
export TMP="${QWEN_TEMP_DIR}"

TORCH_INDEX="https://download.pytorch.org/whl/cu128"
PYPI="https://pypi.org/simple"

log() { echo "[$(date +%H:%M:%S)] $*"; }

if ! conda env list | awk '{print $1}' | grep -qx "${ENV_NAME}"; then
  log "Creating conda env: ${ENV_NAME}"
  conda env create -f "${SCRIPT_DIR}/environment.yml"
fi

# shellcheck disable=SC1091
QWEN_ENV_QUIET=1 source "${SCRIPT_DIR}/scripts/activate_env.sh"
PYTHON="${PYTHON:?activate_env failed}"
PIP="${PIP:?activate_env failed}"

log "Step 1/4: PyTorch 2.8.0 + CUDA 12.8 (official PyTorch index, NOT plain PyPI)"
"${PIP}" install --progress-bar on \
  --index-url "${TORCH_INDEX}" \
  "torch==2.8.0+cu128" \
  "torchvision==0.23.0+cu128" \
  "torchaudio==2.8.0+cu128"

log "Verify CUDA build..."
"${PYTHON}" - <<'PY'
import torch
assert torch.cuda.is_available(), "CUDA not available after install!"
assert torch.version.cuda, f"Not a CUDA build: {torch.__version__}"
print(f"  OK: torch {torch.__version__}, CUDA {torch.version.cuda}, GPU {torch.cuda.get_device_name(0)}")
PY

log "Step 2/4: xformers (PyPI)"
"${PIP}" install --progress-bar on --index-url "${PYPI}" "xformers==0.0.32.post1"

log "Step 3/4: Hugging Face + vLLM (pinned, PyPI only)"
"${PIP}" install --progress-bar on --index-url "${PYPI}" \
  "transformers==4.57.6" "tokenizers==0.22.2" "accelerate==1.6.0" \
  "safetensors==0.5.3" "huggingface-hub==0.36.2" "openai==1.99.1" "qwen-vl-utils==0.0.14"

log "Step 4/4: vLLM 0.10.2 (torch already satisfied as 2.8.0+cu128)"
"${PIP}" install --progress-bar on --index-url "${PYPI}" "vllm==0.10.2"

log "Final verify..."
"${PYTHON}" - <<'PY'
import torch, transformers, vllm
print(f"PyTorch:      {torch.__version__}  cuda={torch.version.cuda}  available={torch.cuda.is_available()}")
print(f"Transformers: {transformers.__version__}")
print(f"vLLM:         {vllm.__version__}")
if torch.cuda.is_available():
    print(f"GPU:          {torch.cuda.get_device_name(0)}")
PY

log "Done."
# shellcheck disable=SC1091
QWEN_ENV_QUIET=1 source "${SCRIPT_DIR}/scripts/activate_env.sh" || true
echo ""
echo "  bash serve-agent.sh              # Qwen3-Coder vLLM"
echo "  bash serve-vl-worker.sh          # Qwen3-VL worker (menu 1/2/3)"
echo "  ./run.sh qwen_coder_vl_agent.py --demo"
echo "  # or: conda activate ${ENV_NAME}"

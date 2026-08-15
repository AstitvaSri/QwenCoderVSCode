#!/usr/bin/env bash
# Agent-friendly vLLM serve: longer context for VS Code / Cline / Continue.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Activate early so status lines show the correct env even before serve.sh re-sources it.
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/scripts/activate_env.sh"

# Larger context for multi-file agent sessions (override if OOM).
export MAX_MODEL_LEN="${MAX_MODEL_LEN:-32768}"
export GPU_MEM_UTIL="${GPU_MEM_UTIL:-0.92}"
export HOST="${HOST:-0.0.0.0}"
export PORT="${PORT:-18765}"

echo "Starting agent-oriented vLLM (MAX_MODEL_LEN=${MAX_MODEL_LEN})"
# serve.sh sources activate_env.sh again; keep logs quieter on the second source.
export QWEN_ENV_QUIET=1
exec bash "${SCRIPT_DIR}/serve.sh" "$@"

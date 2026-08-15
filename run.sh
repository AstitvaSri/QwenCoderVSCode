#!/usr/bin/env bash
# Run a Python script/module with the qwen3-coder conda env.
# Usage:
#   ./run.sh benchmark_vllm.py
#   ./run.sh qwen_web_search.py "latest vLLM release?"
#   ./run.sh -m pip show vllm
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/scripts/activate_env.sh"

if [[ $# -lt 1 ]]; then
  echo "Usage: $0 <script.py | -m module> [args...]" >&2
  exit 2
fi

cd "${SCRIPT_DIR}"
exec "${PYTHON}" "$@"

#!/usr/bin/env bash
# Start Qwen3-VL worker with interactive GPU / mixed / CPU menu.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/scripts/activate_env.sh"

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-18767}"

exec "${PYTHON}" "${SCRIPT_DIR}/qwen_vl_cpu_worker.py" serve \
  --host "${HOST}" \
  --port "${PORT}" \
  "$@"

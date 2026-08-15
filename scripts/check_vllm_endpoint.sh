#!/usr/bin/env bash
# Health-check local vLLM OpenAI endpoint used by VS Code agents.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/activate_env.sh"

pick_base() {
  if [[ $# -ge 1 && -n "${1:-}" ]]; then
    echo "$1"
    return
  fi

  local candidates=("http://127.0.0.1:18765")
  if [[ -f "${ROOT}/vscode/endpoint.json" ]]; then
    local lan
    lan="$("${PYTHON}" -c 'import json,sys; u=json.load(open(sys.argv[1]))["urls"]["lan"]; print(u[:-3] if u.endswith("/v1") else u)' "${ROOT}/vscode/endpoint.json" 2>/dev/null || true)"
    [[ -n "${lan}" ]] && candidates+=("${lan}")
  else
    candidates+=("http://10.1.72.103:18765")
  fi

  # Prefer IPv4 loopback first (Remote-SSH / GPU), then LAN.
  local cand
  for cand in "${candidates[@]}"; do
    if curl -fsS --max-time 2 --noproxy '*' "${cand}/v1/models" >/dev/null 2>&1; then
      echo "${cand}"
      return
    fi
  done
  echo "${candidates[0]}"
}

# Avoid corporate proxies breaking loopback inside Remote-SSH.
export NO_PROXY="127.0.0.1,localhost,::1,10.1.72.103,${NO_PROXY:-}"
export no_proxy="${NO_PROXY}"

BASE="$(pick_base "$@")"
MODELS_JSON="${TMPDIR}/qwen_vllm_models.json"
CHAT_JSON="${TMPDIR}/qwen_vllm_chat.json"

echo "Checking ${BASE}/v1/models ..."
echo "  (temp dir: ${TMPDIR})"
if ! curl -fsS --max-time 5 --noproxy '*' "${BASE}/v1/models" -o "${MODELS_JSON}"; then
  echo "FAIL: vLLM not reachable at ${BASE}"
  echo "On the GPU host run:  cd ${ROOT} && bash serve-agent.sh"
  echo "For other machines use the LAN URL:"
  echo "  bash scripts/print_endpoint.sh"
  echo "  # then Cline base URL like http://10.1.72.103:18765/v1"
  exit 1
fi

MODELS_JSON="${MODELS_JSON}" "${PYTHON}" - <<'PY'
import json
import os
from pathlib import Path

path = Path(os.environ["MODELS_JSON"])
data = json.loads(path.read_text())
ids = [m.get("id") for m in data.get("data", [])]
print("OK: models =", ids)
want = "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8"
if want not in ids:
    print(f"WARN: expected model id {want!r} not in list")
    raise SystemExit(2)
print("OK: Qwen3-Coder model is advertised")
PY

echo "Checking a tiny chat completion ..."
if ! curl -fsS --max-time 60 --noproxy '*' "${BASE}/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer EMPTY" \
  -o "${CHAT_JSON}" \
  -d '{
    "model": "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8",
    "messages": [{"role":"user","content":"Reply with exactly: pong"}],
    "max_tokens": 8,
    "temperature": 0
  }'; then
  echo "FAIL: chat completion request failed"
  exit 1
fi

CHAT_JSON="${CHAT_JSON}" "${PYTHON}" - <<'PY'
import json
import os
from pathlib import Path

r = json.loads(Path(os.environ["CHAT_JSON"]).read_text())
print("OK:", r["choices"][0]["message"]["content"])
PY

echo "Endpoint ready for Cline / Continue."
echo "If VS Code is on another machine, set base URL to the LAN form from vscode/endpoint.json"

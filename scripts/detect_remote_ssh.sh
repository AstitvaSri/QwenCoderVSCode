#!/usr/bin/env bash
# Detect VS Code Remote-SSH context and pick a working vLLM base URL.
# Run inside the VS Code integrated terminal (especially Remote-SSH windows).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PORT="${PORT:-18765}"
# shellcheck disable=SC1091
source "${SCRIPT_DIR}/activate_env.sh"

# Proxies often break loopback inside Remote-SSH.
export NO_PROXY="127.0.0.1,localhost,::1,10.0.0.0/8,10.1.72.103,${NO_PROXY:-}"
export no_proxy="${NO_PROXY}"

LAN_IP="$(
  ip -4 -o addr show scope global 2>/dev/null \
    | awk '$2 !~ /^(docker0|br-|veth|virbr|ztc)/ { split($4,a,"/"); print a[1]; exit }'
)"
LAN_IP="${LAN_IP:-10.1.72.103}"

is_remote_ssh=0
reasons=""

append_reason() {
  if [[ -z "${reasons}" ]]; then
    reasons="$1"
  else
    reasons="${reasons}; $1"
  fi
}

if [[ -n "${SSH_CONNECTION:-}" ]]; then
  is_remote_ssh=1
  append_reason "SSH_CONNECTION set"
fi
if [[ -n "${VSCODE_AGENT_FOLDER:-}" || -n "${VSCODE_SSH:-}" ]]; then
  is_remote_ssh=1
  append_reason "VSCODE_AGENT_FOLDER/VSCODE_SSH present"
fi
if [[ "${QWEN_FORCE_REMOTE_SSH:-0}" == "1" ]]; then
  is_remote_ssh=1
  append_reason "QWEN_FORCE_REMOTE_SSH=1"
fi
# vscode-server directory is a soft signal only.
if [[ -d "${HOME}/.vscode-server" || -d "${HOME}/.cursor-server" ]]; then
  append_reason "vscode/cursor server dir present"
fi

on_gpu_fs=0
if [[ -x "${QWEN_ENV_DIR}/bin/python" && -f "${ROOT}/serve-agent.sh" ]]; then
  on_gpu_fs=1
fi

probe() {
  local url="$1"
  curl -fsS --max-time 2 --noproxy '*' "${url}/models" >/dev/null 2>&1
}

if [[ "${is_remote_ssh}" -eq 1 || "${on_gpu_fs}" -eq 1 ]]; then
  mode="REMOTE_SSH_OR_GPU"
  candidates=(
    "http://127.0.0.1:${PORT}/v1"
    "http://localhost:${PORT}/v1"
    "http://${LAN_IP}:${PORT}/v1"
  )
else
  mode="LAPTOP_OR_OTHER"
  candidates=(
    "http://${LAN_IP}:${PORT}/v1"
    "http://127.0.0.1:${PORT}/v1"
  )
fi

echo "=== Qwen Remote-SSH / endpoint detection ==="
echo "mode_guess=${mode}"
echo "is_remote_ssh=${is_remote_ssh}"
echo "on_gpu_filesystem=${on_gpu_fs}"
echo "reasons=${reasons:-none}"
echo "HTTP_PROXY=${HTTP_PROXY:-${http_proxy:-}}"
echo "HTTPS_PROXY=${HTTPS_PROXY:-${https_proxy:-}}"
echo "ALL_PROXY=${ALL_PROXY:-${all_proxy:-}}"
echo ""

chosen=""
probe_lines=""
for url in "${candidates[@]}"; do
  # Normalize for display/storage: strip trailing slash
  norm="${url%/}"
  if probe "${norm}"; then
    echo "UP   ${norm}"
    probe_lines+="UP ${norm}"$'\n'
    if [[ -z "${chosen}" ]]; then
      chosen="${norm}"
    fi
  else
    echo "DOWN ${norm}"
    probe_lines+="DOWN ${norm}"$'\n'
  fi
done

mkdir -p "${ROOT}/vscode" "${ROOT}/TEMP"
ACTIVE="${ROOT}/vscode/active_endpoint.json"

if [[ -z "${chosen}" ]]; then
  cat > "${ACTIVE}" <<EOF
{
  "ok": false,
  "mode": "${mode}",
  "isRemoteSsh": $([[ "${is_remote_ssh}" -eq 1 ]] && echo true || echo false),
  "error": "No reachable vLLM endpoint. On GPU host: bash serve-agent.sh",
  "port": ${PORT},
  "tried": [
    "http://127.0.0.1:${PORT}/v1",
    "http://localhost:${PORT}/v1",
    "http://${LAN_IP}:${PORT}/v1"
  ]
}
EOF
  echo ""
  echo "FAIL: vLLM not reachable from this VS Code terminal."
  echo "1) On GPU: cd ${ROOT} && bash serve-agent.sh"
  echo "2) Re-run: bash scripts/detect_remote_ssh.sh"
  echo "3) Remote-SSH: install Cline into SSH: current remote host (not Local)"
  echo "Wrote ${ACTIVE}"
  exit 1
fi

export CHOSEN="${chosen}" MODE="${mode}" LAN_IP="${LAN_IP}" PORT="${PORT}" ACTIVE="${ACTIVE}"
export IS_REMOTE_SSH="${is_remote_ssh}" ON_GPU_FS="${on_gpu_fs}" REASONS="${reasons}"

"${PYTHON}" - <<'PY'
import json
import os
from pathlib import Path

chosen = os.environ["CHOSEN"]
active = {
    "ok": True,
    "mode": os.environ["MODE"],
    "isRemoteSsh": os.environ["IS_REMOTE_SSH"] == "1",
    "onGpuFilesystem": os.environ["ON_GPU_FS"] == "1",
    "reasons": os.environ.get("REASONS", ""),
    "recommendedBaseUrl": chosen,
    "apiKey": "EMPTY",
    "modelId": "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8",
    "port": int(os.environ["PORT"]),
    "urls": {
        "localhost": f"http://127.0.0.1:{os.environ['PORT']}/v1",
        "localhostName": f"http://localhost:{os.environ['PORT']}/v1",
        "lan": f"http://{os.environ['LAN_IP']}:{os.environ['PORT']}/v1",
    },
    "cline": {
        "apiProvider": "openai-compatible",
        "baseUrl": chosen,
        "apiKey": "EMPTY",
        "modelId": "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8",
    },
    "tips": [
        "Remote-SSH: Extensions → Cline → Install in SSH: <gpu-host> (remote), not only Local.",
        "Use 127.0.0.1 (not localhost) if IPv6 ::1 is broken.",
        "If hangs: set http.proxySupport=off in this workspace (.vscode/settings.json).",
        "Base URL must include /v1 and no trailing path beyond that.",
    ],
}
Path(os.environ["ACTIVE"]).write_text(json.dumps(active, indent=2) + "\n")
print(json.dumps(active, indent=2))
PY

# Also refresh endpoint.json preferred key for remote-ssh
bash "${SCRIPT_DIR}/print_endpoint.sh" >/dev/null 2>&1 || true
"${PYTHON}" - <<PY
import json
from pathlib import Path
p = Path("${ROOT}/vscode/endpoint.json")
if p.exists():
    data = json.loads(p.read_text())
else:
    data = {}
data["preferredForRemoteSsh"] = "http://127.0.0.1:${PORT}/v1"
data["preferredForRemoteVscode"] = "lan"
data["active"] = "${chosen}"
p.write_text(json.dumps(data, indent=2) + "\n")
PY

echo ""
echo "RECOMMENDED_BASE_URL=${chosen}"
echo "Wrote ${ACTIVE}"
echo ""
echo "==== Paste into Cline (OpenAI Compatible) ===="
echo "Base URL : ${chosen}"
echo "API Key  : EMPTY"
echo "Model ID : Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8"
echo "============================================="

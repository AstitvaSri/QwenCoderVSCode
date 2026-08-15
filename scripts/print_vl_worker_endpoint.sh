#!/usr/bin/env bash
# Print Qwen3-VL worker URLs + device mode reference (port 18767).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PORT="${PORT:-18767}"
CODER_PORT="${CODER_PORT:-18765}"

LAN_IP="$(
  ip -4 -o addr show scope global 2>/dev/null \
    | awk '$2 !~ /^(docker0|br-|veth|virbr|ztc)/ { split($4,a,"/"); print a[1]; exit }'
)"
LAN_IP="${LAN_IP:-127.0.0.1}"

LOCAL_URL="http://127.0.0.1:${PORT}"
LAN_URL="http://${LAN_IP}:${PORT}"
CODER_LOCAL="http://127.0.0.1:${CODER_PORT}/v1"
CODER_LAN="http://${LAN_IP}:${CODER_PORT}/v1"

BACKEND="unknown"
DEVICE_MODE="unknown"
HEALTH_JSON="$(curl -fsS --max-time 2 "${LOCAL_URL}/health" 2>/dev/null || true)"
if [[ -n "${HEALTH_JSON}" ]]; then
  read -r BACKEND DEVICE_MODE <<< "$(HEALTH_JSON="${HEALTH_JSON}" python3 - <<'PY'
import json, os
try:
    d = json.loads(os.environ["HEALTH_JSON"])
    print(d.get("backend", "unknown"), d.get("device_mode", "unknown"))
except Exception:
    print("unknown unknown")
PY
)"
fi

mkdir -p "${ROOT}/vscode"
cat > "${ROOT}/vscode/endpoint-vl-worker.json" <<EOF
{
  "description": "Qwen3-VL HTTP worker for Coder vision delegation.",
  "stack": "qwen3-vl-worker",
  "service": "qwen_vl_cpu_worker",
  "port": ${PORT},
  "modelId": "Qwen/Qwen3-VL-8B-Instruct",
  "detectedAt": "$(date -Iseconds)",
  "liveProbe": {
    "backend": "${BACKEND}",
    "device_mode": "${DEVICE_MODE}"
  },
  "urls": {
    "localhost": "${LOCAL_URL}",
    "lan": "${LAN_URL}",
    "health": "${LOCAL_URL}/health",
    "vision": "${LOCAL_URL}/v1/vision"
  },
  "coderUrls": {
    "localhost": "${CODER_LOCAL}",
    "lan": "${CODER_LAN}"
  },
  "envVars": {
    "QWEN_VL_WORKER_URL": "${LOCAL_URL}",
    "QWEN_CODER_URL": "${CODER_LOCAL}",
    "QWEN_VL_DEVICE_MODE": "1=gpu 2=mixed 3=cpu",
    "QWEN_VL_GPU_GB": "4",
    "QWEN_VL_MAX_NEW_TOKENS": "4096"
  },
  "start": {
    "interactive": "bash serve-vl-worker.sh",
    "gpu": "./run.sh qwen_vl_cpu_worker.py serve --device-mode gpu",
    "cpu": "./run.sh qwen_vl_cpu_worker.py serve --device-mode cpu --no-prompt"
  },
  "deviceModes": {
    "1_gpu": "~17 GB VRAM, stop Coder first, fastest",
    "2_mixed": "partial GPU+CPU, can run beside Coder",
    "3_cpu": "default, ~32 GB RAM, slow, Coder keeps GPU"
  },
  "notes": [
    "See vscode/vl-worker-modes.json for full reference.",
    "Bridge: ./run.sh qwen_coder_vl_agent.py (--demo | --demo-refine)",
    "GPU mode and Coder vLLM are mutually exclusive on one GPU.",
    "Remote: HOST=0.0.0.0 bash serve-vl-worker.sh",
    "Tunnels: -L 18765 (Coder) and -L 18767 (VL worker)"
  ]
}
EOF

echo "Qwen3-VL worker endpoints"
echo "  Local:  ${LOCAL_URL}  (live: backend=${BACKEND} mode=${DEVICE_MODE})"
echo "  LAN:    ${LAN_URL}"
echo "  Coder:  ${CODER_LOCAL}"
echo "Wrote:    ${ROOT}/vscode/endpoint-vl-worker.json"
echo ""
echo "Start (interactive 1/2/3 menu):  bash serve-vl-worker.sh"
echo "Probe:"
for url in "${LOCAL_URL}/health" "${LAN_URL}/health"; do
  if curl -fsS --max-time 2 "${url}" >/dev/null; then
    echo "  OK   ${url}"
  else
    echo "  DOWN ${url}"
  fi
done

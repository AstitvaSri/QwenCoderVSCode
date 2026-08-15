#!/usr/bin/env bash
# Print reachable vLLM base URLs for VS Code / Cline / Continue.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PORT="${PORT:-18765}"

# Pick a primary LAN IPv4 (skip docker0 / common virtual bridges when possible).
LAN_IP="$(
  ip -4 -o addr show scope global 2>/dev/null \
    | awk '
      $2 ~ /^(docker0|br-|veth|virbr|ztc)/ { next }
      {
        split($4, a, "/");
        print a[1];
        exit
      }
    '
)"
if [[ -z "${LAN_IP}" ]]; then
  LAN_IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
fi

LOCAL_URL="http://127.0.0.1:${PORT}/v1"
LAN_URL="http://${LAN_IP}:${PORT}/v1"

mkdir -p "${ROOT}/vscode"
cat > "${ROOT}/vscode/endpoint.json" <<EOF
{
  "description": "Canonical API endpoints for Cline / Continue / curl. Server binds 0.0.0.0 (all interfaces).",
  "port": ${PORT},
  "modelId": "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8",
  "apiKey": "EMPTY",
  "listenHost": "0.0.0.0",
  "detectedAt": "$(date -Iseconds)",
  "urls": {
    "localhost": "${LOCAL_URL}",
    "lan": "${LAN_URL}"
  },
  "preferredForRemoteVscode": "lan",
  "notes": [
    "Use urls.lan from any VS Code on the LAN/VPN.",
    "Use urls.localhost only on the GPU host or inside Remote-SSH to the GPU host.",
    "vLLM has no API auth — keep port ${PORT} off the public internet."
  ]
}
EOF

echo "Local:  ${LOCAL_URL}"
echo "LAN:    ${LAN_URL}"
echo "Wrote:  ${ROOT}/vscode/endpoint.json"
echo ""
echo "Probe:"
for url in "${LOCAL_URL%/v1}" "${LAN_URL%/v1}"; do
  if curl -fsS --max-time 2 "${url}/v1/models" >/dev/null; then
    echo "  OK  ${url}/v1"
  else
    echo "  DOWN ${url}/v1"
  fi
done

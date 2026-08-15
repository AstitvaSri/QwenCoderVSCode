#!/usr/bin/env bash
# Probe ALL candidate vLLM URLs and report which are available.
# Sandbox-aware: if curl to localhost is blocked but `vllm serve` is running,
# report UP_VIA_PROCESS so VS Code/Copilot do not falsely say "down".
#
# Usage:
#   bash scripts/is_vllm_up.sh
set -u

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PORT:-18765}"
STATUS_FILE="${ROOT}/vscode/VLLM_STATUS.txt"
JSON_FILE="${ROOT}/vscode/VLLM_STATUS.json"
MATRIX_FILE="${ROOT}/vscode/VLLM_URL_MATRIX.txt"
mkdir -p "${ROOT}/vscode" "${ROOT}/TEMP"

LAN_IP="$(
  ip -4 -o addr show scope global 2>/dev/null \
    | awk '$2 !~ /^(docker0|br-|veth|virbr|ztc)/ { split($4,a,"/"); print a[1]; exit }'
)"
LAN_IP="${LAN_IP:-10.1.72.103}"

CURL=(curl -fsS --max-time 3 --noproxy '*')

CANDIDATES=(
  "http://127.0.0.1:${PORT}/v1"
  "http://localhost:${PORT}/v1"
  "http://${LAN_IP}:${PORT}/v1"
  "http://0.0.0.0:${PORT}/v1"
)

if [[ -f "${ROOT}/vscode/endpoint.json" ]]; then
  extra="$(python3 -c 'import json,sys
try:
  d=json.load(open(sys.argv[1]))
  for v in (d.get("urls") or {}).values():
    if isinstance(v,str) and v: print(v.rstrip("/"))
except Exception:
  pass
' "${ROOT}/vscode/endpoint.json" 2>/dev/null || true)"
  while IFS= read -r line; do
    [[ -n "${line}" ]] && CANDIDATES+=("${line}")
  done <<< "${extra}"
fi

for arg in "$@"; do
  [[ -z "${arg}" ]] && continue
  a="${arg%/}"
  [[ "${a}" != */v1 ]] && a="${a}/v1"
  CANDIDATES+=("${a}")
done

DEDUPED=()
seen=""
for u in "${CANDIDATES[@]}"; do
  u="${u%/}"
  case " ${seen} " in
    *" ${u} "*) continue ;;
  esac
  seen="${seen} ${u}"
  DEDUPED+=("${u}")
done
CANDIDATES=("${DEDUPED[@]}")

probe_one() {
  local base="$1"
  local url="${base}/models"
  local body code model err
  body="$(mktemp "${ROOT}/TEMP/vllm_probe.XXXXXX")"
  err="$(mktemp "${ROOT}/TEMP/vllm_probe_err.XXXXXX")"
  code="$("${CURL[@]}" -w '%{http_code}' -o "${body}" "${url}" 2>"${err}" || echo "000")"
  model=""
  if [[ "${code}" == "200" ]]; then
    model="$(python3 -c 'import json,sys
try:
  d=json.load(open(sys.argv[1])); print(d.get("data",[{}])[0].get("id",""))
except Exception:
  print("")
' "${body}" 2>/dev/null || true)"
  fi
  # Capture a short error hint for sandbox detection
  local hint
  hint="$(tr '\n' ' ' <"${err}" | head -c 120)"
  rm -f "${body}" "${err}"
  printf '%s\t%s\t%s\t%s\n' "${code}" "${base}" "${model}" "${hint}"
}

find_vllm_process() {
  ps aux 2>/dev/null | grep -E '[v]llm serve' | head -1 || true
}

# /proc/net/tcp port is big-endian hex
port_hex="$(printf '%04X' "${PORT}")"
find_proc_listen() {
  # Returns lines if PORT appears in listening sockets via /proc (works in many sandboxes).
  if [[ -r /proc/net/tcp ]]; then
    awk -v p=":${port_hex}" 'NR>1 { split($2,a,":"); if (toupper(":" a[2])==toupper(p) && $4=="0A") print $0 }' /proc/net/tcp 2>/dev/null || true
  fi
  if [[ -r /proc/net/tcp6 ]]; then
    awk -v p=":${port_hex}" 'NR>1 { split($2,a,":"); if (toupper(":" a[2])==toupper(p) && $4=="0A") print $0 }' /proc/net/tcp6 2>/dev/null || true
  fi
}

echo "Probing ${#CANDIDATES[@]} candidate base URLs (port ${PORT})..."
echo "NOTE: For a trustworthy HTTP check, run this in the VS Code Integrated Terminal"
echo "      (or a normal SSH tty), NOT in a sandboxed agent/tool shell."
echo ""

UP_URLS=()
UP_MODELS=()
MATRIX="code	base_url	model	hint"$'\n'
CURL_ERRORS=0
CURL_ATTEMPTS=0

while IFS=$'\t' read -r code base model hint; do
  MATRIX+="${code}	${base}	${model}	${hint}"$'\n'
  CURL_ATTEMPTS=$((CURL_ATTEMPTS + 1))
  if [[ "${code}" == "200" ]]; then
    echo "UP   ${base}   model=${model:-unknown}"
    UP_URLS+=("${base}")
    UP_MODELS+=("${model}")
  else
    echo "DOWN ${base}   http=${code}   ${hint}"
    CURL_ERRORS=$((CURL_ERRORS + 1))
  fi
done < <(
  for u in "${CANDIDATES[@]}"; do
    probe_one "${u}"
  done
)

PROC="$(find_vllm_process)"
PROC_LISTEN="$(find_proc_listen | head -3 | tr '\n' ' ')"
SS_LISTEN="$(ss -ltn 2>/dev/null | grep -E ":${PORT}\\s" || true)"

SANDBOX_SUSPECT=0
if [[ ${#UP_URLS[@]} -eq 0 && -n "${PROC}" ]]; then
  SANDBOX_SUSPECT=1
fi
if [[ ${#UP_URLS[@]} -eq 0 && -n "${PROC_LISTEN}" ]]; then
  SANDBOX_SUSPECT=1
fi
# Classic sandbox symptom: connection refused to 127.0.0.1 while process exists
if [[ ${#UP_URLS[@]} -eq 0 && "${MATRIX}" == *"Connection refused"* && -n "${PROC}" ]]; then
  SANDBOX_SUSPECT=1
fi

pick_best() {
  local u
  for u in "${UP_URLS[@]}"; do
    [[ "${u}" == "http://127.0.0.1:${PORT}/v1" ]] && { echo "${u}"; return; }
  done
  for u in "${UP_URLS[@]}"; do
    [[ "${u}" == "http://${LAN_IP}:${PORT}/v1" ]] && { echo "${u}"; return; }
  done
  for u in "${UP_URLS[@]}"; do
    [[ "${u}" == "http://localhost:${PORT}/v1" ]] && { echo "${u}"; return; }
  done
  if [[ ${#UP_URLS[@]} -gt 0 ]]; then
    echo "${UP_URLS[0]}"
  fi
}

BEST="$(pick_best || true)"
MODEL_ID="Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8"
STATUS="DOWN"
NOTE=""

if [[ -n "${BEST}" ]]; then
  STATUS="UP"
elif [[ "${SANDBOX_SUSPECT}" -eq 1 ]]; then
  STATUS="UP_VIA_PROCESS"
  BEST="http://127.0.0.1:${PORT}/v1"
  NOTE="curl probes failed but vllm serve process is running (likely sandbox blocked localhost). Treat as UP for Cline using ${BEST} or LAN http://${LAN_IP}:${PORT}/v1"
  echo ""
  echo "WARN: HTTP probes all failed, but vLLM process is running."
  echo "      This usually means the shell is SANDBOXED and cannot open localhost."
  echo "      Treating server as UP_VIA_PROCESS."
  echo "      process: ${PROC}"
  [[ -n "${PROC_LISTEN}" ]] && echo "      /proc listen: ${PROC_LISTEN}"
fi

if [[ ${#UP_MODELS[@]} -gt 0 && -n "${UP_MODELS[0]:-}" ]]; then
  MODEL_ID="${UP_MODELS[0]}"
fi

printf '%s' "${MATRIX}" > "${MATRIX_FILE}"

{
  echo "timestamp=$(date -Iseconds)"
  echo "status=${STATUS}"
  echo "base_url=${BEST}"
  echo "up_count=${#UP_URLS[@]}"
  echo "up_urls=${UP_URLS[*]}"
  echo "sandbox_suspect=${SANDBOX_SUSPECT}"
  echo "note=${NOTE}"
  echo "model_id=${MODEL_ID}"
  echo "port=${PORT}"
  echo "lan_ip=${LAN_IP}"
  echo "listen_ss=${SS_LISTEN:-none}"
  echo "listen_proc=${PROC_LISTEN:-none}"
  echo "process=${PROC:-none}"
  echo "matrix_file=${MATRIX_FILE}"
  echo ""
  echo "URL matrix:"
  printf '%s' "${MATRIX}"
  echo ""
  echo "For Cline OpenAI Compatible:"
  echo "  Base URL : ${BEST:-http://127.0.0.1:${PORT}/v1}"
  echo "  API Key  : EMPTY"
  echo "  Model ID : ${MODEL_ID}"
  echo ""
  if [[ "${STATUS}" == "UP" || "${STATUS}" == "UP_VIA_PROCESS" ]]; then
    echo "VERDICT: VLLM_IS_UP"
    if [[ "${STATUS}" == "UP_VIA_PROCESS" ]]; then
      echo "VERDICT_DETAIL: UP_VIA_PROCESS_SANDBOX"
      echo "ACTION: Do NOT restart the server. Configure Cline with Base URL above."
      echo "ACTION: Re-run this script in an unsandboxed terminal if you need HTTP proof:"
      echo "        (outside Cursor sandbox / normal SSH tty) bash scripts/is_vllm_up.sh"
    fi
  else
    echo "VERDICT: VLLM_IS_DOWN"
    echo "ACTION: cd ${ROOT} && bash serve-agent.sh"
  fi
} | tee "${STATUS_FILE}"

python3 - <<PY
import json
from pathlib import Path
up = """${UP_URLS[*]}""".split()
status = "${STATUS}"
best = "${BEST}" or None
data = {
  "ok": status in ("UP", "UP_VIA_PROCESS"),
  "status": status,
  "baseUrl": best,
  "upUrls": up,
  "upCount": len(up),
  "sandboxSuspect": ${SANDBOX_SUSPECT} == 1,
  "note": """${NOTE}""",
  "port": int("${PORT}"),
  "lanIp": "${LAN_IP}",
  "modelId": "${MODEL_ID}",
  "apiKey": "EMPTY",
  "process": """${PROC}"""[:300],
  "cline": {
    "apiProvider": "openai-compatible",
    "baseUrl": best or f"http://127.0.0.1:${PORT}/v1",
    "apiKey": "EMPTY",
    "modelId": "${MODEL_ID}",
  },
}
Path("${JSON_FILE}").write_text(json.dumps(data, indent=2) + "\n")
if data["ok"]:
  Path("${ROOT}/vscode/active_endpoint.json").write_text(json.dumps({
    "ok": True,
    "recommendedBaseUrl": data["cline"]["baseUrl"],
    "apiKey": "EMPTY",
    "modelId": data["modelId"],
    "status": status,
    "sandboxSuspect": data["sandboxSuspect"],
    "source": "scripts/is_vllm_up.sh",
    "cline": data["cline"],
  }, indent=2) + "\n")
PY

echo "Wrote ${STATUS_FILE}"
echo "Wrote ${JSON_FILE}"
echo "Wrote ${MATRIX_FILE}"

if [[ "${STATUS}" == "UP" || "${STATUS}" == "UP_VIA_PROCESS" ]]; then
  exit 0
fi
exit 1

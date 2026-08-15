# VS Code setup todo — local Qwen3-Coder agent (+ optional Qwen3-VL bridge)

**New machine?** Start with [installation.md](./installation.md), then use this checklist in VS Code.

This configures VS Code to use the **local vLLM** OpenAI-compatible endpoint as a full coding agent (read/edit files, terminal, review code).

**Optional:** run **Qwen3-Coder (GPU vLLM)** and **Qwen3-VL (HTTP worker)** as separate services. Coder delegates vision via `ask_qwen_vl` in `qwen_coder_vl_agent.py`. VL worker supports **GPU / mixed / CPU** hosting (interactive menu on start). Works across **SSH tunnels** and separate machines.

---

## For github-copilot

Open this repo in VS Code → open **GitHub Copilot Chat** → paste the prompt below (or Prompt A/B if you already know the mode).

### Default prompt (auto-detect mode)

```text
Read and follow vscode_todo.md end-to-end.

CRITICAL — run probes OUTSIDE any sandbox, in the REAL VS Code Integrated Terminal:
1) Open the Terminal panel on the Remote-SSH host (Terminal → New Terminal). Do NOT use a sandboxed agent/tool shell for curl checks.
2) In that real terminal, cd to the repo root and run:
     bash scripts/is_vllm_up.sh; echo EXIT:$?; cat vscode/VLLM_STATUS.txt
3) If you can only run sandboxed commands: ask ME to paste the Integrated Terminal output. Do not conclude DOWN from sandboxed curl failures.
4) Trust only VLLM_STATUS from that real-terminal run.
5) If VERDICT is VLLM_IS_UP or UP_VIA_PROCESS: server is UP — configure Cline with base_url; do not restart.
6) Only if a real-terminal run says VLLM_IS_DOWN: start bash serve-agent.sh.

Then (also in the real terminal): bash scripts/detect_remote_ssh.sh
Report mode + RECOMMENDED_BASE_URL.
If Remote-SSH: install Cline on SSH remote (not Local); prefer http://127.0.0.1:18765/v1.
Complete every checkbox. After each phase, reply with a short status.
Ask me only when a GUI click/approval is required.
Do not invent a different model id. Do not claim vLLM is down when is_vllm_up.sh says UP.
```

### Prompt A — force **SAME_MACHINE**

```text
Read and follow vscode_todo.md end-to-end.
Deployment mode: SAME_MACHINE.
Complete every checkbox. After each phase, reply with a short status.
Ask me only when a GUI click or approval is required (Cline settings, auto-approve).
Do not skip verification. Do not invent a different base URL or model id.
```

### Prompt B — force **DIFFERENT_MACHINE** (use LAN IP; recommended for laptop VS Code)

```text
Read and follow vscode_todo.md end-to-end.
Deployment mode: DIFFERENT_MACHINE.
Use the LAN endpoint from vscode/endpoint.json (preferredForRemoteVscode=lan).
Typical base URL: http://10.1.72.103:18765/v1
Complete every checkbox. After each phase, reply with a short status.
Ask me only when a GUI click or approval is required.
Prefer LAN IP over SSH tunnel unless the LAN probe fails.
Do not invent a different model id.
```

### Prompt C — Remote-SSH into GPU (preferred when UI is on laptop, files on GPU)

```text
Read and follow vscode_todo.md end-to-end.
Deployment mode: REMOTE_SSH.
I am using VS Code Remote-SSH into the GPU host.
1) Run bash scripts/detect_remote_ssh.sh and use its RECOMMENDED_BASE_URL.
2) Ensure Cline is installed on SSH: <remote> (Extensions view → remote), not only Local.
3) Set Cline OpenAI Compatible base URL to http://127.0.0.1:18765/v1 (prefer 127.0.0.1 over localhost).
4) If that fails, use the LAN fallback from the detect script.
5) Run bash scripts/check_vllm_endpoint.sh and complete remaining checkboxes.
Ask me only for GUI approvals. Do not invent a different model id.
```

### Prompt D — **Coder + VL bridge** (multi-machine / SSH tunnels OK)

```text
Read and follow vscode_todo.md end-to-end, including "Qwen3-Coder ↔ Qwen3-VL bridge".
Goal: Qwen3-Coder (GPU vLLM) delegates vision to Qwen3-VL worker via ask_qwen_vl.

1) Run bash scripts/print_vl_worker_endpoint.sh — read vscode/endpoint-vl-worker.json and vscode/vl-worker-modes.json.
2) Ask me: coding+vision together (CPU/mixed VL) OR fast VL-only (stop Coder, VL GPU mode 1)?
3) Start services: serve-agent.sh (Coder) and/or bash serve-vl-worker.sh (VL — pick 1/2/3 at prompt).
4) Set QWEN_CODER_URL + QWEN_VL_WORKER_URL on the bridge runner host.
5) Run ./run.sh qwen_coder_vl_agent.py --demo (or --demo-refine for two-pass).
6) Document SSH tunnels if multi-machine.

Do not upgrade pip/conda without asking. GPU mode 1 and Coder cannot both use the full GPU.
```

Refresh URLs anytime: `bash scripts/detect_remote_ssh.sh` or `bash scripts/print_endpoint.sh`  
VL worker URLs: `bash scripts/print_vl_worker_endpoint.sh`

---

## If Copilot/VS Code keeps saying “vLLM is down”

**Authoritative check — REAL Integrated Terminal only (not sandboxed agent shell):**

```bash
# In VS Code: Terminal → New Terminal (Remote-SSH host)
cd <repo-root>   # e.g. ~/QwenCoderVSCode
bash scripts/is_vllm_up.sh; echo EXIT:$?
cat vscode/VLLM_STATUS.txt
cat vscode/VLLM_URL_MATRIX.txt
```

If Copilot/Cursor runs commands in a sandbox, those curl results are untrustworthy. Re-run the same commands in the Terminal panel, or paste that output back into chat.

`is_vllm_up.sh` tries **all** of these (and any extras in `vscode/endpoint.json`):

- `http://127.0.0.1:18765/v1`
- `http://localhost:18765/v1`
- `http://<lan-ip>:18765/v1` (currently `10.1.72.103`)
- `http://0.0.0.0:18765/v1`

Then picks the best working one (`127.0.0.1` > LAN > `localhost`).

- `VERDICT: VLLM_IS_UP` → at least one URL works. Use `base_url` / `up_urls`. **Stop saying it is down.**
- `VERDICT: VLLM_IS_DOWN` → every candidate failed → start: `bash serve-agent.sh`

Common false “down” reports from agents:

| Mistake | Reality |
|---------|---------|
| **Running the check inside a sandbox** | Sandbox blocks localhost curl → fake DOWN. `is_vllm_up.sh` then reports **`UP_VIA_PROCESS`** if `vllm serve` is running — treat as UP |
| Checking port `8000` | We use **`18765`** |
| Checking `/models` | Correct path is **`/v1/models`** |
| Using `localhost` only / proxy | Use `curl --noproxy '*'` or `is_vllm_up.sh` |
| Cline on Local while window is Remote-SSH | Install Cline on **SSH remote** |
| Treating conda/`detect_remote_ssh` failure as server down | Server may still be up — trust `is_vllm_up.sh` |

If status is `UP_VIA_PROCESS` / `VERDICT_DETAIL: UP_VIA_PROCESS_SANDBOX`:

- **Do not** restart vLLM
- Configure Cline with `http://127.0.0.1:18765/v1` (Remote-SSH) or `http://10.1.72.103:18765/v1` (laptop)
- Optionally re-run `bash scripts/is_vllm_up.sh` in a normal SSH terminal (not a sandboxed agent shell) for HTTP 200 proof

Right now on the GPU host the API returns HTTP 200 for:

- `http://127.0.0.1:18765/v1`
- `http://10.1.72.103:18765/v1`

---

## Remote-SSH mode (fix “can't detect vLLM”)

When the green/remote indicator says **SSH: \<gpu-host\>**, extensions and the integrated terminal run **on the GPU**. Detection failures are usually one of these:

| Cause | Fix |
|-------|-----|
| Cline installed only on **Local** | Extensions → search Cline → cloud/gear → **Install in SSH: \<host\>** |
| Base URL points at laptop LAN wrongly | Use `http://127.0.0.1:18765/v1` inside Remote-SSH |
| `localhost` resolves to IPv6 `::1` | Use **`127.0.0.1`**, not `localhost` |
| HTTP proxy intercepts loopback | Workspace sets `http.proxySupport=off`; re-run detect script |
| vLLM not running on GPU | `bash serve-agent.sh` on the GPU host |
| Wrong `/v1` path | Base URL must be exactly `http://127.0.0.1:18765/v1` |

### Remote-SSH checklist (Copilot must do in order)

- [ ] Confirm remote window: status bar shows SSH / remote host
- [ ] Integrated terminal: `hostname` and `pwd` are on the GPU host (or your chosen backend machine)
- [ ] Run `bash scripts/detect_remote_ssh.sh` → must print `RECOMMENDED_BASE_URL=...` and `ok: true` in `vscode/active_endpoint.json`
- [ ] Install **Cline** into **SSH: remote** (repeat for Continue if used)
- [ ] Cline → OpenAI Compatible:
  - Base URL = value from `vscode/active_endpoint.json` → `recommendedBaseUrl` (normally `http://127.0.0.1:18765/v1`)
  - API Key = `EMPTY`
  - Model = `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8`
- [ ] Reload remote window after extension install
- [ ] Cline smoke: ask it to `curl --noproxy '*' http://127.0.0.1:18765/v1/models` via terminal tool
- [ ] If still failing: try Base URL `http://10.1.72.103:18765/v1` (LAN) as fallback inside the same remote window

### Detect SAME_MACHINE vs DIFFERENT_MACHINE

Copilot/the agent does **not** magically know. Either the user states the mode, or Copilot **infers** it with these checks and prints the decision.

Run in the VS Code integrated terminal:

```bash
echo "hostname=$(hostname)"
echo "uname=$(uname -a)"
echo "pwd=$(pwd)"
echo "workspace_has_serve=$(test -f serve-agent.sh && echo yes || echo no)"
echo "conda_env=$(source scripts/activate_env.sh && echo yes || echo no)"
echo "vllm_local=$(curl -fsS --max-time 2 http://127.0.0.1:18765/v1/models >/dev/null && echo yes || echo no)"
echo "vscode_remote=${VSCODE_IPC_HOOK_CLI:-}${SSH_CONNECTION:+ ssh_connection_set}"
# Remote-SSH often sets these:
env | rg -n '^(VSCODE_AGENT_FOLDER|SSH_CONNECTION|REMOTE_CONTAINERS|VSCODE_SSH)=' || true
```

**Infer SAME_MACHINE** if most of these are true:

- Workspace path is `<repo-root>` (this clone of QwenCoderVSCode on the GPU filesystem)
- `source scripts/activate_env.sh` succeeds (conda env `qwen3-coder`)
- `serve-agent.sh` exists in the workspace
- `http://127.0.0.1:18765/v1/models` works **without** needing an SSH tunnel you started on a laptop
- Optional: you are already in a VS Code **Remote-SSH** window attached to the GPU host (still SAME_MACHINE networking)

**Infer DIFFERENT_MACHINE** if most of these are true:

- `scripts/activate_env.sh` cannot find conda env `qwen3-coder` (run `bash setup.sh`)
- Repo path looks like a laptop clone (`/Users/...`, `C:\...`, `/home/<laptop-user>/...` without terraDrive)
- Local `:18765` fails until/unless a tunnel exists
- User says they develop on a laptop and the GPU is elsewhere

**If ambiguous:** ask the user one question:

> Are you running VS Code on the GPU host (or Remote-SSH into it), or on a separate laptop/PC?

Then set `Deployment mode: SAME_MACHINE` or `DIFFERENT_MACHINE` and continue.

### After Copilot finishes setup — first task for **Cline** (not Copilot)

```text
You are using the local Qwen endpoint. Explore this repo briefly, then:
1) Run bash scripts/check_vllm_endpoint.sh and summarize.
2) Explain in 5 bullets how serve-agent.sh + Cline split model vs tools.
3) Do not modify any files unless I approve.
```

---

## Same machine vs different machine (how to handle)

vLLM listens on **`0.0.0.0:18765`** on the GPU host (all interfaces). Canonical URLs are in `vscode/endpoint.json` (regenerate with `bash scripts/print_endpoint.sh`).

| Mode | Where VS Code / Cline runs | How to reach the model |
|------|----------------------------|------------------------|
| **SAME_MACHINE** / **Remote-SSH into GPU** | Process runs on GPU host | `http://127.0.0.1:18765/v1` (LAN also works) |
| **DIFFERENT_MACHINE** (laptop-local VS Code) | Process runs on laptop | **`http://10.1.72.103:18765/v1`** (LAN) — preferred |
| DIFFERENT_MACHINE fallback | Laptop cannot route to LAN IP | SSH tunnel: `ssh -N -L 18765:127.0.0.1:18765 user@gpu` then `127.0.0.1` |

### Important: VS Code “via SSH” is ambiguous

- **VS Code Remote-SSH** → extensions/terminal run **on the GPU**. `127.0.0.1:18765` should work **if the server is running**. A failure here usually means vLLM is down, not “wrong machine”.
- **Local VS Code on a laptop** + separate SSH session → Cline runs **on the laptop**. `127.0.0.1` points at the laptop, **not** the GPU. Use the **LAN URL** below.

### LAN endpoint (accessible from other machines on the network)

Current GPU LAN IP: **`10.1.72.103`**

| Use from | Base URL |
|----------|----------|
| Any VS Code on the LAN/VPN | `http://10.1.72.103:18765/v1` |
| Only on GPU host / Remote-SSH | `http://127.0.0.1:18765/v1` |

```bash
# On GPU host: refresh IP + probe
bash scripts/print_endpoint.sh

# From laptop (no tunnel needed if LAN routing works)
curl -fsS http://10.1.72.103:18765/v1/models | head
```

**Security:** vLLM has **no API key auth**. Keep port `18765` on LAN/VPN only; do not port-forward it to the public internet. If a host firewall blocks it, allow TCP `18765` from your LAN/VPN CIDR.

### SAME_MACHINE checklist (Copilot)

- [ ] Confirm Integrated Terminal can see repo root (`pwd` = `<repo-root>`)
- [ ] Confirm `bash scripts/check_vllm_endpoint.sh` works **without** SSH
- [ ] Cline/Continue base URL = `http://127.0.0.1:18765/v1` (not a remote hostname)
- [ ] No SSH tunnel needed

### DIFFERENT_MACHINE checklist (Copilot)

**On the GPU host (user or remote terminal):**

- [ ] `bash serve-agent.sh` is running and stays up
- [ ] Firewall allows SSH to the GPU host (port 22 or your SSH port)
- [ ] Do **not** require opening 18765 to the public internet

**On the VS Code machine:**

- [ ] Start a persistent SSH tunnel in a dedicated terminal (leave it open):

```bash
ssh -N -L 18765:127.0.0.1:18765 <user>@<gpu-host>
```

Optional (background + exit-safe):

```bash
ssh -fN -L 18765:127.0.0.1:18765 <user>@<gpu-host>
```

- [ ] Verify tunnel: on the **VS Code machine**

```bash
curl -s http://127.0.0.1:18765/v1/models | head
```

- [ ] Open the project in VS Code either as:
  - **Remote-SSH** into the GPU host (then treat as SAME_MACHINE for paths), **or**
  - Local clone/copy of the repo on the laptop (extensions install on the laptop; model still via tunnel)
- [ ] Cline/Continue base URL remains `http://127.0.0.1:18765/v1` (tunnel makes local port work)
- [ ] If using a **local laptop clone**, repo path will differ — ask the user for the local workspace root
- [ ] If using **VS Code Remote-SSH** into the GPU host, open `<repo-root>` on the remote — you usually **do not need** the laptop-side tunnel (Remote-SSH runs terminal on the GPU)

#### Prefer this when possible (DIFFERENT_MACHINE, simplest)

1. Install [VS Code Remote - SSH](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-ssh)
2. Connect to `<user>@<gpu-host>`
3. Open folder `<repo-root>` on the remote
4. Treat remaining phases as **SAME_MACHINE** (server and editor share the GPU host network namespace)
5. Still install Cline/Continue **in the Remote SSH window** (extensions are remote-scoped)

#### Laptop-local VS Code + tunnel (when Remote-SSH is not an option)

1. GPU: `serve-agent.sh` running  
2. Laptop: SSH tunnel as above  
3. Laptop: open your local checkout of this repo  
4. Install Cline/Continue locally  
5. Point them at `http://127.0.0.1:18765/v1`  
6. Health check from laptop: `curl http://127.0.0.1:18765/v1/models` (the repo’s `scripts/check_vllm_endpoint.sh` only works if that script + conda env exist on the laptop; otherwise curl is enough)

---

## Qwen3-Coder ↔ Qwen3-VL bridge (multi-machine / SSH)

Coder and VL are **two separate HTTP services**. Cline talks to Coder vLLM directly; **vision delegation** uses `qwen_coder_vl_agent.py`: Coder calls `ask_qwen_vl` → bridge POSTs to VL worker `:18767` → result returns to Coder.

```text
┌──────────────────────┐   OpenAI /v1/chat   ┌─────────────────────────┐
│ qwen_coder_vl_agent  │ ──────────────────► │ Qwen3-Coder vLLM :18765 │
│ (orchestrator)       │ ◄────────────────── │ GPU — serve-agent.sh    │
└──────────┬───────────┘                     └─────────────────────────┘
           │ POST /v1/vision  {instruction, image_path}
           ▼
┌──────────────────────┐
│ Qwen3-VL worker      │  Transformers — GPU / mixed / CPU
│ :18767               │  bash serve-vl-worker.sh  (menu 1/2/3)
└──────────────────────┘
```

**GPU exclusivity (RTX 6000 Ada ~49 GB):** Coder vLLM (~45 GB) and VL **full GPU** mode (~17 GB) **cannot run together**. Use VL mode **3 (CPU)** or **2 (mixed)** while Coder runs, **or** stop Coder and start VL mode **1 (GPU)** for fast vision-only work.

### VL worker device modes (on `serve`)

```bash
bash serve-vl-worker.sh
# or: ./run.sh qwen_vl_cpu_worker.py serve
```

| Option | Mode | VRAM/RAM | With Coder? | Speed (typical) |
|--------|------|----------|-------------|-----------------|
| **1** | GPU | ~17 GB VRAM | **No** — stop `serve-agent.sh` | ~0.7 s (32px), ~5 s (512px) |
| **2** | Mixed | ~4 GB VRAM + CPU | Often yes (`QWEN_VL_GPU_GB=4`) | Between CPU and GPU |
| **3** | CPU | ~32 GB RAM | **Yes** (default) | ~80–400 s per image |

Non-interactive: `--device-mode gpu|mixed|cpu`, `--no-prompt`, or `QWEN_VL_DEVICE_MODE=1|2|3`.

`/health` returns `device_mode` and `backend` (`transformers-gpu|mixed|cpu`).

Reference: `vscode/vl-worker-modes.json`, `vscode/endpoint-vl-worker.json`.

**Critical:** the machine running `qwen_coder_vl_agent.py` must reach **both** Coder vLLM and VL worker URLs.

### Ports and constants (bridge stack)

| Service | Port | Default URL | Start command |
|---------|------|-------------|---------------|
| Qwen3-Coder vLLM | `18765` | `http://127.0.0.1:18765/v1` | `bash serve-agent.sh` |
| Qwen3-VL worker | `18767` | `http://127.0.0.1:18767` | `bash serve-vl-worker.sh` |
| Bridge (simple) | — | — | `./run.sh qwen_coder_vl_agent.py --demo` |
| Bridge (2-pass) | — | — | `./run.sh qwen_coder_vl_agent.py --demo-refine` |
| VL-only GPU test | — | — | stop Coder → `serve --device-mode gpu` → curl `/v1/vision` |

Canonical JSON: `vscode/endpoint-vl-worker.json` (regenerate: `bash scripts/print_vl_worker_endpoint.sh`).

Environment overrides (read by `qwen_coder_vl_agent.py`):

| Variable | Meaning |
|----------|---------|
| `QWEN_CODER_URL` | Coder vLLM OpenAI base (must end with `/v1`) |
| `QWEN_VL_WORKER_URL` | VL worker root (no `/v1`; health at `/health`) |

### Topology A — **CODER + VL together** (default for bridge)

Coder on GPU; VL worker mode **3 (CPU)** or **2 (mixed)** on same host.

```bash
cd <repo-root>   # e.g. ~/QwenCoderVSCode
bash serve-agent.sh                    # terminal 1 — Coder GPU
bash serve-vl-worker.sh                # terminal 2 — pick 3 (CPU) or 2 (mixed)
bash scripts/print_vl_worker_endpoint.sh
./run.sh qwen_coder_vl_agent.py --demo
./run.sh qwen_coder_vl_agent.py --demo-refine   # two-pass with hints
```

- [ ] Coder on `:18765`, VL `/health` shows `device_mode: cpu` or `mixed`
- [ ] Demo + refine traces in `TEMP/`

### Topology A2 — **VL-only on GPU** (fast vision, no Coder)

Stop Coder; run VL mode **1 (GPU)** for standalone vision tests.

```bash
# ensure Coder stopped (port 18765 free)
./run.sh qwen_vl_cpu_worker.py serve --device-mode gpu
curl -fsS http://127.0.0.1:18767/health   # backend: transformers-gpu
curl -fsS http://127.0.0.1:18767/v1/vision \
  -H 'Content-Type: application/json' \
  -d '{"instruction":"Describe briefly.","image_path":"TEMP/vl_test_32x32.png"}'
```

- [ ] `nvidia-smi` shows ~17 GB for VL; Coder not running
- [ ] Inference under ~10 s for 512px images

### Topology B — **CODER_GPU_VL_REMOTE** (different machines, LAN)

| Machine | Role | Bind | Reachability |
|---------|------|------|--------------|
| GPU host | Coder vLLM | `0.0.0.0:18765` | LAN `http://10.1.72.103:18765/v1` |
| CPU box (or second host) | VL worker | `0.0.0.0:18767` | LAN `http://<cpu-ip>:18767` |

**On CPU box:**

```bash
cd /path/to/QwenCoderVSCode   # same repo clone + conda env
HOST=0.0.0.0 ./run.sh qwen_vl_cpu_worker.py serve --device-mode cpu --no-prompt
```

**On GPU host (where you run the bridge):**

```bash
export QWEN_CODER_URL=http://127.0.0.1:18765/v1
export QWEN_VL_WORKER_URL=http://<cpu-box-lan-ip>:18767
./run.sh qwen_coder_vl_agent.py --demo
```

- [ ] Firewall allows GPU ↔ CPU on TCP `18767` (VL worker) within LAN/VPN
- [ ] Do **not** expose `18767` to the public internet (no auth)
- [ ] `curl http://<cpu-ip>:18767/health` works **from the GPU host**

### Topology C — **LAPTOP_TUNNELS** (VS Code on laptop, backends remote)

Use when the integrated terminal or bridge runs on a **laptop** and both services are remote. Open **two SSH forwards** (can be one SSH session with multiple `-L`):

```bash
# Laptop terminal — leave running (replace user@gpu-host and user@cpu-box)
ssh -N \
  -L 18765:127.0.0.1:18765 user@gpu-host \
  -L 18767:127.0.0.1:18767 user@cpu-box
```

If Coder and VL worker are on the **same** remote host:

```bash
ssh -N -L 18765:127.0.0.1:18765 -L 18767:127.0.0.1:18767 user@gpu-host
```

**Verify from laptop:**

```bash
curl -fsS http://127.0.0.1:18765/v1/models | head
curl -fsS http://127.0.0.1:18767/health
```

**Run bridge on laptop** (needs repo + conda env locally, or Remote-SSH to a host that has both tunnels):

```bash
export QWEN_CODER_URL=http://127.0.0.1:18765/v1
export QWEN_VL_WORKER_URL=http://127.0.0.1:18767
./run.sh qwen_coder_vl_agent.py --demo
```

- [ ] Both tunnels up before bridge run
- [ ] Cline on laptop: base URL `http://127.0.0.1:18765/v1` (Coder only)
- [ ] Vision tasks: run `qwen_coder_vl_agent.py` in a terminal that has both env vars

### Topology D — **Remote-SSH + VL on laptop CPU**

VS Code Remote-SSH into GPU for Cline; VL worker runs on the **laptop** to save GPU host RAM.

1. GPU: `bash serve-agent.sh`
2. Laptop (local terminal): `HOST=127.0.0.1 ./run.sh qwen_vl_cpu_worker.py serve`
3. From GPU Remote-SSH terminal, use LAN or reverse tunnel so GPU can reach laptop worker:

```bash
# Option: on laptop, expose worker to LAN (careful — LAN only)
HOST=0.0.0.0 ./run.sh qwen_vl_cpu_worker.py serve

# On GPU Remote-SSH session:
export QWEN_CODER_URL=http://127.0.0.1:18765/v1
export QWEN_VL_WORKER_URL=http://<laptop-lan-ip>:18767
./run.sh qwen_coder_vl_agent.py --demo
```

Alternative: laptop → GPU reverse tunnel (`ssh -R 18767:127.0.0.1:18767 user@gpu-host`) so GPU sees `127.0.0.1:18767`.

### Bridge checklist (Copilot — any topology)

- [ ] User picked topology: ALL_ON_GPU | CODER_GPU_VL_REMOTE | LAPTOP_TUNNELS | REMOTE_SSH_VL_LAPTOP
- [ ] `bash scripts/print_vl_worker_endpoint.sh` — save `vscode/endpoint-vl-worker.json`
- [ ] Coder health: `bash scripts/check_vllm_endpoint.sh` (or curl `:18765/v1/models`)
- [ ] VL worker health: `curl -fsS "$QWEN_VL_WORKER_URL/health"` (default `http://127.0.0.1:18767/health`)
- [ ] `QWEN_CODER_URL` and `QWEN_VL_WORKER_URL` set on the **bridge runner** host
- [ ] `./run.sh scripts/make_vl_test_image.py` → `TEMP/vl_test_32x32.png`
- [ ] `./run.sh qwen_coder_vl_agent.py --demo-refine` — two VL passes with hints (optional)
- [ ] User told which SSH tunnels to keep open (if any)

### Bridge troubleshooting

| Symptom | Fix |
|---------|-----|
| `Qwen-VL worker not reachable` | `bash serve-vl-worker.sh`; check tunnel `:18767` |
| Coder connection refused | `serve-agent.sh`; tunnel `:18765` |
| Bridge slow | CPU mode ~80s+/image — use GPU mode 1 (stop Coder) or mixed |
| VL OOM on GPU mode 1 | Stop Coder first; need ~17 GB free |
| VL OOM on mixed | Lower `QWEN_VL_GPU_GB` or use mode 3 (CPU) |
| Truncated VL answers | Default `max_new_tokens=4096`; set `QWEN_VL_MAX_NEW_TOKENS` |
| `image not found` | Repo-relative path e.g. `TEMP/vl_test_32x32.png` |
| Worker LAN unreachable | `HOST=0.0.0.0 bash serve-vl-worker.sh` |
| Cline has no vision | Cline = Coder only; use `qwen_coder_vl_agent.py` |
| Wrong port | Coder **18765**, VL **18767** |
| Pick hosting | Menu **1=GPU 2=mixed 3=CPU**; see `vscode/vl-worker-modes.json` |
| Switch Coder ↔ VL GPU | Stop one service before starting the other on full GPU |

---

## Constants (do not invent different values)

| Key | Value |
|-----|--------|
| Repo root (GPU / Remote-SSH) | `<repo-root>` (this QwenCoderVSCode clone) |
| API base URL (GPU host / Remote-SSH) | `http://127.0.0.1:18765/v1` |
| API base URL (laptop / any other machine) | `http://<gpu-lan-ip>:18765/v1` (see `vscode/endpoint.json`) |
| API key | `EMPTY` (any non-empty string is fine) |
| Model id | `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8` |
| Primary agent extension | **Cline** (`saoudrizwan.claude-dev`) |
| Secondary (optional) | **Continue** (`Continue.continue`) |
| GPU serve script | `bash serve-agent.sh` (from repo root; auto-activates `qwen3-coder`) |
| Health check | `bash scripts/check_vllm_endpoint.sh` |
| Conda env | `qwen3-coder` (auto-detected by `scripts/activate_env.sh`; create with `bash setup.sh`) |
| Temp dir | Repo-local `TEMP/` (scripts set `TMPDIR`; do **not** use `/tmp`) |
| Port (Coder vLLM) | `18765` (not 8000) |
| Port (VL worker) | `18767` |
| VL worker start | `bash serve-vl-worker.sh` (menu 1/2/3) |
| VL worker health | `http://127.0.0.1:18767/health` → `device_mode`, `backend` |
| VL device modes | `vscode/vl-worker-modes.json` |
| VL max tokens | `4096` default (`QWEN_VL_MAX_NEW_TOKENS`) |
| Bridge script | `./run.sh qwen_coder_vl_agent.py` (`--demo`, `--demo-refine`) |
| VL worker config | `vscode/endpoint-vl-worker.json` |
| Env: Coder URL | `QWEN_CODER_URL` |
| Env: VL worker URL | `QWEN_VL_WORKER_URL` |
| Env: VL device | `QWEN_VL_DEVICE_MODE=1|2|3` or `gpu|mixed|cpu` |
| Env: mixed GPU slice | `QWEN_VL_GPU_GB=4` |
| VL model | `Qwen/Qwen3-VL-8B-Instruct` |

---

## Phase 0 — Copilot operating rules

- [ ] Ask the user which mode: **SAME_MACHINE** or **DIFFERENT_MACHINE** (if not already in their prompt)
- [ ] Open the correct workspace folder (GPU path or laptop path)
- [ ] Work only from this checklist; mark items done in a short status reply after each phase
- [ ] Prefer terminal commands for installs/checks; reserve user clicks for extension UI that cannot be scripted
- [ ] Never commit `web.json` or API keys
- [ ] If vLLM is down, tell the user to start it on the GPU host with `bash serve-agent.sh` (do not pretend the agent works without it)

### Phase 0B — DIFFERENT_MACHINE only

- [ ] Confirm whether user wants **Remote-SSH into GPU** (preferred) or **laptop-local + tunnel**
- [ ] If laptop-local + tunnel: ensure SSH forward is up before Phase 1
- [ ] If Remote-SSH: connect remote window first, then continue as SAME_MACHINE networking

---

## Phase 1 — Confirm GPU endpoint (required)

### SAME_MACHINE or Remote-SSH window

Run in the integrated terminal from repo root:

```bash
bash scripts/check_vllm_endpoint.sh
```

- [ ] Command exits 0
- [ ] Output shows model id `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8`
- [ ] Tiny chat completion returns something like `pong`

### DIFFERENT_MACHINE (laptop-local + tunnel)

On the laptop:

```bash
curl -fsS http://127.0.0.1:18765/v1/models
curl -fsS http://127.0.0.1:18765/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer EMPTY" \
  -d '{"model":"Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8","messages":[{"role":"user","content":"Reply with exactly: pong"}],"max_tokens":8,"temperature":0}'
```

- [ ] Both curl commands succeed
- [ ] If they fail: fix tunnel / confirm `serve-agent.sh` on GPU; do not continue

**If health check fails on GPU/Remote-SSH:**

1. On the GPU machine:

```bash
cd <repo-root>   # e.g. ~/QwenCoderVSCode
bash serve-agent.sh
# serve-agent.sh / serve.sh source scripts/activate_env.sh and use that env's vllm
```

2. Wait until logs show `Application startup complete` / Uvicorn running
3. Re-run the health check for the active mode
4. Do not continue to Phase 2 until this passes

---

## Phase 2 — Install VS Code extensions

- [ ] Install recommended extensions from `.vscode/extensions.json`:
  - `saoudrizwan.claude-dev` (**Cline**) — primary agent
  - `Continue.continue` (**Continue**) — optional chat/autocomplete
- [ ] Reload VS Code window after install
- [ ] Verify both appear under Extensions → Installed

CLI option (if `code` is on PATH):

```bash
code --install-extension saoudrizwan.claude-dev
code --install-extension Continue.continue
```

If the shell command is `cursor` instead of `code`, use that binary the same way.

---

## Phase 3 — Configure Cline (primary coding agent)

Open the **Cline** sidebar (Cline icon in the Activity Bar).

### 3.1 API provider

- [ ] Open Cline **Settings** (gear)
- [ ] API Provider = **OpenAI Compatible** (name may appear as `OpenAI Compatible` / `openai-compatible`)
- [ ] Base URL = `http://127.0.0.1:18765/v1`
  - Important: include `/v1` (no trailing slash preferred)
- [ ] API Key = `EMPTY`
- [ ] Model ID / Model = `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8`
- [ ] Save / Done

Reference JSON (same values): `vscode/cline-openai-compatible.json`

### 3.2 Generation defaults

- [ ] Temperature ≈ `0.2` if exposed
- [ ] Max tokens / model output length ≥ `4096` (ideally `8192`)
- [ ] Context window: leave default or set near `32768` if the UI allows (matches `serve-agent.sh`)

### 3.3 Auto-approve (safe defaults)

Set initially:

| Permission | Initial value |
|------------|---------------|
| Read files | ON (ok) |
| Edit files | OFF (ask first) |
| Execute terminal commands | OFF (ask first) |
| Browser | OFF |
| MCP | OFF unless user wants it |

- [ ] Apply the table above
- [ ] Tell the user they can later enable edit/execute auto-approve after trust is established

### 3.4 Smoke test inside Cline

Start a new Cline task in this workspace:

```text
List the top-level files in this workspace using your tools, then create a tiny file
named .cline_smoke.txt containing exactly: qwen-local-ok
Do not modify any other files.
```

- [ ] Cline calls the local model (no cloud provider error)
- [ ] Cline proposes a terminal and/or write action
- [ ] After user approval, `.cline_smoke.txt` exists with `qwen-local-ok`
- [ ] Delete `.cline_smoke.txt` afterward (cleanup)

If Cline errors with connection/404/model not found:

- Re-check base URL ends with `/v1`
- Re-run Phase 1 health check
- Confirm model id is exact (copy from Constants table)

---

## Phase 4 — Configure Continue (optional but recommended)

### 4.1 Install config

- [ ] Ensure directory `~/.continue` exists
- [ ] Backup any existing `~/.continue/config.yaml` to `~/.continue/config.yaml.bak`
- [ ] Copy repo config into place:

```bash
mkdir -p ~/.continue
if [ -f ~/.continue/config.yaml ]; then cp ~/.continue/config.yaml ~/.continue/config.yaml.bak; fi
cp <repo-root>/vscode/continue.config.yaml ~/.continue/config.yaml
```

- [ ] Reload VS Code window
- [ ] Open Continue side bar → model dropdown includes **Qwen3-Coder-30B Local (vLLM)**

### 4.2 Continue smoke test

In Continue chat (Agent mode if available):

```text
Reply with pong. Then use tools to show the contents of README.md first heading only.
```

- [ ] Response comes from the local endpoint (no OpenAI.com / Anthropic key required)
- [ ] Agent can read `README.md`

---

## Phase 5 — Wire day-to-day agent workflow

Document for the user (print this summary when done):

### Daily start

1. **Coding (Cline):** `bash serve-agent.sh` on GPU host
2. **Vision bridge (optional):** `bash serve-vl-worker.sh` — pick **3 (CPU)** or **2 (mixed)** to run **with** Coder; pick **1 (GPU)** only after **stopping Coder**
3. **Switching:** Coder ↔ VL full GPU are mutually exclusive — stop one before the other
4. Networking: tunnels `-L 18765` (Coder) and `-L 18767` (VL) if remote
5. **Cline** → `http://127.0.0.1:18765/v1` for code; **`qwen_coder_vl_agent.py`** for vision
6. Tests: `--demo` (simple), `--demo-refine` (two-pass with hints)

### Good first agent prompts

- “Run the project health check script and summarize.”
- “Explain how `serve.sh` enables tool calling.”
- “Find TODO/FIXME in Python files and propose a patch (ask before applying).”
- “Add a failing unit test for X, run it, then fix the code until green.”

### Abilities map

| Ability | Provided by |
|---------|-------------|
| LLM inference | Local vLLM (`serve-agent.sh`) |
| Tool calling format | vLLM `--tool-call-parser qwen3_coder` |
| Read / search code | Cline / Continue tools |
| Edit / apply patches | Cline / Continue tools |
| Run terminal commands | Cline / Continue tools (user-approved) |
| Web search | Not in Cline by default; use repo `qwen_web_search.py` or add Tavily MCP later |
| Vision / OCR / image Q&A | `qwen_coder_vl_agent.py` → `ask_qwen_vl` → VL worker `:18767` (GPU/mixed/CPU) |
| Fast VL-only (no Coder) | Stop Coder; `serve --device-mode gpu`; curl `/v1/vision` |
| Two-pass vision refine | `qwen_coder_vl_agent.py --demo-refine` |
| Coder ↔ VL over SSH/LAN | Set `QWEN_CODER_URL` + `QWEN_VL_WORKER_URL`; see bridge topologies |

- [ ] Paste the “Daily start” + “Abilities map” into the chat reply for the user

---

## Phase 6 — Optional hardening

Only if the user asks:

- [ ] Keep edit/execute auto-approve OFF on shared machines
- [ ] Do not bind vLLM to a public IP without auth; prefer SSH tunnel
- [ ] If OOM with `MAX_MODEL_LEN=32768`, restart with `MAX_MODEL_LEN=16384 bash serve-agent.sh`
- [ ] For web search from the agent later: install a Tavily MCP server and point it at `web.json` (key already gitignored)

---

## Phase 7 — Final acceptance checklist

Copilot must verify all of the following before declaring setup complete:

- [ ] `bash scripts/check_vllm_endpoint.sh` passes
- [ ] Cline installed and set to OpenAI Compatible → local URL/model
- [ ] Cline smoke test created/deleted `.cline_smoke.txt` successfully
- [ ] Continue config installed **or** user explicitly skipped Phase 4
- [ ] User was told how to start the server daily (`serve-agent.sh`)
- [ ] Auto-approve for edits/commands left OFF unless user requested otherwise
- [ ] **If vision bridge requested:** VL worker health OK + `qwen_coder_vl_agent.py --demo` passed; user knows tunnel/env vars

### Done response template

When finished, reply with:

```text
SETUP COMPLETE
- vLLM (Coder): OK/FAIL
- Cline: configured + smoke OK/FAIL
- Continue: configured / skipped
- VL bridge (optional): OK/FAIL/skipped — topology: ...
- Next: start serve-agent.sh (+ vl worker if needed), open Cline, give it a coding task
- Vision: ./run.sh qwen_coder_vl_agent.py --demo (set QWEN_* URLs if multi-machine)
```

---

## Troubleshooting (for Copilot)

| Symptom | Fix |
|---------|-----|
| `Connection refused` | Start `serve-agent.sh` on GPU host; check tunnel |
| `404` / wrong path | Base URL must be `http://127.0.0.1:18765/v1` |
| Model not found | Exact model id from Constants table |
| Tools ignored / weird XML in chat | Server missing tool parser flags — use `serve.sh` / `serve-agent.sh` from this repo |
| OOM / server crash | Lower `MAX_MODEL_LEN` (16384 or 8192) |
| Cline uses cloud model | Re-open Cline settings; ensure provider is OpenAI Compatible local, not OpenAI/Anthropic |
| VL worker unreachable | `bash serve-vl-worker.sh`; `curl :18767/health`; check `device_mode` |
| Coder + VL GPU OOM | Only one full-GPU service at a time; use VL CPU/mixed with Coder |
| Coder OK but bridge fails vision | Run bridge from host that reaches **both** URLs; see `vscode/endpoint-vl-worker.json` |
| Two SSH tunnels needed | `-L 18765:...:18765` (Coder) and `-L 18767:...:18767` (VL worker) — same or split sessions |

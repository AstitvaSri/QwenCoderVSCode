# Installation — QwenCoderVSCode

Replicate the full **Qwen3-Coder + Qwen3-VL + VS Code / Cline** workflow on a new machine (Linux or macOS with NVIDIA GPU).

**Repository:** [github.com/AstitvaSri/QwenCoderVSCode](https://github.com/AstitvaSri/QwenCoderVSCode)

---

## 1. Prerequisites

### Hardware

| Use case | Minimum |
|----------|---------|
| **Qwen3-Coder only** (vLLM) | NVIDIA GPU with **~45 GB VRAM** (tested: RTX 6000 Ada 49 GB) |
| **Qwen3-VL GPU mode** | **~17 GB VRAM** (stop Coder while using) |
| **Qwen3-VL CPU mode** (with Coder) | **~32 GB system RAM** for VL; GPU stays with Coder |
| **Disk** | **~50 GB** free for model weights + conda env |

### Software

- **Linux** (recommended) or **macOS** with NVIDIA drivers + CUDA
- **Miniconda** or **Anaconda** ([install guide](https://docs.conda.io/en/latest/miniconda.html))
- **Git**
- **VS Code** or **Cursor** (optional but this repo is built for it)
- **Hugging Face** account (optional; speeds up gated models if needed)

### Network

- Internet for first-time model download (~30 GB Coder + ~17 GB VL)
- Hugging Face Hub access (`huggingface-cli login` if models require auth)

---

## 2. Clone the repository

```bash
git clone https://github.com/AstitvaSri/QwenCoderVSCode.git
cd QwenCoderVSCode
```

All commands below assume you are in the **repo root** (`QwenCoderVSCode/`).

---

## 3. Create the conda environment

This installs Python 3.11 and pinned packages: PyTorch 2.8 (CUDA 12.8), Transformers, vLLM **0.10.2**.

```bash
bash setup.sh
```

**Duration:** 15–45 minutes depending on bandwidth and GPU.

**What it does:**

1. Creates conda env `qwen3-coder` (from `environment.yml`)
2. Installs PyTorch + CUDA wheels
3. Installs xformers, transformers, vLLM 0.10.2
4. Verifies CUDA is visible to PyTorch

**Verify:**

```bash
source scripts/activate_env.sh
python -c "import torch, vllm; print(torch.cuda.is_available(), vllm.__version__)"
```

### Override env location (optional)

```bash
export QWEN_ENV_DIR=/path/to/your/conda/envs/qwen3-coder
source scripts/activate_env.sh
```

`scripts/activate_env.sh` also searches `~/.conda/envs/`, `~/miniconda3/envs/`, etc.

### Do not upgrade without intent

This stack is pinned to **vLLM 0.10.2**. Newer vLLM versions may break Coder serving or change VL requirements. Only upgrade after testing.

---

## 4. Download models (automatic on first serve)

Models are pulled from Hugging Face on first run:

| Model | Hugging Face ID | Approx. size |
|-------|-----------------|--------------|
| Coder | `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8` | ~30 GB |
| Vision | `Qwen/Qwen3-VL-8B-Instruct` | ~17 GB |

Optional pre-download:

```bash
source scripts/activate_env.sh
huggingface-cli download Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8
huggingface-cli download Qwen/Qwen3-VL-8B-Instruct
```

---

## 5. Start Qwen3-Coder (vLLM)

**Terminal 1** — leave running:

```bash
bash serve-agent.sh
```

- Listens on **`0.0.0.0:18765`** (LAN reachable)
- OpenAI-compatible API at `http://127.0.0.1:18765/v1`
- Model: `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8`
- Context: 32768 tokens (override with `MAX_MODEL_LEN=...`)

Wait until logs show the server is ready (`Application startup complete`).

**Health check:**

```bash
bash scripts/check_vllm_endpoint.sh
```

**Refresh endpoint JSON for VS Code:**

```bash
bash scripts/print_endpoint.sh
bash scripts/detect_remote_ssh.sh   # if using Remote-SSH
```

---

## 6. Start Qwen3-VL worker (optional vision)

**Terminal 2** — only if you need image / OCR / vision delegation:

```bash
bash serve-vl-worker.sh
```

Interactive menu:

| Key | Mode | When to use |
|-----|------|-------------|
| **1** | GPU (~17 GB VRAM) | Coder **stopped** — fastest |
| **2** | Mixed (partial GPU) | Coder running — may OOM if GPU full |
| **3** | CPU (default) | Coder running — slow but safe |

Non-interactive examples:

```bash
# CPU (runs alongside Coder)
QWEN_VL_DEVICE_MODE=3 bash serve-vl-worker.sh

# GPU (stop Coder first)
QWEN_VL_DEVICE_MODE=1 bash serve-vl-worker.sh
```

- Worker URL: `http://127.0.0.1:18767`
- Health: `curl -fsS http://127.0.0.1:18767/health`

**Refresh VL endpoint config:**

```bash
bash scripts/print_vl_worker_endpoint.sh
```

### GPU exclusivity

On a single ~49 GB GPU, **Coder (~45 GB) and VL full-GPU (~17 GB) cannot run together**. Either:

- Run Coder + VL **CPU mode (3)**, or
- Stop Coder and run VL **GPU mode (1)** for fast vision

See `vscode/vl-worker-modes.json` for details.

---

## 7. Test the stack

### Coder API smoke test

```bash
./run.sh test_api.py
```

### VL offline test (Transformers, no HTTP)

```bash
./run.sh test_qwen3_vl.py
```

### Coder ↔ VL bridge

```bash
# Ensure both services are up (terminals 1 + 2)
./run.sh scripts/make_vl_test_image.py
./run.sh qwen_coder_vl_agent.py --demo

# Two-pass refinement (longer; CPU VL can take 10+ minutes)
./run.sh qwen_coder_vl_agent.py --demo-refine
```

Environment overrides (multi-machine / tunnels):

```bash
export QWEN_CODER_URL=http://127.0.0.1:18765/v1
export QWEN_VL_WORKER_URL=http://127.0.0.1:18767
./run.sh qwen_coder_vl_agent.py --demo
```

---

## 8. VS Code / Cline setup

1. Open this folder in **VS Code** or **Cursor**
2. Open **`vscode_todo.md`** — full checklist with Copilot prompts
3. Install extensions from `.vscode/extensions.json`:
   - **Cline** (`saoudrizwan.claude-dev`) — primary agent
   - **Continue** (`Continue.continue`) — optional

### Cline settings (OpenAI Compatible)

| Field | Value |
|-------|--------|
| Base URL | `http://127.0.0.1:18765/v1` |
| API Key | `EMPTY` |
| Model ID | `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8` |

Reference: `vscode/cline-openai-compatible.json`

### Remote-SSH (laptop UI, GPU backend)

1. Connect VS Code **Remote-SSH** to the GPU host
2. Open this repo on the remote
3. In the **remote** integrated terminal:

   ```bash
   bash scripts/detect_remote_ssh.sh
   ```

4. Install **Cline on the SSH remote** (Extensions → Install in SSH: …)
5. Paste `recommendedBaseUrl` from the script into Cline

### Different machine (laptop + LAN)

1. Start `serve-agent.sh` on the GPU host
2. On laptop, use LAN URL from `bash scripts/print_endpoint.sh`  
   Example: `http://<gpu-lan-ip>:18765/v1`
3. Ensure firewall allows TCP **18765** on the LAN/VPN only

### SSH tunnels (laptop, remote backends)

```bash
ssh -N \
  -L 18765:127.0.0.1:18765 \
  -L 18767:127.0.0.1:18767 \
  user@gpu-host
```

Then point Cline at `http://127.0.0.1:18765/v1`.

Full topologies (Coder+VL bridge, multi-host): see **“Qwen3-Coder ↔ Qwen3-VL bridge”** in `vscode_todo.md`.

---

## 9. Daily workflow

```bash
# Terminal 1 — coding agent
bash serve-agent.sh

# Terminal 2 — vision (optional; pick CPU/mixed if Coder is running)
bash serve-vl-worker.sh

# VS Code: Cline uses :18765; vision tasks via bridge script
./run.sh qwen_coder_vl_agent.py --demo
```

**Helper scripts** (all from repo root):

| Script | Purpose |
|--------|---------|
| `./run.sh <script.py>` | Run Python in `qwen3-coder` env |
| `bash scripts/is_vllm_up.sh` | Authoritative vLLM up/down check |
| `bash scripts/check_vllm_endpoint.sh` | Coder chat smoke test |
| `bash scripts/detect_remote_ssh.sh` | Pick Cline base URL |
| `bash scripts/print_endpoint.sh` | Write `vscode/endpoint.json` |
| `bash scripts/print_vl_worker_endpoint.sh` | Write `vscode/endpoint-vl-worker.json` |

---

## 10. Optional: web search

```bash
cp web.json.example web.json
# Edit web.json — add Tavily API key
pip install tavily-python   # inside qwen3-coder env
./run.sh qwen_web_search.py "your question"
```

`web.json` is gitignored — never commit API keys.

---

## 11. Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `QWEN_CODER_URL` | `http://127.0.0.1:18765/v1` | Coder OpenAI API |
| `QWEN_VL_WORKER_URL` | `http://127.0.0.1:18767` | VL HTTP worker |
| `QWEN_VL_DEVICE_MODE` | interactive menu | `1`/`gpu`, `2`/`mixed`, `3`/`cpu` |
| `QWEN_VL_GPU_GB` | `4` | GPU slice for mixed mode |
| `QWEN_VL_MAX_NEW_TOKENS` | `4096` | VL generation cap |
| `MAX_MODEL_LEN` | `32768` | Coder context (serve-agent) |
| `GPU_MEM_UTIL` | `0.92` | vLLM GPU memory fraction |
| `HOST` / `PORT` | `0.0.0.0` / `18765` | Coder bind |
| `QWEN_ENV_DIR` | auto-detect | Override conda env path |

---

## 12. Troubleshooting

| Problem | Fix |
|---------|-----|
| `conda env not found` | Run `bash setup.sh` |
| CUDA not available | Reinstall drivers; re-run `setup.sh` Step 1 |
| Coder OOM | Lower `GPU_MEM_UTIL` or `MAX_MODEL_LEN` |
| VL OOM on GPU mode | Stop Coder first; need ~17 GB free |
| VL very slow | Expected on CPU mode (~80s+/image); use GPU mode 1 when Coder is off |
| Cline “connection refused” | `bash serve-agent.sh`; check `bash scripts/is_vllm_up.sh` |
| Wrong base URL | Must end with `/v1`; prefer `127.0.0.1` over `localhost` |
| Remote-SSH false “down” | Run probes in **real** VS Code terminal, not sandboxed agent shell |
| Models not downloading | `huggingface-cli login`; check disk space |
| Permission on `/tmp` | Repo uses `TEMP/` — already configured in scripts |

---

## 13. Security notes

- vLLM and the VL worker have **no authentication**
- Bind to LAN/VPN only; **do not expose ports 18765 / 18767 to the public internet**
- Use SSH tunnels for remote access when possible

---

## 14. Next steps

- [README.md](./README.md) — architecture overview
- [vscode_todo.md](./vscode_todo.md) — step-by-step VS Code / Cline checklist
- [vscode/vl-worker-modes.json](./vscode/vl-worker-modes.json) — VL hosting reference

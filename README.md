# QwenCoderVSCode

Local **Qwen3-Coder** + **Qwen3-VL** stack for VS Code / Cline, with OpenAI-compatible APIs, vision delegation, and Remote-SSH / LAN / tunnel support.

Clone this repo on any GPU machine (Linux or macOS with NVIDIA) and follow [installation.md](./installation.md) to replicate the full workflow.

**Repository:** [github.com/AstitvaSri/QwenCoderVSCode](https://github.com/AstitvaSri/QwenCoderVSCode)

---

## What you get

| Component | Port | Role |
|-----------|------|------|
| **Qwen3-Coder vLLM** | `18765` | Coding agent (Cline / Continue) |
| **Qwen3-VL worker** | `18767` | Vision backend for `ask_qwen_vl` |
| **Bridge** | — | `qwen_coder_vl_agent.py` — Coder instructs VL |

```text
Cline  →  Qwen3-Coder vLLM (:18765)  →  code / tools
              ↓ ask_qwen_vl
         Qwen3-VL worker (:18767)      →  images / OCR
```

---

## Quick start (after [installation.md](./installation.md))

```bash
git clone https://github.com/AstitvaSri/QwenCoderVSCode.git
cd QwenCoderVSCode
bash setup.sh

# Terminal 1 — coding model
bash serve-agent.sh

# Terminal 2 — vision worker (pick 1=GPU 2=mixed 3=CPU at prompt)
bash serve-vl-worker.sh

# Health checks
bash scripts/check_vllm_endpoint.sh
curl -fsS http://127.0.0.1:18767/health

# Vision bridge test
./run.sh qwen_coder_vl_agent.py --demo
```

**VS Code:** open `vscode_todo.md` and paste **Prompt C** (Remote-SSH) or **Prompt D** (Coder+VL bridge) into Copilot/Cline setup chat.

---

## VL hosting modes

When you run `bash serve-vl-worker.sh`:

| Option | Mode | Use when |
|--------|------|----------|
| **1** | GPU (~17 GB) | Coder stopped; fastest vision |
| **2** | Mixed | Coder running; partial GPU offload |
| **3** | CPU (default) | Coder running; slow but no VRAM conflict |

On a single ~49 GB GPU, **Coder (~45 GB) and VL full-GPU (~17 GB) cannot run together**.

See `vscode/vl-worker-modes.json` and the bridge section in `vscode_todo.md`.

---

## Key files

| Path | Purpose |
|------|---------|
| [installation.md](./installation.md) | Full setup on a new machine |
| [vscode_todo.md](./vscode_todo.md) | VS Code / Cline / Copilot checklist |
| `serve-agent.sh` | Start Qwen3-Coder vLLM |
| `serve-vl-worker.sh` | Start Qwen3-VL worker (interactive menu) |
| `qwen_coder_vl_agent.py` | Coder ↔ VL bridge (`--demo`, `--demo-refine`) |
| `scripts/print_endpoint.sh` | Coder URLs → `vscode/endpoint.json` |
| `scripts/print_vl_worker_endpoint.sh` | VL URLs → `vscode/endpoint-vl-worker.json` |
| `vscode/cline-openai-compatible.json` | Cline settings reference |

---

## Models (Hugging Face)

- Coder: [Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8)
- Vision: [Qwen/Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct)

Weights download automatically on first run (~30 GB + ~17 GB).

---

## Hardware

Tested on **NVIDIA RTX 6000 Ada (~49 GB VRAM)**. Minimum practical setup:

- **Coder only:** ~45 GB VRAM
- **VL GPU mode:** ~17 GB VRAM (stop Coder)
- **VL CPU mode:** ~32 GB system RAM (Coder keeps GPU)

---

## Optional: web search

```bash
cp web.json.example web.json   # add Tavily key
pip install tavily-python      # inside qwen3-coder env
./run.sh qwen_web_search.py "your question"
```

---

## License

Use model weights per their Hugging Face licenses. This repo contains setup scripts and configs only.

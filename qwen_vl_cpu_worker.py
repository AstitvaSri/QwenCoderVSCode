#!/usr/bin/env python3
"""Qwen3-VL HTTP worker — vision backend for Qwen3-Coder delegation.

Runs Qwen3-VL-8B on GPU, mixed GPU+CPU, or pure CPU (:18767).
Coder calls this via ask_qwen_vl in qwen_coder_vl_agent.py.

Usage:
  ./run.sh qwen_vl_cpu_worker.py serve              # interactive 1/2/3 menu
  ./run.sh qwen_vl_cpu_worker.py serve --device-mode cpu
  QWEN_VL_DEVICE_MODE=gpu ./run.sh qwen_vl_cpu_worker.py serve
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import torch
from qwen_vl_utils import process_vision_info
from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

ROOT = Path(__file__).resolve().parent
MODEL_ID = "Qwen/Qwen3-VL-8B-Instruct"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 18767
DEFAULT_MAX_NEW_TOKENS = int(os.environ.get("QWEN_VL_MAX_NEW_TOKENS", "4096"))
DeviceMode = Literal["gpu", "mixed", "cpu"]

MODE_MENU = """
Qwen3-VL worker — choose hosting mode:
  1) GPU only   (~17 GB VRAM; stop Qwen3-Coder vLLM on :18765 first)
  2) Mixed      (partial GPU + CPU offload; can run beside Coder if GPU has headroom)
  3) CPU only   (slowest; Coder keeps GPU) [default]
Enter 1/2/3 [3]: """


@dataclass
class DevicePlan:
    mode: DeviceMode
    dtype: torch.dtype
    device_map: str | dict[str, str]
    max_memory: dict[int | str, str] | None
    backend: str
    input_device: str

    @classmethod
    def for_mode(cls, mode: DeviceMode) -> DevicePlan:
        if mode == "gpu":
            return cls(
                mode="gpu",
                dtype=torch.bfloat16,
                device_map="auto",
                max_memory=None,
                backend="transformers-gpu",
                input_device="cuda",
            )
        if mode == "mixed":
            gpu_gb = int(os.environ.get("QWEN_VL_GPU_GB", "4"))
            return cls(
                mode="mixed",
                dtype=torch.bfloat16,
                device_map="auto",
                max_memory={0: f"{gpu_gb}GiB", "cpu": "64GiB"},
                backend="transformers-mixed",
                input_device="auto",
            )
        return cls(
            mode="cpu",
            dtype=torch.float32,
            device_map="cpu",
            max_memory=None,
            backend="transformers-cpu",
            input_device="cpu",
        )


def _gpu_free_gb() -> float | None:
    if not torch.cuda.is_available():
        return None
    free, _total = torch.cuda.mem_get_info(0)
    return free / (1024**3)


def _prompt_device_mode(default: DeviceMode = "cpu") -> DeviceMode:
    env = os.environ.get("QWEN_VL_DEVICE_MODE", "").strip().lower()
    if env in ("1", "gpu"):
        return "gpu"
    if env in ("2", "mixed"):
        return "mixed"
    if env in ("3", "cpu"):
        return "cpu"

    if not sys.stdin.isatty():
        return default

    mapping = {"1": "gpu", "2": "mixed", "3": "cpu", "": default}
    while True:
        choice = input(MODE_MENU).strip()
        if choice in mapping:
            mode = mapping[choice]
            break
        print("  Invalid choice — enter 1, 2, or 3.", flush=True)

    free = _gpu_free_gb()
    if mode == "gpu" and free is not None and free < 16:
        print(
            f"  WARN: only {free:.1f} GB GPU free (~17 GB needed). "
            "Stop Qwen3-Coder vLLM or pick option 2/3.",
            flush=True,
        )
    elif mode == "mixed" and free is not None and free < 2:
        print(
            f"  WARN: only {free:.1f} GB GPU free — mixed mode may OOM. "
            "Consider option 3 (CPU only).",
            flush=True,
        )
    return mode


class VisionEngine:
    """Lazy-loaded Qwen3-VL with selectable device placement."""

    def __init__(self, model_id: str = MODEL_ID, device_mode: DeviceMode = "cpu") -> None:
        self.model_id = model_id
        self.plan = DevicePlan.for_mode(device_mode)
        self._model: Qwen3VLForConditionalGeneration | None = None
        self._processor: AutoProcessor | None = None
        self._lock = threading.Lock()

    def load(self) -> None:
        if self._model is not None:
            return
        p = self.plan
        print(
            f"Loading {self.model_id} mode={p.mode} backend={p.backend} ...",
            flush=True,
        )
        t0 = time.perf_counter()
        kwargs: dict[str, Any] = {
            "dtype": p.dtype,
            "device_map": p.device_map,
            "trust_remote_code": True,
            "low_cpu_mem_usage": True,
        }
        if p.max_memory is not None:
            kwargs["max_memory"] = p.max_memory
        self._model = Qwen3VLForConditionalGeneration.from_pretrained(
            self.model_id, **kwargs
        )
        self._processor = AutoProcessor.from_pretrained(
            self.model_id, trust_remote_code=True
        )
        if torch.cuda.is_available() and p.mode != "cpu":
            used = torch.cuda.max_memory_allocated() / 1e9
            print(f"  ready in {time.perf_counter() - t0:.1f}s, GPU mem ~{used:.1f} GB", flush=True)
        else:
            print(f"  ready in {time.perf_counter() - t0:.1f}s", flush=True)

    def _input_device(self) -> torch.device:
        assert self._model is not None
        if self.plan.input_device == "cpu":
            return torch.device("cpu")
        if self.plan.input_device == "cuda":
            return torch.device("cuda:0")
        return next(self._model.parameters()).device

    def analyze(
        self,
        instruction: str,
        *,
        image_path: str | None = None,
        image_base64: str | None = None,
        max_new_tokens: int | None = None,
    ) -> dict[str, Any]:
        if not instruction.strip():
            raise ValueError("instruction is required")
        if max_new_tokens is None:
            max_new_tokens = DEFAULT_MAX_NEW_TOKENS

        image_uri = _resolve_image(image_path, image_base64)
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": image_uri},
                    {"type": "text", "text": instruction},
                ],
            }
        ]

        with self._lock:
            self.load()
            assert self._model is not None and self._processor is not None
            t0 = time.perf_counter()
            text = self._processor.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
            image_inputs, video_inputs, _ = process_vision_info(
                messages,
                image_patch_size=16,
                return_video_kwargs=True,
                return_video_metadata=True,
            )
            inputs = self._processor(
                text=[text],
                images=image_inputs,
                videos=video_inputs,
                do_resize=False,
                return_tensors="pt",
            )
            dev = self._input_device()
            inputs = {
                k: v.to(dev) if hasattr(v, "to") else v for k, v in inputs.items()
            }
            with torch.inference_mode():
                generated = self._model.generate(**inputs, max_new_tokens=max_new_tokens)
            trimmed = generated[0][len(inputs["input_ids"][0]) :]
            response = self._processor.batch_decode(
                [trimmed], skip_special_tokens=True, clean_up_tokenization_spaces=False
            )[0].strip()
            latency = time.perf_counter() - t0

        return {
            "ok": True,
            "response": response,
            "latency_s": round(latency, 3),
            "backend": self.plan.backend,
            "device_mode": self.plan.mode,
            "model": self.model_id,
            "image": image_uri if image_uri.startswith("http") else str(image_path),
        }


def _resolve_image(image_path: str | None, image_base64: str | None) -> str:
    if image_base64:
        if image_base64.startswith("data:"):
            return image_base64
        return f"data:image/png;base64,{image_base64}"
    if not image_path:
        raise ValueError("image_path or image_base64 is required")
    path = Path(image_path)
    if not path.is_absolute():
        path = (ROOT / path).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"image not found: {path}")
    return path.as_uri()


def make_handler(engine: VisionEngine):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            print(f"[worker] {self.address_string()} {fmt % args}", flush=True)

        def _json(self, code: int, payload: dict) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/health", "/v1/health"):
                self._json(
                    200,
                    {
                        "ok": True,
                        "service": "qwen-vl-worker",
                        "model": engine.model_id,
                        "backend": engine.plan.backend,
                        "device_mode": engine.plan.mode,
                    },
                )
                return
            self._json(404, {"ok": False, "error": "not found"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path not in ("/v1/vision", "/vision"):
                self._json(404, {"ok": False, "error": "not found"})
                return
            length = int(self.headers.get("Content-Length", 0))
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
                raw_max = data.get("max_new_tokens")
                max_new = int(raw_max) if raw_max is not None else None
                result = engine.analyze(
                    str(data.get("instruction", "")),
                    image_path=data.get("image_path"),
                    image_base64=data.get("image_base64"),
                    max_new_tokens=max_new,
                )
                self._json(200, result)
            except Exception as exc:
                self._json(400, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})

    return Handler


def serve(host: str, port: int, device_mode: DeviceMode) -> None:
    engine = VisionEngine(device_mode=device_mode)
    server = ThreadingHTTPServer((host, port), make_handler(engine))
    print(f"Qwen3-VL worker listening on http://{host}:{port}", flush=True)
    print(f"  device_mode={engine.plan.mode}  backend={engine.plan.backend}", flush=True)
    print("  POST /v1/vision  {instruction, image_path | image_base64, max_new_tokens?}", flush=True)
    print(f"  default max_new_tokens={DEFAULT_MAX_NEW_TOKENS}", flush=True)
    print("  GET  /health", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.", flush=True)
        server.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_serve = sub.add_parser("serve", help="Start HTTP worker")
    p_serve.add_argument("--host", default=DEFAULT_HOST)
    p_serve.add_argument("--port", type=int, default=DEFAULT_PORT)
    p_serve.add_argument(
        "--device-mode",
        choices=("gpu", "mixed", "cpu"),
        default=None,
        help="Skip menu; or set QWEN_VL_DEVICE_MODE (1/2/3 or gpu/mixed/cpu)",
    )
    p_serve.add_argument(
        "--no-prompt",
        action="store_true",
        help="Non-interactive: default cpu unless --device-mode / env set",
    )

    p_once = sub.add_parser("once", help="Single local inference (no HTTP)")
    p_once.add_argument("--instruction", required=True)
    p_once.add_argument("--image", required=True, help="Path to image file")
    p_once.add_argument(
        "--device-mode",
        choices=("gpu", "mixed", "cpu"),
        default="cpu",
    )
    p_once.add_argument(
        "--max-new-tokens",
        type=int,
        default=None,
        help=f"Generation limit (default: {DEFAULT_MAX_NEW_TOKENS})",
    )

    args = parser.parse_args()

    if args.cmd == "serve":
        if args.device_mode:
            mode = args.device_mode
        elif args.no_prompt:
            mode = "cpu"
        else:
            mode = _prompt_device_mode()
        serve(args.host, args.port, mode)
        return

    engine = VisionEngine(device_mode=args.device_mode)
    result = engine.analyze(
        args.instruction,
        image_path=args.image,
        max_new_tokens=args.max_new_tokens,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

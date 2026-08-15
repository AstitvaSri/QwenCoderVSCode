#!/usr/bin/env python3
"""Qwen3-Coder agent that delegates vision tasks to Qwen3-VL on CPU.

Architecture:
  Qwen3-Coder (GPU, vLLM :18765)  --tool-->  Qwen3-VL CPU worker (:18767)

Example:
  ./run.sh scripts/make_vl_test_image.py
  ./run.sh qwen_vl_cpu_worker.py serve &   # separate terminal
  ./run.sh qwen_coder_vl_agent.py --demo
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from openai import OpenAI

ROOT = Path(__file__).resolve().parent
CODER_MODEL = "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8"
DEFAULT_CODER_URL = os.environ.get("QWEN_CODER_URL", "http://127.0.0.1:18765/v1")
DEFAULT_VL_WORKER = os.environ.get("QWEN_VL_WORKER_URL", "http://127.0.0.1:18767")
TEST_IMAGE = ROOT / "TEMP" / "vl_test_32x32.png"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "ask_qwen_vl",
            "description": (
                "Delegate a vision task to Qwen3-VL (runs on CPU). "
                "Provide a clear instruction and a local image_path. "
                "Use for describing images, OCR, color/shape detection, etc."
            ),
            "parameters": {
                "type": "object",
                "required": ["instruction", "image_path"],
                "properties": {
                    "instruction": {
                        "type": "string",
                        "description": "What Qwen-VL should do with the image",
                    },
                    "image_path": {
                        "type": "string",
                        "description": "Path to image file (relative to repo root or absolute)",
                    },
                },
            },
        },
    }
]

SYSTEM = (
    "You are a coding assistant with a vision specialist sub-agent (Qwen3-VL on CPU). "
    "When the user asks about an image, call ask_qwen_vl with a precise instruction "
    "and the image_path they provide. Summarize the vision result for the user. "
    "Do not invent vision output — only report what ask_qwen_vl returns."
)

SYSTEM_REFINE = (
    "You orchestrate Qwen3-VL (CPU) via ask_qwen_vl. For refinement tasks you MUST:\n"
    "1) First call ask_qwen_vl with a broad analysis instruction.\n"
    "2) Read the tool result carefully. Note anything vague, missing, or likely wrong.\n"
    "3) Second call ask_qwen_vl on the SAME image_path with a NEW instruction that "
    "includes concrete hints from pass 1 and asks VL to verify/count/read precisely "
    "(e.g. exact counts, digit values, shape types per quadrant).\n"
    "4) Compare pass 1 vs pass 2 and give a final refined summary citing both passes.\n"
    "Never invent vision content — only use ask_qwen_vl tool outputs."
)


def worker_request(worker_url: str, instruction: str, image_path: str) -> dict[str, Any]:
    payload = json.dumps(
        {"instruction": instruction, "image_path": image_path}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{worker_url.rstrip('/')}/v1/vision",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {"ok": False, "error": body or str(exc)}


def worker_healthy(worker_url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{worker_url.rstrip('/')}/health", timeout=3) as resp:
            return resp.status == 200
    except OSError:
        return False


def run_tool(name: str, args: dict, worker_url: str) -> Any:
    if name != "ask_qwen_vl":
        return {"error": f"unknown tool: {name}"}
    return worker_request(
        worker_url,
        instruction=str(args["instruction"]),
        image_path=str(args["image_path"]),
    )


def message_to_dict(message) -> dict:
    data: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.tool_calls:
        data["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                },
            }
            for tc in message.tool_calls
        ]
    return data


def ask(
    question: str,
    *,
    coder_url: str,
    worker_url: str,
    max_steps: int,
    max_tokens: int,
    system: str = SYSTEM,
) -> dict:
    client = OpenAI(base_url=coder_url, api_key="EMPTY")
    messages: list[dict] = [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]
    trace: list[dict] = []
    t0 = time.perf_counter()

    for step in range(1, max_steps + 1):
        response = client.chat.completions.create(
            model=CODER_MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.2,
            max_tokens=max_tokens,
        )
        msg = message_to_dict(response.choices[0].message)
        messages.append(msg)
        tool_calls = msg.get("tool_calls") or []
        record = {"step": step, "content": msg.get("content"), "tool_calls": []}

        if not tool_calls:
            trace.append(record)
            return {
                "answer": msg.get("content") or "",
                "trace": trace,
                "steps": step,
                "seconds": time.perf_counter() - t0,
            }

        for tc in tool_calls:
            name = tc["function"]["name"]
            raw_args = tc["function"]["arguments"] or "{}"
            try:
                args = json.loads(raw_args)
                result = run_tool(name, args, worker_url)
            except Exception as exc:
                args = {"_raw": raw_args}
                result = {"error": f"{type(exc).__name__}: {exc}"}
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result),
                }
            )
            record["tool_calls"].append(
                {"name": name, "arguments": args, "result": result}
            )
        trace.append(record)

    return {
        "answer": "",
        "trace": trace,
        "steps": max_steps,
        "seconds": time.perf_counter() - t0,
        "error": "max_steps exceeded",
    }


def demo_question(image_path: Path) -> str:
    rel = image_path.relative_to(ROOT) if image_path.is_relative_to(ROOT) else image_path
    return (
        f"A 32x32 test image is at {rel}. "
        "Use ask_qwen_vl to identify the two main background colors "
        "(top vs bottom) and whether there is a small shape in the center. "
        "Then give me a short summary."
    )


def refine_question(image_path: Path) -> str:
    rel = image_path.relative_to(ROOT) if image_path.is_relative_to(ROOT) else image_path
    return (
        f"A complex 512x512 test diagram is at {rel}. It has four quadrants plus a center shape.\n"
        "Run a TWO-PASS vision workflow:\n"
        "PASS 1 — ask_qwen_vl: describe all four quadrants and the center; "
        "count shapes, read any digits/text, list colors.\n"
        "PASS 2 — ask_qwen_vl again on the SAME image: use hints from pass 1 to focus "
        "and verify precisely — exact circle count top-left, exact digit top-right, "
        "shape types bottom-left, exact star count bottom-right, center shape type.\n"
        "Compare both passes and give a refined final answer."
    )


def verify_refine_run(result: dict) -> dict[str, Any]:
    vl_calls: list[dict] = []
    for step in result.get("trace", []):
        for call in step.get("tool_calls", []):
            if call.get("name") == "ask_qwen_vl":
                vl_calls.append(call)

    checks = {
        "vl_call_count": len(vl_calls),
        "two_pass": len(vl_calls) >= 2,
        "same_image": False,
        "second_has_hints": False,
        "both_ok": False,
    }
    if len(vl_calls) >= 2:
        p1, p2 = vl_calls[0], vl_calls[1]
        img1 = p1.get("arguments", {}).get("image_path", "")
        img2 = p2.get("arguments", {}).get("image_path", "")
        checks["same_image"] = img1 == img2 and bool(img1)
        instr2 = (p2.get("arguments", {}).get("instruction") or "").lower()
        r1 = (p1.get("result", {}).get("response") or "").lower()
        hint_words = ("pass 1", "previous", "verify", "confirm", "exact", "count", "quadrant", "hint", "focus")
        checks["second_has_hints"] = any(w in instr2 for w in hint_words) or any(
            w in instr2 for w in r1.split()[:30] if len(w) > 4
        )
        checks["both_ok"] = (
            p1.get("result", {}).get("ok") and p2.get("result", {}).get("ok")
        )
    checks["passed"] = (
        checks["two_pass"] and checks["same_image"] and checks["both_ok"]
    )
    return checks


def load_endpoints() -> tuple[str | None, str | None]:
    path = ROOT / "vscode" / "endpoint-vl-worker.json"
    if not path.is_file():
        return None, None
    data = json.loads(path.read_text(encoding="utf-8"))
    worker = data.get("urls", {}).get("localhost")
    coder = data.get("coderUrls", {}).get("localhost")
    return coder, worker


def main() -> None:
    default_coder, default_worker = load_endpoints()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", nargs="?", help="Question for Qwen3-Coder")
    parser.add_argument("--demo", action="store_true", help="Run built-in 32x32 image test")
    parser.add_argument(
        "--demo-refine",
        action="store_true",
        help="Two-pass test: complex image, then VL re-query with hints",
    )
    parser.add_argument(
        "--coder-url",
        default=os.environ.get("QWEN_CODER_URL") or default_coder or DEFAULT_CODER_URL,
    )
    parser.add_argument(
        "--worker-url",
        default=os.environ.get("QWEN_VL_WORKER_URL") or default_worker or DEFAULT_VL_WORKER,
    )
    parser.add_argument("--image", type=Path, default=TEST_IMAGE)
    parser.add_argument("--max-steps", type=int, default=6)
    parser.add_argument("--max-tokens", type=int, default=800)
    parser.add_argument("--save-trace", type=Path)
    args = parser.parse_args()

    COMPLEX_IMAGE = ROOT / "TEMP" / "vl_complex.png"

    if args.demo_refine:
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "make_vl_complex_image.py"),
                "--output",
                str(COMPLEX_IMAGE),
            ],
            check=True,
        )
        args.image = COMPLEX_IMAGE
        question = refine_question(args.image)
        system = SYSTEM_REFINE
        args.max_steps = max(args.max_steps, 10)
        args.max_tokens = max(args.max_tokens, 1200)
    elif args.demo:
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "make_vl_test_image.py"),
                "--output",
                str(args.image),
            ],
            check=True,
        )
        question = demo_question(args.image)
        system = SYSTEM
    else:
        question = args.question or input("Question: ").strip()
        system = SYSTEM
        if not question:
            raise SystemExit("No question provided")

    if not worker_healthy(args.worker_url):
        raise SystemExit(
            f"Qwen-VL CPU worker not reachable at {args.worker_url}\n"
            "Start it in another terminal:\n"
            "  ./run.sh qwen_vl_cpu_worker.py serve"
        )

    print(f"Q: {question}\n", flush=True)
    result = ask(
        question,
        coder_url=args.coder_url,
        worker_url=args.worker_url,
        max_steps=args.max_steps,
        max_tokens=args.max_tokens,
        system=system,
    )

    vl_round = 0
    for step in result["trace"]:
        for call in step.get("tool_calls", []):
            if call["name"] == "ask_qwen_vl":
                vl_round += 1
                print(f"\n  === VL pass {vl_round} ===", flush=True)
            print(f"  tool {call['name']}: {call['arguments']}", flush=True)
            vl = call["result"].get("response") or call["result"].get("error")
            lat = call["result"].get("latency_s")
            if lat is not None:
                print(f"    ({lat}s)", flush=True)
            if vl:
                print(f"    -> {vl[:500]}{'...' if len(str(vl)) > 500 else ''}", flush=True)

    if args.demo_refine:
        checks = verify_refine_run(result)
        print(f"\n=== Refine verification ===", flush=True)
        print(f"  VL calls: {checks['vl_call_count']} (need >= 2)", flush=True)
        print(f"  Same image both passes: {checks['same_image']}", flush=True)
        print(f"  Second pass uses hints: {checks['second_has_hints']}", flush=True)
        print(f"  Both OK: {checks['both_ok']}", flush=True)
        print(f"  PASSED: {checks['passed']}", flush=True)
        result["refine_checks"] = checks

    print(f"\nA: {result['answer']}", flush=True)
    print(f"\n[{result['steps']} steps · {result['seconds']:.1f}s]", flush=True)

    if args.save_trace:
        args.save_trace.parent.mkdir(parents=True, exist_ok=True)
        args.save_trace.write_text(json.dumps(result, indent=2))
        print(f"Trace saved to {args.save_trace}", flush=True)


if __name__ == "__main__":
    main()

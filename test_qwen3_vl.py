#!/usr/bin/env python3
"""Offline capability tests for Qwen3-VL-8B-Instruct (Transformers path).

Does not touch the Qwen3-Coder vLLM server. Uses the same qwen3-coder conda env.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import torch
from qwen_vl_utils import process_vision_info
from transformers import AutoProcessor, Qwen3VLForConditionalGeneration

MODEL_ID = "Qwen/Qwen3-VL-8B-Instruct"
ROOT = Path(__file__).resolve().parent
RESULTS_PATH = ROOT / "TEMP" / "qwen3_vl_test_results.json"

DEMO_IMAGE = "https://qianwen-res.oss-cn-beijing.aliyuncs.com/Qwen-VL/assets/demo.jpeg"
RECEIPT_IMAGE = "https://qianwen-res.oss-accelerate.aliyuncs.com/Qwen3-VL/receipt.png"
VISUAL_IMAGE = "https://qianwen-res.oss-cn-beijing.aliyuncs.com/Qwen-VL/assets/demo.jpeg"


@dataclass
class TestResult:
    name: str
    ok: bool
    latency_s: float
    prompt: str
    response: str
    note: str = ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model",
        default=MODEL_ID,
        help=f"Hugging Face model id (default: {MODEL_ID})",
    )
    parser.add_argument(
        "--max-new-tokens",
        type=int,
        default=256,
        help="Generation limit per test",
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Run text-only + one image test only",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=RESULTS_PATH,
        help="Where to write JSON results",
    )
    return parser.parse_args()


def build_cases(quick: bool) -> list[tuple[str, list[dict[str, Any]], str]]:
    """Return (name, messages, acceptance_hint)."""
    cases: list[tuple[str, list[dict[str, Any]], str]] = [
        (
            "text_math",
            [{"role": "user", "content": "What is 17 * 23? Reply with only the integer."}],
            r"\b391\b",
        ),
        (
            "image_caption",
            [
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "image": DEMO_IMAGE},
                        {"type": "text", "text": "Describe this image in one short sentence."},
                    ],
                }
            ],
            r".+",  # any non-empty description
        ),
    ]
    if quick:
        return cases

    cases.extend(
        [
            (
                "ocr_receipt",
                [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image", "image": RECEIPT_IMAGE},
                            {
                                "type": "text",
                                "text": "Read the merchant or store name from this receipt. Reply with just the name.",
                            },
                        ],
                    }
                ],
                r"(?i)(starbucks|coffee|receipt|\w{3,})",
            ),
            (
                "visual_object",
                [
                    {
                        "role": "user",
                        "content": [
                            {"type": "image", "image": VISUAL_IMAGE},
                            {
                                "type": "text",
                                "text": "Is there a dog in this image? Reply with only yes or no.",
                            },
                        ],
                    }
                ],
                r"(?i)\byes\b",
            ),
            (
                "text_code",
                [
                    {
                        "role": "user",
                        "content": "Write a Python one-liner that returns the square of n.",
                    }
                ],
                r"(lambda|def|\*\*2|\* n \* n|n\s*\*\s*n)",
            ),
        ]
    )
    return cases


def load_model(model_id: str) -> tuple[Qwen3VLForConditionalGeneration, AutoProcessor]:
    print(f"Loading {model_id} ...")
    t0 = time.perf_counter()
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        model_id,
        dtype=torch.bfloat16,
        device_map="auto",
        trust_remote_code=True,
    )
    processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
    elapsed = time.perf_counter() - t0
    if torch.cuda.is_available():
        used_gb = torch.cuda.max_memory_allocated() / 1e9
        print(f"  loaded in {elapsed:.1f}s, GPU mem ~{used_gb:.1f} GB")
    else:
        print(f"  loaded in {elapsed:.1f}s (CPU — slow)")
    return model, processor


def generate(
    model: Qwen3VLForConditionalGeneration,
    processor: AutoProcessor,
    messages: list[dict[str, Any]],
    max_new_tokens: int,
) -> tuple[str, float]:
    text = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    image_inputs, video_inputs, _video_kwargs = process_vision_info(
        messages,
        image_patch_size=16,
        return_video_kwargs=True,
        return_video_metadata=True,
    )
    inputs = processor(
        text=[text],
        images=image_inputs,
        videos=video_inputs,
        do_resize=False,
        return_tensors="pt",
    )
    inputs = inputs.to(model.device)

    t0 = time.perf_counter()
    generated_ids = model.generate(**inputs, max_new_tokens=max_new_tokens)
    latency = time.perf_counter() - t0

    trimmed = [
        out_ids[len(in_ids) :]
        for in_ids, out_ids in zip(inputs.input_ids, generated_ids)
    ]
    response = processor.batch_decode(
        trimmed, skip_special_tokens=True, clean_up_tokenization_spaces=False
    )[0]
    return response.strip(), latency


def check_response(response: str, pattern: str) -> bool:
    return bool(re.search(pattern, response, re.DOTALL))


def main() -> int:
    args = parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)

    print("Qwen3-VL capability test (Transformers offline path)")
    print(f"  torch {torch.__version__}  cuda={torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"  gpu={torch.cuda.get_device_name(0)}")

    model, processor = load_model(args.model)
    results: list[TestResult] = []

    for name, messages, pattern in build_cases(args.quick):
        prompt = messages[-1]["content"]
        if isinstance(prompt, list):
            prompt = next(
                (p["text"] for p in prompt if p.get("type") == "text"),
                str(prompt),
            )
        print(f"\n--- {name} ---")
        try:
            response, latency = generate(
                model, processor, messages, args.max_new_tokens
            )
            ok = check_response(response, pattern)
            note = "" if ok else f"expected pattern: {pattern!r}"
            print(f"  ok={ok}  {latency:.2f}s")
            print(f"  response: {response[:300]}{'...' if len(response) > 300 else ''}")
            results.append(
                TestResult(name, ok, latency, str(prompt), response, note)
            )
        except Exception as exc:  # noqa: BLE001 — surface test failures clearly
            print(f"  FAIL: {exc}")
            results.append(
                TestResult(name, False, 0.0, str(prompt), "", str(exc))
            )

    passed = sum(1 for r in results if r.ok)
    summary = {
        "model": args.model,
        "passed": passed,
        "total": len(results),
        "backend": "transformers",
        "results": [asdict(r) for r in results],
    }
    args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    print(f"\nSummary: {passed}/{len(results)} passed")
    print(f"Results: {args.output}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())

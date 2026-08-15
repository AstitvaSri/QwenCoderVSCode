#!/usr/bin/env python3
"""Qwen3-Coder agent loop with Tavily web search."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from openai import OpenAI
from tavily import TavilyClient

ROOT = Path(__file__).resolve().parent
MODEL = "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8"
WEB_CONFIG = ROOT / "web.json"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the live web with Tavily. Use for current events, facts, "
                "docs, and anything that may have changed after your training cutoff."
            ),
            "parameters": {
                "type": "object",
                "required": ["query"],
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Number of results to return (1-8, default 5)",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_extract",
            "description": "Fetch and extract readable content from a specific URL.",
            "parameters": {
                "type": "object",
                "required": ["url"],
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "Absolute http(s) URL to fetch",
                    }
                },
            },
        },
    },
]

SYSTEM = (
    "You are a research assistant with live web access via tools. "
    "When the question needs current or external information, call web_search. "
    "Use web_extract when a specific page is needed. "
    "Cite source URLs in your final answer. Do not invent tool results."
)


def load_tavily() -> TavilyClient:
    if not WEB_CONFIG.exists():
        raise SystemExit(f"Missing {WEB_CONFIG}. Expected JSON like {{\"tavily\": \"tvly-...\"}}")
    cfg = json.loads(WEB_CONFIG.read_text())
    key = cfg.get("tavily")
    if not key:
        raise SystemExit(f"{WEB_CONFIG} must contain a non-empty 'tavily' API key")
    return TavilyClient(api_key=key)


def run_tool(name: str, args: dict, tavily: TavilyClient) -> Any:
    if name == "web_search":
        max_results = int(args.get("max_results") or 5)
        max_results = max(1, min(max_results, 8))
        raw = tavily.search(
            query=str(args["query"]),
            max_results=max_results,
            include_answer=True,
        )
        results = [
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "content": item.get("content"),
                "score": item.get("score"),
            }
            for item in raw.get("results", [])
        ]
        return {
            "query": args["query"],
            "answer": raw.get("answer"),
            "results": results,
        }
    if name == "web_extract":
        url = str(args["url"])
        raw = tavily.extract(urls=[url])
        pages = raw.get("results") or raw.get("failed_results") or []
        if not pages:
            return {"url": url, "error": "no content returned", "raw_keys": list(raw.keys())}
        page = pages[0] if isinstance(pages, list) else pages
        text = page.get("raw_content") or page.get("content") or ""
        return {
            "url": page.get("url", url),
            "content": text[:8000],
            "truncated": len(text) > 8000,
        }
    return {"error": f"unknown tool: {name}"}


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
    base_url: str,
    max_steps: int,
    max_tokens: int,
) -> dict:
    client = OpenAI(base_url=base_url, api_key="EMPTY")
    tavily = load_tavily()
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": question},
    ]
    trace: list[dict] = []
    t0 = time.perf_counter()
    tokens = 0

    for step in range(1, max_steps + 1):
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.2,
            max_tokens=max_tokens,
        )
        choice = response.choices[0]
        message = choice.message
        if response.usage and response.usage.completion_tokens:
            tokens += response.usage.completion_tokens
        msg = message_to_dict(message)
        messages.append(msg)
        tool_calls = msg.get("tool_calls") or []
        record = {
            "step": step,
            "content": msg.get("content"),
            "tool_calls": [],
        }

        if not tool_calls:
            trace.append(record)
            return {
                "answer": msg.get("content") or "",
                "trace": trace,
                "steps": step,
                "tokens": tokens,
                "seconds": time.perf_counter() - t0,
            }

        for tc in tool_calls:
            name = tc["function"]["name"]
            raw_args = tc["function"]["arguments"] or "{}"
            try:
                args = json.loads(raw_args)
                result = run_tool(name, args, tavily)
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
            record["tool_calls"].append({"name": name, "arguments": args, "result": result})
        trace.append(record)

    return {
        "answer": "",
        "trace": trace,
        "steps": max_steps,
        "tokens": tokens,
        "seconds": time.perf_counter() - t0,
        "error": "max_steps exceeded",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask Qwen with Tavily web search tools")
    parser.add_argument("question", nargs="?", help="Question to ask")
    parser.add_argument("--base-url", default="http://localhost:18765/v1")
    parser.add_argument("--max-steps", type=int, default=6)
    parser.add_argument("--max-tokens", type=int, default=1200)
    parser.add_argument("--save-trace", type=Path, help="Optional JSON path for full trace")
    args = parser.parse_args()

    question = args.question or input("Question: ").strip()
    if not question:
        raise SystemExit("No question provided")

    print(f"Q: {question}", flush=True)
    print("Searching with Qwen + Tavily...", flush=True)
    result = ask(
        question,
        base_url=args.base_url,
        max_steps=args.max_steps,
        max_tokens=args.max_tokens,
    )

    for step in result["trace"]:
        for call in step.get("tool_calls", []):
            name = call["name"]
            query = call["arguments"].get("query") or call["arguments"].get("url")
            print(f"  tool {name}: {query}", flush=True)

    print(f"\nA: {result['answer']}", flush=True)
    print(
        f"\n[{result['steps']} steps · {result['tokens']} tokens · {result['seconds']:.1f}s]",
        flush=True,
    )
    if args.save_trace:
        args.save_trace.parent.mkdir(parents=True, exist_ok=True)
        args.save_trace.write_text(json.dumps(result, indent=2))
        print(f"Trace saved to {args.save_trace}", flush=True)


if __name__ == "__main__":
    main()

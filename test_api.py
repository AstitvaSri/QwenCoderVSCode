#!/usr/bin/env python3
"""Test the vLLM OpenAI-compatible API."""

from openai import OpenAI

BASE_URL = "http://localhost:18765/v1"
MODEL = "Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8"


def main() -> None:
    client = OpenAI(base_url=BASE_URL, api_key="EMPTY")

    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "Write a quick sort in Python."}],
        max_tokens=1024,
        temperature=0.7,
        top_p=0.8,
    )
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Create a tiny 32x32 PNG for Qwen-VL bridge tests."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw


def make_test_image(path: Path) -> None:
    """Red top half, blue bottom half — easy for VL to name."""
    img = Image.new("RGB", (32, 32))
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 31, 15), fill=(220, 40, 40))
    draw.rectangle((0, 16, 31, 31), fill=(40, 80, 220))
    draw.rectangle((12, 12, 19, 19), fill=(255, 255, 0))  # yellow center dot
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    print(f"Wrote {path} ({path.stat().st_size} bytes)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "TEMP" / "vl_test_32x32.png",
    )
    args = parser.parse_args()
    make_test_image(args.output)


if __name__ == "__main__":
    main()

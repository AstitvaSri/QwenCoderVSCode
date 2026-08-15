#!/usr/bin/env python3
"""Create a multi-region PNG for two-pass Coder↔VL refinement tests."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def make_complex_image(path: Path, size: int = 512) -> None:
    img = Image.new("RGB", (size, size), (240, 240, 240))
    draw = ImageDraw.Draw(img)
    half = size // 2

    # Quadrant backgrounds
    draw.rectangle((0, 0, half - 1, half - 1), fill=(255, 220, 220))       # TL pink
    draw.rectangle((half, 0, size - 1, half - 1), fill=(200, 230, 255))   # TR light blue
    draw.rectangle((0, half, half - 1, size - 1), fill=(210, 255, 210))   # BL light green
    draw.rectangle((half, half, size - 1, size - 1), fill=(220, 200, 255))  # BR lavender

    # TL: exactly 3 red circles
    for i, cx in enumerate((80, 140, 200)):
        draw.ellipse((cx - 28, 60 - 28, cx + 28, 60 + 28), fill=(200, 30, 30), outline=(120, 0, 0))

    # TR: blue box with digit 42
    draw.rectangle((half + 40, 50, half + 180, 130), fill=(30, 80, 200), outline=(0, 0, 80), width=3)
    draw.text((half + 70, 65), "42", fill=(255, 255, 255))

    # BL: green triangle + yellow square
    tri = [(60, half + 180), (160, half + 60), (220, half + 200)]
    draw.polygon(tri, fill=(30, 160, 60), outline=(0, 100, 30))
    draw.rectangle((240, half + 80, 320, half + 160), fill=(255, 210, 0), outline=(180, 140, 0), width=2)

    # BR: exactly 5 white stars on purple
    for i in range(5):
        sx = half + 50 + i * 55
        sy = half + 100
        _star(draw, sx, sy, 16, fill=(255, 255, 255), outline=(200, 200, 200))

    # Center orange ring (donut)
    cx, cy = size // 2, size // 2
    draw.ellipse((cx - 55, cy - 55, cx + 55, cy + 55), fill=(255, 140, 0), outline=(180, 80, 0), width=4)
    draw.ellipse((cx - 25, cy - 25, cx + 25, cy + 25), fill=(240, 240, 240))

    # Thin divider lines
    draw.line((half, 0, half, size - 1), fill=(80, 80, 80), width=2)
    draw.line((0, half, size - 1, half), fill=(80, 80, 80), width=2)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    print(f"Wrote {path} ({path.stat().st_size} bytes, {size}x{size})")
    print("Ground truth: TL=3 red circles, TR=digit 42, BL=triangle+square, BR=5 stars, center=orange ring")


def _star(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, **kwargs) -> None:
    pts = []
    for i in range(10):
        ang = math.pi / 2 + i * math.pi / 5
        rad = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rad * math.cos(ang), cy - rad * math.sin(ang)))
    draw.polygon(pts, **kwargs)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "TEMP" / "vl_complex.png",
    )
    parser.add_argument("--size", type=int, default=512)
    args = parser.parse_args()
    make_complex_image(args.output, args.size)


if __name__ == "__main__":
    main()

"""Pixel-compare two screenshots and save a zoomed before/after crop of the differences.

Usage (needs Pillow, e.g. via uv):
    uv run --no-project --with pillow python compare.py BEFORE.png AFTER.png DIFF.png

Prints "identical" or how many pixels differ and where. If they differ, DIFF.png
shows the differing region from BEFORE (top) and AFTER (bottom), enlarged 3x.
Exit code 0 = identical, 1 = different.
"""

from __future__ import annotations

import sys

from PIL import Image, ImageChops


def main() -> int:
    before_path, after_path, diff_path = sys.argv[1:4]
    before = Image.open(before_path).convert("RGB")
    after = Image.open(after_path).convert("RGB")
    if before.size != after.size:
        print(f"different sizes: {before.size} vs {after.size}")
        return 1

    diff = ImageChops.difference(before, after)
    box = diff.getbbox()
    if not box:
        print("identical")
        return 0

    changed = diff.width * diff.height - diff.convert("L").histogram()[0]
    print(f"{changed} pixels differ within {box} (x0, y0, x1, y1)")

    pad = 30
    x0, y0, x1, y1 = box
    crop = (max(0, x0 - pad), max(0, y0 - pad), min(before.width, x1 + pad), min(before.height, y1 + pad))
    w, h = crop[2] - crop[0], crop[3] - crop[1]
    out = Image.new("RGB", (w, 2 * h + 6), "red")
    out.paste(before.crop(crop), (0, 0))
    out.paste(after.crop(crop), (0, h + 6))
    out.resize((3 * out.width, 3 * out.height), Image.Resampling.NEAREST).save(diff_path)
    print(diff_path)
    return 1


if __name__ == "__main__":
    sys.exit(main())

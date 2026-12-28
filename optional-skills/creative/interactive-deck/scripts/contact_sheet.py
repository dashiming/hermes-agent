#!/usr/bin/env python3
"""Tile images from a directory into one contact sheet for a single vision pass.

Usage:
    python scripts/contact_sheet.py <dir> [--cols 4] [--cell 260] [--out <file>]
"""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("directory")
    ap.add_argument("--cols", type=int, default=4)
    ap.add_argument("--cell", type=int, default=260)
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "contact-sheet.jpg"))
    args = ap.parse_args()

    root = Path(args.directory)
    files = sorted(
        p for p in root.iterdir()
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )
    if not files:
        print(f"no images in {root}")
        return 1

    rows = (len(files) + args.cols - 1) // args.cols
    sheet = Image.new("RGB", (args.cols * args.cell, rows * args.cell), (20, 20, 20))
    draw = ImageDraw.Draw(sheet)
    for i, path in enumerate(files):
        im = Image.open(path).convert("RGB")
        im.thumbnail((args.cell - 8, args.cell - 8))
        x, y = (i % args.cols) * args.cell, (i // args.cols) * args.cell
        sheet.paste(im, (x + 4, y + 4))
        draw.text((x + 10, y + 10), path.stem, fill=(255, 60, 60))
    sheet.save(args.out, quality=85)
    print(f"{args.out} {len(files)} images {sheet.size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

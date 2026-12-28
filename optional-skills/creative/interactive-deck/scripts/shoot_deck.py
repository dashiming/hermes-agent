#!/usr/bin/env python3
"""Screenshot every slide of a fixed-canvas deck and report overflow.

The deck is expected to store its slide index in localStorage under --key and to expose
the 1920x1080 stage as an element matching --stage (default: [data-deck-stage], falling back
to the .relative.shrink-0 class used by the reference deck).

Usage:
    python scripts/shoot_deck.py --url http://localhost:4173/ --total 18 --key deck-slide
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

OVERFLOW_JS = """
(args) => {
  const { selector, width, height } = args;
  const stage = document.querySelector(selector) || document.querySelector('.relative.shrink-0');
  if (!stage) return { error: 'stage not found' };
  const sr = stage.getBoundingClientRect();
  const scale = sr.width / width;
  const bad = [];
  for (const el of stage.querySelectorAll('*')) {
    const cs = getComputedStyle(el);
    if (cs.opacity === '0' || cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    const left = (r.left - sr.left) / scale;
    const top = (r.top - sr.top) / scale;
    const right = (r.right - sr.left) / scale;
    const bottom = (r.bottom - sr.top) / scale;
    if (right > width + 6 || bottom > height + 6 || left < -6 || top < -6) {
      bad.push(`${el.tagName} ${String(el.className).slice(0, 60)} [${Math.round(left)},${Math.round(top)} -> ${Math.round(right)},${Math.round(bottom)}]`);
    }
  }
  return { overflow: bad.slice(0, 8), count: bad.length };
}
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:4173/")
    ap.add_argument("--total", type=int, default=12)
    ap.add_argument("--key", default="deck-slide", help="localStorage key holding the slide index")
    ap.add_argument("--stage", default="[data-deck-stage]")
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "deck-shots"))
    ap.add_argument("--wait", type=int, default=2200, help="ms to wait after each load")
    ap.add_argument("--chromium", default=os.environ.get("PLAYWRIGHT_CHROMIUM", ""),
                    help="optional path to a Chromium/Chrome binary")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    launch_kwargs = {}
    if args.chromium:
        launch_kwargs["executable_path"] = args.chromium

    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_kwargs)
        page = browser.new_page(viewport={"width": args.width, "height": args.height})
        errors: list[str] = []
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(args.url, wait_until="load", timeout=60000)
        worst = 0
        for i in range(args.total):
            page.evaluate(f"localStorage.setItem('{args.key}', '{i}')")
            page.reload(wait_until="load", timeout=60000)
            page.wait_for_timeout(args.wait)
            info = page.evaluate(OVERFLOW_JS, {"selector": args.stage, "width": args.width, "height": args.height})
            if isinstance(info, dict) and info.get("error"):
                print(f"slide {i + 1:02d}: {info['error']}")
                break
            worst = max(worst, info.get("count", 0))
            print(f"slide {i + 1:02d} overflow: {info['overflow'] if info['count'] else 'ok'}")
            page.screenshot(path=str(out / f"s{i + 1:02d}.png"))
        print(f"CONSOLE ERRORS: {len(errors)}")
        for msg in errors[:10]:
            print(" ", msg[:200])
        print(f"screenshots: {out}")
        browser.close()
        return 1 if worst or errors else 0


if __name__ == "__main__":
    sys.exit(main())

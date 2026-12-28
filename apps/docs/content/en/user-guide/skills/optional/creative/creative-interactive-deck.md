---
title: "Interactive Deck — Build animated React slide decks with React Bits"
sidebar_label: "Interactive Deck"
description: "Build animated React slide decks with React Bits"
---

<!-- This page is auto-generated from the skill's SKILL.md by apps/docs/scripts/generate-skill-docs.py. Edit the source SKILL.md, not this page. -->

# Interactive Deck

Build animated React slide decks with React Bits.

## Skill metadata

| | |
|---|---|
| Source | Optional — install with `hermes skills install official/creative/interactive-deck` |
| Path | `optional-skills/creative/interactive-deck` |
| Version | `0.1.0` |
| Author | Dashiming (dashiming), Hermes Agent |
| License | MIT |
| Platforms | linux, macos, windows |
| Tags | `Presentation`, `Slides`, `React`, `React-Bits`, `Motion`, `Deck`, `Netlify` |
| Related skills | [`claude-design`](../../bundled/creative/creative-claude-design.md), [`publish-site`](../../optional/web-development/web-development-publish-site.md), [`cloudflare-temporary-deploy`](../../optional/web-development/web-development-cloudflare-temporary-deploy.md), [`hyperframes`](../../optional/creative/creative-hyperframes.md) |

## Reference: full SKILL.md

:::info
The following is the complete skill definition that Hermes loads when this skill is triggered. This is what the agent sees as instructions when the skill is active.
:::

# Interactive Deck Skill

Builds a self-contained, 16:9, keyboard-driven slide deck as a React + Vite site with
React Bits motion, then verifies it in a headless browser and deploys it to static hosting.
It covers content fact-checking, design tokens, authoritative image sourcing, and mobile
hardening. It does not produce `.pptx` files — use a pptx skill when an Office file is the
deliverable.

Design tokens, font stacks and the per-component motion map live in
`references/design-system.md`. Package versions, licences and repos live in
`references/open-source-stack.md`.

## When to Use

- The user wants a "web PPT", "slide deck", "演示 / 幻灯片" that runs in a browser, ideally with React Bits visuals.
- The user wants an existing deck restyled, re-sourced with official material, branded with a logo, or fixed on mobile.
- Don't use for: static `.pptx` deliverables, video exports (use `hyperframes`), or a one-shot marketing page (use `claude-design`).

## Prerequisites

- Node 20+ with npm/npx; `git` and `gh` only if you will publish the result.
- Python 3 with `playwright` and `pillow` for the verification scripts:
  `terminal(command="python -m pip install playwright pillow && python -m playwright install chromium")`.
- Optional: a static host CLI (Netlify, Cloudflare Pages) and a proxy export if GitHub/npm are blocked on this network.
- Wikimedia/Unsplash/Pexels are often unreachable or bot-blocked; plan on official brand sites and vendor CDNs for imagery (see `references/authoritative-sources.md`).

## How to Run

Do the work in a fresh project directory; implement with your normal editing tools
(`write_file`, `patch`) or delegate the implementation to a coding CLI with a complete brief
(see the `claude-code` skill). Keep this skill loaded while iterating.

```bash
npx create-vite@latest <deck-dir> --template react-ts --no-interactive
cd <deck-dir> && npm install
npm install -D tailwindcss @tailwindcss/vite
npx shadcn@latest init
npx shadcn@latest add @react-bits/Aurora-TS-TW @react-bits/SplitText-TS-TW @react-bits/BlurText-TS-TW @react-bits/ShinyText-TS-TW @react-bits/CountUp-TS-TW @react-bits/AnimatedContent-TS-TW
```

Run the dev server or production preview with `terminal(command="npm run dev")` /
`terminal(command="npx vite preview --port 4173")`, and screenshot every slide with
`scripts/shoot_deck.py`.

## Quick Reference

| Task | Command (via `terminal`) |
| --- | --- |
| Scaffold | `npx create-vite@latest <dir> --template react-ts --no-interactive` |
| Tailwind v4 plugin | `npm install -D tailwindcss @tailwindcss/vite` then add `tailwindcss()` to `vite.config.ts` |
| Add React Bits | `npx shadcn@latest add @react-bits/<Name>-TS-TW` |
| Registry entry | `components.json`: `"registries": { "@react-bits": "https://reactbits.dev/r/{name}.json" }` |
| Build | `npm run build` |
| Screenshot all slides | `python scripts/shoot_deck.py --url http://localhost:4173/ --total 18 --key deck-slide` |
| Contact sheet | `python scripts/contact_sheet.py <dir>` |
| Deploy (Netlify) | `netlify sites:create -a <account> -n <name> --disable-linking --json` then `netlify deploy --prod --dir=dist --site <site-id>` |

## Procedure

1. **Verify the subject before designing.** Use `web_search` + `web_extract` against primary
   sources (official announcement pages, standards bodies, vendor docs) and record the exact
   numbers, dates and names. Sample hex values from official swatch images with Pillow and
   compute every contrast ratio you print. Completion: every factual slide traces to a URL
   you actually opened this session.
2. **Pick tokens and typography.** Copy the token block, type scale and font links from
   `references/design-system.md` and replace the example palette with the topic's. Completion:
   `src/index.css` carries `@theme` tokens and `index.html` loads the font families.
3. **Build the deck skeleton.** Fixed 1920x1080 stage scaled to the viewport, one component per
   slide under `src/slides/`, a shared `SlideFrame` (header label, footer with `pr-[320px]`, page
   counter), `SLIDES: ComponentType[]` with **only the active slide mounted**, keyboard and
   button navigation, fullscreen, click-to-copy swatches, and a `localStorage` page index whose
   key changes whenever slide order changes. Completion: 12-20 slides navigable to both ends with
   zero console errors.
4. **Apply motion per the map.** Use each React Bits component for one job as listed in
   `references/design-system.md` (Aurora on cover/closing, SplitText on short titles, BlurText on
   an intro paragraph, ShinyText on one display word, CountUp on hero numbers, AnimatedContent on
   body blocks). Completion: no more than two or three animated elements per slide, and
   `prefers-reduced-motion` disables them.
5. **Source examples from authority.** Replace hand-drawn "examples" with official imagery,
   product pages or real screenshots, each with a caption naming the source and a link; state
   clearly that copyrighted images are cited for commentary. See
   `references/authoritative-sources.md` for download patterns and the screenshot recipe.
6. **Verify in a real browser.** Run `scripts/shoot_deck.py` at 1920x1080 (it asserts every
   visible element stays inside the stage and logs console errors), inspect the screenshots with
   `vision_analyze`, and fix clipping or overflow before reporting. Completion: zero overflow
   findings, zero console errors, and every slide inspected.
7. **Harden for phones.** Follow `references/mobile-and-deploy.md`: single mounted slide, no
   WebGL background on coarse pointers, debounced `resize` with a scale threshold, swipe
   navigation, `overscroll-behavior: none`. Completion: on a 390x844 DPR-3 emulation the page
   reports 0 canvases, under ~120 DOM nodes, and no errors.
8. **Deploy and re-verify live.** Deploy `dist/` to the host, then repeat the checks against the
   public URL on desktop and mobile emulation. Completion: production URL loads with all assets,
   favicon, navigation to the last slide, and zero console errors.

## Pitfalls

1. **Mounting every slide at once** is the single biggest defect: 18 slides means multiple WebGL
   canvases and every rAF loop alive together, which shows up as flicker on phones. Render
   `SLIDES[index]` only.
2. **`SplitText` on long Chinese/CJK sentences loses trailing characters** — keep it for short
   Latin titles and use a plain heading or `BlurText` otherwise.
3. **Fixed-height card components (`TiltedCard`) leave large blank areas** or hide content when
   their container height is guessed wrong; prefer plain cards with content-driven height.
4. **Global bottom-right controls overlap slide footers** unless the footer reserves space
   (`pr-[320px]`); check on every page, including the cover's corner swatch.
5. **Font-preview cards clip sample text** — cap sample size, use a 2-character sample on narrow
   cards, and wrap with `whitespace-nowrap` only when the width is known.
6. **Brand lockups**: if the logo asset already contains the name, do not print the name again;
   low-resolution logos should render under ~40 px tall.
7. **Netlify injects a badge iframe (`iframe#nl-badge-frame`) that covers the corner controls**;
   hide it with a `<style>` rule in `index.html` if the user agrees.
8. **Do not trust image search engines for "authoritative" material** — `site:` filters are
   dropped on some regional Bing endpoints and results carry unclear licences.
9. **`resize` fires continuously on mobile** while the browser chrome animates; always debounce
   and threshold before `setState`, and listen to `visualViewport.resize` too.

## Verification

- [ ] `npm run build` passes with no TypeScript errors.
- [ ] `scripts/shoot_deck.py` reports no overflow and zero console errors for every slide.
- [ ] Screenshots reviewed with `vision_analyze`; no clipped titles or blank cards.
- [ ] Every factual claim, image and quote names its source and link on the slide.
- [ ] Mobile emulation: 0 canvases, fewer than ~120 DOM nodes, swipe and buttons reach the last slide.
- [ ] Live URL (if deployed) passes the same desktop + mobile checks; favicon and logo load.

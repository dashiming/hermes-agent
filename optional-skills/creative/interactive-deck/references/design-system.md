# Design System and Motion Map

A tested starting point taken from a live deck (PANTONE 14-4812 "Aqua Splash" 2027 + CJK
typography). Swap the palette and copy; keep the structure, ratios and motion rules.

## Visual direction

"Editorial aquatic x Swiss print": generous margins, left-aligned type, asymmetric grids,
1px hairline rules, flat rectangular swatches (2px radius), serif display type against tight
sans body text and a mono face for hex values and code.

Avoid: glassmorphism, rainbow gradient headings, glowing shadows, centred stacks on every
slide, repeated rounded-icon cards, pure black `#000`.

Rhythm: alternate dark and light slides (cover dark, content light, chapter dark, closing
dark). Safe margins 96 px sides / 64 px top / 56 px bottom on a 1920x1080 stage.

## Tokens (`src/index.css`, Tailwind v4 `@theme`)

```css
@theme {
  --color-aqua-50: #eaf7f6;  --color-aqua-100: #d2efec; --color-aqua-200: #aee2e0;
  --color-aqua-300: #85ced1; /* primary */  --color-aqua-400: #5fb6bc;
  --color-aqua-500: #3d98a2; --color-aqua-600: #1e7c86; --color-aqua-700: #14606b;
  --color-aqua-800: #0e4a53;
  --color-ink: #0b2a2e;  --color-ink-soft: #3a5a5f;   /* never pure black */
  --color-paper: #f2f7f5; --color-warm-white: #f4efe5;
  --color-deep: #06191c;  --color-card-dark: #0b2a2e;
  --color-sand: #c1a58d;  --color-oxblood: #5b1f2a; --color-gold: #bb9212;
}
```

Rules proven by the example:
- 60-30-10: neutral ground 60%, primary 30%, one dark or warm accent 10%.
- Primary works as a large ground with ink text (8.48:1) or as a small highlight — never as a
  button behind white text (1.8:1). Buttons use the 700 step (white on `#14606b` = 7.2:1).
- Shadows use the ink colour at low alpha (`rgba(11,42,46,.12)`), never grey or black.
- Dark slides: ground `#06191c` / `#0b2a2e`, text `#d2efec`, primary dropped to `#5fb6bc`.

## Typography

```css
--font-display: 'Instrument Serif', 'Noto Serif SC', 'Songti SC', serif;   /* Latin display */
--font-serif-sc: 'Noto Serif SC', 'Songti SC', serif;                      /* CJK display */
--font-sans: 'Space Grotesk', 'Noto Sans SC', 'PingFang SC', 'Microsoft YaHei', sans-serif;
--font-mono: 'JetBrains Mono', ui-monospace, monospace;
```

- Latin face first in the sans stack so Latin glyphs come from Space Grotesk and CJK falls back
  to Noto Sans SC.
- Scale on the 1920 canvas: Display 88/1.05, H1 64/1.15, H2 44/1.2, H3 30/1.3, Body 16/1.7,
  Caption 12/1.5, Mono 14/1.6. Web scale (px): 12 14 16 20 24 32 40 56 (major third ~1.25).
- At most three weights (400/500/700), left-aligned, 25-40 CJK characters per line.
- One Google Fonts link plus the jsDelivr CSS for webfonts not on Google:

```text
https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=Noto+Serif+SC:wght@500;700;900&family=Noto+Sans+SC:wght@300;400;500;700&family=Space+Grotesk:wght@400;500;700&family=JetBrains+Mono:wght@400;500&family=ZCOOL+QingKe+HuangYou&family=ZCOOL+XiaoWei&family=ZCOOL+KuaiLe&family=LXGW+WenKai+TC:wght@400;700&display=swap
https://cdn.jsdelivr.net/npm/lxgw-wenkai-webfont@1.7.0/style.css   (LXGW WenKai)
https://cdn.jsdelivr.net/npm/misans/lib/Normal/MiSans-Normal.min.css  (MiSans)
```

Font-comparison cards render their sample in the actual family when a webfont exists; for
families distributed only as downloads (Alibaba PuHuiTi, HarmonyOS Sans, OPPO Sans, Smiley Sans)
show a substitute and label the card "preview after install".

## Stage, chrome and interactions

- Fixed stage `width:1920px; height:1080px; transform: scale(min(vw/1920, vh/1080))`, centred in a
  `#06191c` letterbox, `overflow:hidden` everywhere.
- `SLIDES: ComponentType[]`; render only `SLIDES[index]` inside a keyed wrapper with a 260 ms
  fade/rise CSS entrance (180 ms on phones, disabled under `prefers-reduced-motion`).
- Global controls at `right-6 bottom-5`: page counter `03 / 18`, prev/next, fullscreen, 3 px
  progress bar on the bottom edge. Slide footers reserve `pr-[320px]`.
- Keymap: arrows / Space / PageUp-Down / Home / End / `F`. Click any swatch copies its hex with a
  1.6 s toast. Touch: horizontal swipe over 50 px changes slides. `localStorage` stores the index.
- `SlideFrame` header: section label left, the deck's own colour/theme tag right; footer: source
  note left, counter right (owned by App).

## Motion map (React Bits)

| Component | Where it is used | Settings that worked |
| --- | --- | --- |
| Aurora | cover and closing slide, desktop only | `colorStops={['#85CED1','#1E7C86','#0B2A2E']} amplitude={0.9} blend={0.6} speed={0.4} opacity={0.5} mouseInteraction={false}`; overlay a dark gradient `rgba(6,25,28,.72 -> .55 -> .82)` so text stays legible |
| SplitText | every slide title | `trigger="load" splitType="chars" effect="rise"` for Latin, `effect="fade"` for short CJK |
| BlurText | cover intro sentence | `trigger="load" delay={1300} stepDuration={0.35}` |
| ShinyText | one display word (chapter title, closing wordmark) | slow shimmer only; skip rAF on coarse pointers |
| CountUp | hero numbers (spec slide, phone mock) | numbers must be real values from the fact-check step |
| AnimatedContent | one or two body blocks per slide | don't wrap every element |
| SpotlightCard | grid of cards (e.g. font cards) | pointer spotlight only; keep ambient off |
| GradientText | optional | resident rAF, skip on coarse pointers |

Motion rules:
- Motion serves entrance only; no looping marquees. Two or three animated elements per slide max.
- Entrance 260 ms / 10 px translation; `prefers-reduced-motion` turns all of it off.
- Mounting only the active slide removes background rAF work for free.
- Verify counts: desktop cover has 1 canvas; a phone emulation has 0 canvases and ~70 DOM nodes.

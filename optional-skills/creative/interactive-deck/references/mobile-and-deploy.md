# Mobile Hardening and Deployment

## Why a deck flickers on phones

Symptom: the page flashes or jitters when opened on a phone while it looks fine on desktop.
Causes seen in practice:

1. Every slide is mounted at once, so several 1920x1080 WebGL canvases and every rAF loop run
   together. At DPR 3 the Aurora backing store reaches ~5760x3240, the GPU context is lost and
   recreated, and the screen flashes.
2. The mobile browser bar animates on scroll, firing `resize` continuously; recomputing the stage
   scale and re-rendering on each event makes the whole page shimmer.
3. Infinite text shimmer loops (ShinyText, GradientText) keep painting off-screen content.

## Fix checklist

- Render only the active slide: `createElement(SLIDES[index])` inside a `key={index}` wrapper
  with a CSS entrance animation. This alone takes the phone to 0 canvases and ~70 DOM nodes.
- Add `useIsMobile()` using `matchMedia('(max-width: 820px), (pointer: coarse)')` with a `change`
  listener. On matches:
  - do not mount Aurora; use a static `radial-gradient(...)` background with the same overlay;
  - skip the rAF loops in ShinyText / GradientText (render the static text colour);
- Debounce `resize` by 150 ms and ignore changes under 1% of the current scale
  (`Math.abs(next - prev) > 0.01`); also listen to `window.visualViewport.resize`.
- CSS: `html, body, #root { height: 100%; overscroll-behavior: none; }`,
  `body { -webkit-tap-highlight-color: transparent; }`, stage `touch-action: pan-y`.
- Touch navigation: on `touchstart`/`touchend` over the stage, horizontal delta over 50 px and
  larger than the vertical delta changes the slide (left swipe = next).
- A 16:9 stage in portrait is intentionally small; do not re-flow slides to mobile. Offer a
  separate mobile layout only when the user asks for it.

Verify with Playwright at 390x844, DPR 3, `is_mobile=True, has_touch=True`: 0 canvases, fewer
than ~120 nodes, swipe and buttons reach the last slide, zero console errors. Desktop
1920x1080 still has the Aurora canvas and the full text.

## Deploying to Netlify

```bash
netlify sites:create -a <account-slug> -n <site-name> --disable-linking --json   # note the site id
npm run build
netlify deploy --prod --dir=dist --site <site-id>
```

- Add `netlify.toml` with `[build] command = "npm run build"` and `publish = "dist"`.
- Vite `base: './'` plus assets under `public/` keeps the build portable to sub-paths.
- Netlify injects `iframe#nl-badge-frame` ("Powered by Netlify"), which lands on top of the
  deck's bottom-right controls. Hide it in `index.html` with
  `<style>iframe#nl-badge-frame{display:none!important}</style>` if the user agrees.
- Always re-run the browser checks against the production URL afterwards: page loads, favicon
  and logo return 200, navigation reaches the last slide, zero console errors.

Other hosts work the same way: any static host serving `dist/` with the `refs/` directory.

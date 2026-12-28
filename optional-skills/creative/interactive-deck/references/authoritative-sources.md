# Authoritative Sources and Citations

Decks that quote a colour, a standard or a trend are judged on their sources. Prefer primary
pages over secondary blogs, and put the source on the slide, not only in the appendix.

## Where to look first

1. The official announcement or category page (e.g. the vendor's "colour of the year" article,
   the standard's documentation, the product page).
2. The official application or "how to use it" article, which usually ships photography for the
   categories your deck needs (apparel, interiors, accessories, packaging, digital).
3. Reputable trade press for runway or real-world examples (e.g. Vogue runway reviews,
   Architectural Digest galleries) — cite the article title, outlet and URL.
4. Brand product pages for product examples — quote the official product name, material and
   price exactly.

## Downloading official imagery

- Vendor images usually sit behind a CDN whose URL already contains the path; append sizing
  parameters (`?w=1600&q=85&fm=jpg`) instead of pulling originals.
- Keep every file under `public/refs/` and reference it as
  `` `${import.meta.env.BASE_URL}refs/<file>` `` so the site works from a sub-path.
- Write a caption for each asset with source, attribution name if given, and a plain copyright
  note: "image: <source> · <credit> — copyright belongs to the original owner, cited for
  commentary".

## Screenshots of official pages

Real screenshots are the strongest "web example" material. With Python Playwright:

```python
pg.goto(url, wait_until="domcontentloaded", timeout=60000)
pg.wait_for_timeout(5000)
# dismiss consent / newsletter overlays before capturing
for label in ("Accept", "ACCEPT ALL COOKIES", "UPDATE PREFERENCES"):
    btn = pg.get_by_role("button", name=label)
    if btn.count() and btn.first.is_visible():
        btn.first.click(timeout=2500)
pg.wait_for_timeout(2500)
pg.screenshot(path="public/refs/web-example.jpg")
```

Capture at 1600x1000 with `--hide-scrollbars`, and record the capture date in the caption.
If the site is geo-blocked, launch the browser with `proxy={"server": os.environ["HTTPS_PROXY"]}`.

## What does not work reliably

- Regional Bing image endpoints drop `site:` filters and return off-topic, unlicensed images.
- Unsplash, Pexels and Openverse are often bot-blocked or rate-limited from CI/home networks;
  Wikimedia Commons has largely historical or ethnographic material, rarely modern mood boards.
- Hot-linking assets to the deck makes it break offline and on other networks; download them
  and keep the source note.

## On-slide citation pattern

- Footer: `Sources: <outlet> <page name> (<date>); screenshots captured <date>.`
- Photo caption directly under the image: what it shows, who made it, where it came from.
- Closing slide: one line per source class (official data, media cases, product references, font
  licences, image copyright).
- Never print a stat you computed (contrast ratio, share) without the formula or tool note.

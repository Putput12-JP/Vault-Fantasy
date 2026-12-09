# Performance audit, 2026-12-09

Measured with Lighthouse 12 (mobile emulation) on production, and with browser resource timing on a local copy.

## Where the weight is

`index.html` is 4.85 MB raw, 1.74 MB gzipped (what visitors download). Breakdown of the raw size:

| Part | Raw | Gzipped |
|---|---|---|
| 38 inline scripts | 3.78 MB | 1.38 MB |
| 16 base64 images | 0.98 MB | 0.67 MB |
| 34 inline style blocks | 0.68 MB | 0.14 MB |

Largest single pieces:

| Piece | Raw |
|---|---|
| Script starting "ESPN Schedule Cache" | 1.27 MB |
| Inlined `betting-app.js` | 0.59 MB |
| `vault-marketing-inline` (base64 marketing images) | 0.59 MB |
| `vf-logo-inline` (base64 logo fallbacks) | 0.14 MB |

Everything else the app loads (fonts, CSS, images) was under 300 KB at first paint, so the document itself is the lever.

The big image files in the repo (`marketing/vault-promo.png` 1.6 MB, `vault-shield.jpg` 474 KB, `x-banner.png`) are not loaded by any page. They only cost repo size. `og-image.png` (340 KB) is fetched by link-preview crawlers, not visitors.

## Done in this pull request

- Fonts: 43 font files, 42 `@font-face` rules, 1.77 MB if every face were fetched. Six files per family were byte-identical copies of one variable font. Now 12 rules, 13 files, 416 KB. The sign-in page used to download 7 font files (237 KB); it now downloads 2 (66 KB).
- Sign-in page: the animated Spline background (about 300 KB plus WebGL) now loads after the page has finished, fades in, and is skipped for reduced-motion and data-saver visitors. Its LCP element was a text line that waited about 6.2 s on render delay.
- Fonts preloaded on the sign-in page.
- `perf-budget.json`, `scripts/check_lighthouse.py` and `.github/workflows/lighthouse.yml`: a weekly check of the live pages against score floors.

## Not done, needs a decision

1. **Move the inlined marketing and logo images out of `index.html`** (0.73 MB raw, about 0.65 MB gzipped, so roughly 37% of the wire size). The files they would load from (`assets/...`) do not exist today, which is also why the page makes 10 wasted 404s per load. The inline copies exist so a lone `index.html` works without `assets/` (the Claude Design hand-off). Doing this changes that workflow, so it is your call.
2. **Lazy-load the 1.27 MB ESPN schedule cache** as a data file fetched when a schedule is first needed. It is data, not code, so this is a contained change, but it needs a look at who reads it at boot.
3. **Split `betting-app.js` back out** (0.59 MB). It was inlined; as a separate cacheable file it would not re-download on every `index.html` change.
4. **Longer term:** split the 3.78 MB of inline script by page so the first screen only ships what it needs. Large project; scope it separately.

## Measured baseline (production, 2026-12-09)

| Page | Perf | A11y | Best practices | SEO | Size |
|---|---|---|---|---|---|
| login.html | 66 | 100 | 96 | 82 | 2,434 KiB |
| calculators.html | 97 | 95 | 96 | 100 | 239 KiB |

login.html: FCP 4.1 s, LCP 6.9 s, TBT 60 ms, CLS 0.
SEO 82 on login is the missing meta description (fixed in the SEO pull request).

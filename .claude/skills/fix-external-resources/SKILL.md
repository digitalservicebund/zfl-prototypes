---
name: fix-external-resources
description: Make a prototype self-contained by replacing fonts, scripts, styles and embeds loaded from third-party servers (Google Fonts, Tailwind CDN, JS CDNs, …) with local files, without changing how the page looks. Use when the "Scan for external resources" workflow or its Slack message reports findings, or when asked to fix, self-host or remove external resources/CDNs/Google Fonts in a prototype. Takes a file or folder path.
---

# Fix external resources

Goal: `python3 .github/scripts/scan_external.py <path>` exits 0, and the page looks and works the same as before, even with the network switched off. Findings this skill doesn't fix (JS libraries, embeds, API requests; see below) may remain, but must be listed in the report.

Work on the path you were given (a file or a prototype folder). If none was given, run the scanner on the repo and ask which findings to fix. Don't commit unless asked.

## 1. Before you change anything

1. Run `python3 .github/scripts/scan_external.py <path>` and note every finding.
2. Screenshot each affected HTML page **online** as the baseline, into a scratch directory outside the repo:
   `bash .claude/skills/fix-external-resources/scripts/screenshot.sh <page.html> <scratch>/before-<name>.png`
   It prints the page's console messages; note any errors that were already there. (Headless Chrome may need to run outside a sandbox.)

## 2. Fix each finding

Keep the diff minimal: change only what loads external resources, keep the author's markup and formatting. Put new files in an `assets/` folder next to the page (fonts in `assets/fonts/`) and reference them with relative paths. Pages in the same folder share `assets/`.

**Google Fonts** (`fonts.googleapis.com`, `fonts.gstatic.com`)
- Run the helper with the page's Google Fonts URL(s):
  `python3 .claude/skills/fix-external-resources/scripts/self_host_google_fonts.py <folder>/assets/fonts '<url>' ['<url>' …]`
  It downloads the `latin` and `latin-ext` subsets (pass `--subsets` for more, e.g. for Greek text) and writes `fonts.css`.
- Icon fonts (Material Symbols / Material Icons): find the icon names the pages actually use (the ligature text inside the icon elements, e.g. `<span class="ms">arrow_forward</span>`, across all pages sharing the fonts) and add `&icon_names=<name>,<name>,…` to the URL. That shrinks the font from ~1 MB to a few KB without touching the markup.
- Replace the `<link …fonts.googleapis.com…>` (or CSS `@import`) with `<link rel="stylesheet" href="assets/fonts/fonts.css">` and delete `preconnect` links to Google.

**Other font services**: self-host only if the license allows it (OFL / Apache, e.g. Font Awesome Free, Bunny Fonts). Adobe Fonts (Typekit) may not be self-hosted: replace them with a similar open font or a system font stack, and say so in your report.

**Tailwind Play CDN** (`cdn.tailwindcss.com`, Tailwind v3) — compile the CSS once with the Tailwind v3 CLI:
1. In a scratch directory outside the repo, create
   - `tailwind.config.js`: `module.exports = { content: ["<absolute path to page>"], ...<the object from the page's tailwind.config = {…} script> }`
   - `input.css`: `@tailwind base; @tailwind components; @tailwind utilities;` plus the content of any `<style type="text/tailwindcss">` blocks (those use `@apply` and need compiling).
   - For plugins in the CDN URL (`?plugins=forms,typography`), `npm i -D @tailwindcss/<plugin>@<v0.x matching Tailwind 3>` there and add them to `plugins`.
2. The CLI only sees class names written out in full in the page. Search the page's JavaScript for class names built at runtime (e.g. `'bg-' + color + '-500'`) and add them to `safelist`.
3. Build: `npx -y tailwindcss@3 -c tailwind.config.js -i input.css -o <folder>/assets/<page-name>.css --minify`
   (If npm can't write its cache, e.g. in a sandbox, prefix `npm_config_cache=<scratch>/npm-cache`.)
4. In the page, replace `<script src="https://cdn.tailwindcss.com…">` with `<link rel="stylesheet" href="assets/<page-name>.css">`, and delete the `tailwind.config = …` script and the `text/tailwindcss` style blocks. A leftover config script throws `tailwind is not defined`.
5. Tell the user the CSS must be rebuilt (step 3) if the page's classes change later.

**Other JS/CSS libraries from CDNs** (jsdelivr, unpkg, cdnjs, esm.sh, …): don't download or self-host them; we don't serve vendored libraries. Leave the reference as it is and list it in the report as unresolved, with what it's used for and a suggestion (e.g. "Chart.js draws one bar chart; could be a small inline SVG"). Only rewrite the page without the library if the user asks.

**Images, favicons, CSS backgrounds**: download into `assets/` and reference locally.

**Embeds and requests** (iframes like YouTube or Maps, `fetch`/WebSocket to APIs): these can't be made local mechanically. Ask the user, e.g. replace an embed with a link or screenshot. Don't remove functionality on your own.

## 3. Verify

1. `python3 .github/scripts/scan_external.py <path>` must exit 0, or report only the findings you deliberately left (see above).
2. Screenshot every changed page **offline**. Offline means anything still loaded from elsewhere breaks visibly, so for pages with deliberately left findings, take the after screenshot online instead. No new console errors may appear:
   `bash .claude/skills/fix-external-resources/scripts/screenshot.sh <page.html> <scratch>/after-<name>.png --offline`
3. Pixel-compare each pair (a similar-looking fallback font is easy to miss by eye):
   `uv run --no-project --with pillow python .claude/skills/fix-external-resources/scripts/compare.py <before.png> <after.png> <scratch>/diff-<name>.png`
   Look at the diff image for every page that isn't `identical`. Expected: identical, or a few dozen pixels of anti-aliasing on icons (subset icon fonts are hinted slightly differently). Text, colors and layout must match exactly. Without uv/Pillow, compare the screenshots visually.
4. If something differs, fix it and repeat.

## 4. Report

List per page what was replaced and which files were added (with sizes), anything you couldn't fix and why, and follow-ups the user needs to know (e.g. rebuilding Tailwind CSS after edits).

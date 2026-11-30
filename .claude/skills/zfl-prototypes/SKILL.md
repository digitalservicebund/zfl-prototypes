---
name: zfl-prototypes
description: Rules for HTML prototypes (Prototyp, Klickdummy, Mockup, Demo-Seite) that are shared via the zfl-prototypes repo on GitHub Pages - no external fonts, no external JavaScript, nothing loaded from other servers. Use whenever creating or changing such a prototype, or when the user mentions zfl-prototypes or sharing a prototype via GitHub Pages.
---

# ZfL prototypes

Prototypes are published on GitHub Pages and must not load anything from other servers:

- **Security:** an external script has full control over the page. If its server is hacked, so is the prototype.
- **Privacy:** every external request, even a font, sends visitors' IP addresses to a third party (GDPR).

## Rules

1. **No external fonts.** No Google Fonts or other font services. Use system fonts:
   `font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif;`
2. **No external JavaScript or CSS.** No CDN scripts or stylesheets: no Tailwind CDN, Bootstrap, React, Chart.js, icon libraries etc. Write plain CSS in a `<style>` block and plain JavaScript in a `<script>` block. Draw icons and charts as inline `<svg>`.
3. **No other external requests:** no images, videos or iframes (YouTube, Maps) from other sites, no API calls, no analytics. Put images next to the page and reference them with a relative path.

Normal links to other websites (`<a href="https://…">`) are fine.

Also: everything in the repo is public, so use made-up data only. No real personal data, passwords or API keys.

## Output

Build one self-contained HTML file in its own folder, e.g. `my-prototype/index.html`. Before finishing, check that no `src`, `<link href>`, `@import` or `url(…)` points to `http://`, `https://` or `//`.

If the user asks for something that needs an external resource, say so briefly and build it without one (e.g. an inline SVG chart instead of Chart.js).

After upload, a check in the repo reports remaining external resources to the dev team.

"""Download Google Fonts and write a local fonts.css that uses them.

Usage:
    python3 self_host_google_fonts.py OUT_DIR URL [URL ...] [--subsets latin,latin-ext]

URL is a fonts.googleapis.com/css2?... URL as found in the page (HTML entities
like &amp; are fine). Each family is fetched on its own, so text fonts are
split into unicode subsets and only the wanted ones are kept. For icon fonts
(Material Symbols / Material Icons), pass the icons you use via icon_names in
the URL, e.g. &icon_names=arrow_forward,info, to get a tiny font with just those.

Writes OUT_DIR/fonts.css and the .woff2 files it references (relative URLs),
then link it from the page instead of the Google URL:
    <link rel="stylesheet" href="assets/fonts/fonts.css">

Google Fonts are licensed under OFL or Apache 2.0, which allow self-hosting.
"""

from __future__ import annotations

import argparse
import html
import http.client
import re
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

# Google serves woff2 with unicode-range subsets only to modern browsers.
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
FONT_FACE = re.compile(r"(?:/\* (?P<subset>[\w-]+) \*/\s*)?@font-face\s*\{(?P<body>[^}]*)\}\s*")


def get(url: str, attempts: int = 3) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as r:
                return r.read()
        except (OSError, http.client.HTTPException) as e:  # URLError is an OSError
            if attempt == attempts:
                raise
            print(f"retrying {url} after: {e!r}", file=sys.stderr)
            time.sleep(attempt)
    raise AssertionError("unreachable")


def split_by_family(url: str) -> list[str]:
    """One css2 request per family; icon_names only goes to icon fonts."""
    params = parse_qsl(urlsplit(html.unescape(url)).query, keep_blank_values=True)
    families = [v for k, v in params if k == "family"]
    display = [("display", v) for k, v in params if k == "display"]
    icons = [v for k, v in params if k == "icon_names"]
    urls = []
    for family in families:
        query = [("family", family), *display]
        if family.startswith("Material") and icons:  # the API wants them sorted
            query.append(("icon_names", ",".join(sorted(icons[0].split(",")))))
        urls.append("https://fonts.googleapis.com/css2?" + urlencode(query, safe=":;@,"))
    return urls


def prop(body: str, name: str) -> str:
    m = re.search(rf"{name}:\s*([^;]+);", body)
    return m.group(1).strip().strip("'\"") if m else ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("urls", nargs="+")
    ap.add_argument(
        "--subsets",
        default="latin,latin-ext",
        help="unicode subsets to keep (default: latin,latin-ext)",
    )
    args = ap.parse_args()
    subsets = set(args.subsets.split(","))

    css_parts = []
    for url in args.urls:
        for family_url in split_by_family(url):
            css = get(family_url).decode()
            kept = [m for m in FONT_FACE.finditer(css) if m["subset"] in (None, *subsets)]
            rest = FONT_FACE.sub("", css).strip()  # e.g. .material-symbols-rounded {...}
            css_parts.append((family_url, kept, rest))

    # Variable fonts use one file for several weights: name those "var".
    weights = defaultdict(set)
    for _, kept, _ in css_parts:
        for m in kept:
            weights[re.search(r"url\(([^)]+)\)", m["body"]).group(1)].add(prop(m["body"], "font-weight"))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    names: dict[str, str] = {}
    out = [f"/* Self-hosted from Google Fonts on {date.today()} (OFL / Apache 2.0). */\n"]
    for family_url, kept, rest in css_parts:
        out.append(f"/* {family_url} */\n")
        for m in kept:
            body = m["body"]
            src = re.search(r"url\(([^)]+)\)", body).group(1)
            if src not in names:
                family = re.sub(r"\W+", "-", prop(body, "font-family").lower()).strip("-")
                weight = "var" if len(weights[src]) > 1 else prop(body, "font-weight")
                style = "-italic" if prop(body, "font-style") == "italic" else ""
                subset = f"-{m['subset']}" if m["subset"] else ""
                names[src] = f"{family}-{weight}{style}{subset}.woff2"
                (args.out_dir / names[src]).write_bytes(get(src))
            comment = f"/* {m['subset']} */\n" if m["subset"] else ""
            out.append(f"{comment}@font-face {{{body.replace(src, names[src])}}}\n")
        if rest:
            out.append(rest + "\n")

    (args.out_dir / "fonts.css").write_text("".join(out))
    for name in sorted(set(names.values())):
        size = (args.out_dir / name).stat().st_size
        print(f"{args.out_dir / name}  ({size // 1024} KB)")
    print(args.out_dir / "fonts.css")
    return 0


if __name__ == "__main__":
    sys.exit(main())

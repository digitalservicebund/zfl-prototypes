#!/usr/bin/env python3
"""Find resources that prototypes load from third-party servers.

- Security: external JavaScript runs with full control over the page; a
  compromised CDN can take it over (e.g. polyfill.io, 2024).
- Privacy: every external request, fonts included, leaks the visitor's IP.

Plain hyperlinks (<a href>) are fine and are ignored.

Usage:
    python3 .github/scripts/scan_external.py [PATH ...]
    python3 .github/scripts/scan_external.py --files-from list.txt --format json

PATH may be a file or a directory (scanned recursively). With no PATH and no
--files-from, the current directory is scanned.

Exit codes: 0 = nothing found, 1 = findings, 2 = usage error.
Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

SKIP_DIRS = {".git", ".github", ".claude", "node_modules"}
ALLOWED_HOSTS = {"digitalservicebund.github.io", "localhost", "127.0.0.1"}

FONT_HOSTS = {
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "use.typekit.net",
    "p.typekit.net",
    "fonts.bunny.net",
    "fonts.cdnfonts.com",
    "use.fontawesome.com",
    "api.fontshare.com",
    "cdn.fontshare.com",
}
FONT_EXTS = (".woff2", ".woff", ".ttf", ".otf", ".eot")

# <link rel=...> values that make the browser fetch or connect to the href.
LINK_RELS = {
    "stylesheet",
    "preload",
    "prefetch",
    "preconnect",
    "dns-prefetch",
    "modulepreload",
    "icon",
    "shortcut",
    "apple-touch-icon",
    "manifest",
}

LABELS = {"script": "JS", "font": "Font", "other": "Other"}

# An absolute or protocol-relative URL inside quotes or url(...).
URL = r"""((?:(?:https?|wss?):)?//[^\s'"`)<>;]+)"""

# @import "…", @import url(…), url(…)
CSS_URL = re.compile(rf"""(?:@import\s+(?:url\()?|url\()\s*['"]?{URL}""", re.IGNORECASE)
# import x from "…", import "…", import("…"), importScripts("…"), new Worker("…"),
# el.src = "…", el.setAttribute("src", "…")
JS_SCRIPT = re.compile(
    rf"""(?:\bimport\b[^;'"`]*?\bfrom|\bimport\s*\(?|importScripts\s*\(|Worker\s*\(|\.src\s*=|['"]src['"]\s*,)\s*['"`]{URL}"""
)
# fetch("…"), xhr.open("GET", "…"), new WebSocket("…"), new EventSource("…")
JS_REQUEST = re.compile(
    rf"""(?:\bfetch\s*\(|\.open\(\s*['"]\w+['"]\s*,|\b(?:WebSocket|EventSource)\s*\()\s*['"`]{URL}"""
)

# (regex, kind) per language. A URL from a font host or with a font file
# extension is always reported as "font", whatever the kind says.
CSS_PATTERNS = [(CSS_URL, "other")]
JS_PATTERNS = [(JS_SCRIPT, "script"), (JS_REQUEST, "other")]
PATTERNS_BY_EXT = {".css": CSS_PATTERNS, ".js": JS_PATTERNS, ".mjs": JS_PATTERNS}
HTML_EXTS = {".html", ".htm"}


@dataclass(frozen=True, order=True)
class Finding:
    file: str
    line: int
    kind: str  # "script", "font" or "other"
    host: str
    url: str


def external_host(url: str) -> str | None:
    """Return the host if the URL points to a third-party server, else None."""
    try:
        parts = urlsplit("https:" + url if url.startswith("//") else url)
        host = parts.hostname  # lower-cased; raises on malformed hosts
    except ValueError:
        return None
    if (
        parts.scheme in ("http", "https", "ws", "wss")
        and host
        and host not in ALLOWED_HOSTS
    ):
        return host
    return None


class Scanner(HTMLParser):
    """Collects the findings of one file: feed() it HTML, or call scan_code()."""

    def __init__(self, file: str):
        super().__init__()
        self.file = file
        self.findings: set[Finding] = set()
        self.code_patterns: list | None = None  # set while inside <script>/<style>

    def add(self, line: int, url: str, kind: str) -> None:
        url = url.strip()
        if host := external_host(url):
            if host in FONT_HOSTS or urlsplit(url).path.lower().endswith(FONT_EXTS):
                kind = "font"
            self.findings.add(Finding(self.file, line, kind, host, url))

    def scan_code(self, text: str, first_line: int, patterns: list) -> None:
        for regex, kind in patterns:
            for m in regex.finditer(text):
                self.add(first_line + text.count("\n", 0, m.start()), m.group(1), kind)

    # HTMLParser callbacks; tag and attribute names arrive lower-cased.

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        a = {name: value or "" for name, value in attrs}
        if "style" in a:
            self.scan_code(a["style"], line, CSS_PATTERNS)

        if tag == "script":
            self.code_patterns = JS_PATTERNS
            self.add(line, a.get("src", ""), "script")
        elif tag == "style":
            self.code_patterns = CSS_PATTERNS
        elif (
            tag == "link"
            and (rels := set(a.get("rel", "").lower().split())) & LINK_RELS
        ):
            as_ = a.get("as", "").lower()
            if as_ == "font":
                kind = "font"
            elif "modulepreload" in rels or as_ in ("script", "worker"):
                kind = "script"
            else:
                kind = "other"
            self.add(line, a.get("href", ""), kind)
        elif tag in ("iframe", "embed", "object"):
            self.add(line, a.get("src") or a.get("data") or "", "other")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.code_patterns = None

    def handle_data(self, data):
        if self.code_patterns:
            self.scan_code(data, self.getpos()[0], self.code_patterns)


def scan_file(path: Path, display: str) -> set[Finding]:
    text = path.read_text(encoding="utf-8", errors="replace")
    scanner = Scanner(display)
    ext = path.suffix.lower()
    if ext in HTML_EXTS:
        scanner.feed(text)
        scanner.close()
    else:
        scanner.scan_code(text, 1, PATTERNS_BY_EXT[ext])
    return scanner.findings


def collect(paths: list[str]) -> list[Path]:
    files: list[Path] = []
    for p in map(Path, paths):
        files += sorted(p.rglob("*")) if p.is_dir() else [p]
    return [
        f
        for f in files
        if f.suffix.lower() in HTML_EXTS | PATTERNS_BY_EXT.keys()
        and f.is_file()
        and not SKIP_DIRS & set(f.parts)
    ]


def gh_escape(value: str) -> str:
    """Escape a value for a GitHub workflow command (::warning ...)."""
    for char, code in [
        ("%", "%25"),
        ("\r", "%0D"),
        ("\n", "%0A"),
        (":", "%3A"),
        (",", "%2C"),
    ]:
        value = value.replace(char, code)
    return value


def output(findings: list[Finding], files_scanned: int, fmt: str) -> str:
    if fmt == "json":
        data = {
            "files_scanned": files_scanned,
            "findings": [asdict(f) for f in findings],
        }
        return json.dumps(data, indent=2)
    if fmt == "github":  # warning annotations on the commit and the workflow run
        return "\n".join(
            f"::warning file={gh_escape(f.file)},line={f.line},"
            f"title=External {LABELS[f.kind]}::{gh_escape(f.url)}"
            for f in findings
        )
    if not findings:
        return f"No external resources found ({files_scanned} file(s) scanned)."
    return "\n".join(f"{f.file}:{f.line}: [{LABELS[f.kind]}] {f.url}" for f in findings)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="*", help="files or directories to scan")
    ap.add_argument(
        "--files-from",
        metavar="FILE",
        help="read NUL- or newline-separated paths from FILE ('-' for stdin)",
    )
    ap.add_argument("--format", choices=["text", "json", "github"], default="text")
    args = ap.parse_args()

    paths = list(args.paths)
    if args.files_from:
        raw = (
            sys.stdin.read()
            if args.files_from == "-"
            else Path(args.files_from).read_text()
        )
        paths += filter(None, re.split(r"[\0\n]", raw))
    elif not paths:
        paths = ["."]

    files = collect(paths)
    findings: set[Finding] = set()
    for f in files:
        display = os.path.relpath(f).replace(os.sep, "/")
        try:
            findings |= scan_file(f, display)
        except Exception as e:  # noqa: BLE001 - one weird file must not break the scan
            print(f"warning: could not scan {display}: {e}", file=sys.stderr)

    result = sorted(findings)
    if text := output(result, len(files), args.format):
        print(text)
    return 1 if result else 0


if __name__ == "__main__":
    sys.exit(main())

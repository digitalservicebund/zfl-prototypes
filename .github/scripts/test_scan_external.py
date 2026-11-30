"""Tests for scan_external.py and slack_payload.jq.

Run from the repo root:
    python3 -m unittest discover -s .github/scripts -v
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import scan_external as se

SCRIPT_DIR = Path(__file__).resolve().parent
SCANNER = SCRIPT_DIR / "scan_external.py"
SLACK_JQ = SCRIPT_DIR / "slack_payload.jq"


def scan(text: str, ext: str = ".html") -> list[tuple[int, str, str]]:
    """Scan a snippet and return sorted (line, kind, host) tuples."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d, "page" + ext)
        p.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
        findings = se.scan_file(p, p.name)
    return sorted((f.line, f.kind, f.host) for f in findings)


def kinds(text: str, ext: str = ".html") -> list[tuple[str, str]]:
    """Like scan(), but without line numbers."""
    return [(k, h) for _, k, h in scan(text, ext)]


class TestExternalHost(unittest.TestCase):
    def test_absolute_and_protocol_relative(self):
        for url, host in [
            ("https://CDN.Example.com/x.js", "cdn.example.com"),
            ("http://example.com", "example.com"),
            ("//cdn.example.com/x.js", "cdn.example.com"),
            ("wss://socket.example.com", "socket.example.com"),
        ]:
            with self.subTest(url=url):
                self.assertEqual(se.external_host(url), host)

    def test_not_external(self):
        for url in [
            "",
            "local.js",
            "/abs/path.css",
            "./x.css",
            "../x.css",
            "data:font/woff2;base64,AAAA",
            "mailto:a@b.de",
            "javascript:void(0)",
            "https://digitalservicebund.github.io/zfl-prototypes/x.css",
            "http://localhost:8000/x.js",
            "http://127.0.0.1/x.js",
            "https://",
            "http://[broken",
        ]:
            with self.subTest(url=url):
                self.assertIsNone(se.external_host(url))


class TestHtmlTags(unittest.TestCase):
    def test_script_src(self):
        self.assertEqual(
            scan('<script src="https://cdn.tailwindcss.com"></script>'),
            [(1, "script", "cdn.tailwindcss.com")],
        )

    def test_link_rels_are_classified(self):
        html = """
            <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter">
            <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
            <link rel="preconnect" href="https://api.example.com">
            <link rel="dns-prefetch" href="//dns.example.com">
            <link rel="stylesheet" href="https://cdn.example.com/bootstrap.css">
            <link rel="preload" as="style" href="https://cdn.example.com/x.css">
            <link rel="preload" as="font" href="https://cdn.example.com/f">
            <link rel="preload" as="script" href="https://cdn.example.com/a.js">
            <link rel="modulepreload" href="https://esm.sh/react">
            <link rel="icon" href="https://cdn.example.com/favicon.ico">
            <link rel="shortcut icon" href="https://cdn.example.com/favicon2.ico">
        """
        self.assertEqual(
            scan(html),
            [
                (1, "font", "fonts.googleapis.com"),
                (2, "font", "fonts.gstatic.com"),
                (3, "other", "api.example.com"),
                (4, "other", "dns.example.com"),
                (5, "other", "cdn.example.com"),
                (6, "other", "cdn.example.com"),
                (7, "font", "cdn.example.com"),
                (8, "script", "cdn.example.com"),
                (9, "script", "esm.sh"),
                (10, "other", "cdn.example.com"),
                (11, "other", "cdn.example.com"),
            ],
        )

    def test_embeds(self):
        html = """
            <iframe src="https://www.youtube.com/embed/abc"></iframe>
            <embed src="https://cdn.example.com/x.swf">
            <object data="https://cdn.example.com/x.pdf"></object>
        """
        self.assertEqual(
            scan(html),
            [
                (1, "other", "www.youtube.com"),
                (2, "other", "cdn.example.com"),
                (3, "other", "cdn.example.com"),
            ],
        )

    def test_uppercase_tags_and_attributes(self):
        self.assertEqual(
            kinds('<SCRIPT SRC="https://cdn.example.com/a.js"></SCRIPT>'),
            [("script", "cdn.example.com")],
        )

    def test_unquoted_attribute(self):
        self.assertEqual(
            kinds("<script src=https://cdn.example.com/a.js></script>"),
            [("script", "cdn.example.com")],
        )

    def test_html_entities_in_attributes_are_decoded(self):
        scanner = se.Scanner("x")
        scanner.feed(
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?a=1&amp;b=2">'
        )
        (f,) = scanner.findings
        self.assertEqual(f.url, "https://fonts.googleapis.com/css2?a=1&b=2")


class TestIgnored(unittest.TestCase):
    def test_things_that_are_not_resource_loads(self):
        html = """
            <!doctype html>
            <link rel="canonical" href="https://example.org/x">
            <link rel="alternate" href="https://example.org/en">
            <link rel="stylesheet" href="css/local.css">
            <link rel="stylesheet" href="https://digitalservicebund.github.io/zfl-prototypes/x.css">
            <a href="https://cdn.tailwindcss.com">a plain link</a>
            <p>Text mentioning https://fonts.googleapis.com is fine</p>
            <img src="local.png">
            <script src="local.js"></script>
            <script>
              const ns = document.createElementNS("http://www.w3.org/2000/svg", "svg");
              window.location.href = "https://example.org";
              fetch("/api/local");
              // a comment about https://cdn.example.com/x.js
            </script>
            <style>
              .bg { background: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg"/>'); }
              .local { background: url(img/a.png); }
            </style>
            <!-- <script src="https://cdn.example.com/commented-out.js"></script> -->
        """
        self.assertEqual(scan(html), [])

    def test_link_without_href_or_rel(self):
        self.assertEqual(
            scan('<link rel="stylesheet"><link href="https://x.example.com/a.css">'),
            [],
        )


class TestCss(unittest.TestCase):
    def test_style_block(self):
        html = """
            <style>
              @import url("https://fonts.googleapis.com/css2?family=Roboto");
              @import "https://cdn.example.com/theme.css";
              @font-face { src: url(https://cdn.example.com/x.WOFF2?v=1) format("woff2"); }
              .hero { background-image: url( 'https://images.example.com/hero.jpg' ); }
            </style>
        """
        self.assertEqual(
            scan(html),
            [
                (2, "font", "fonts.googleapis.com"),
                (3, "other", "cdn.example.com"),
                (4, "font", "cdn.example.com"),
                (5, "other", "images.example.com"),
            ],
        )

    def test_import_url_is_reported_once(self):
        self.assertEqual(
            scan('<style>@import url("https://cdn.example.com/a.css");</style>'),
            [(1, "other", "cdn.example.com")],
        )

    def test_inline_style_attribute(self):
        self.assertEqual(
            scan(
                '<p>x</p>\n<div style="background:url(https://img.example.com/a.png)"></div>'
            ),
            [(2, "other", "img.example.com")],
        )

    def test_css_file(self):
        css = """
            body { color: red; }
            @import 'https://fonts.bunny.net/css?family=x';
        """
        self.assertEqual(scan(css, ".css"), [(2, "font", "fonts.bunny.net")])


class TestJavaScript(unittest.TestCase):
    def test_resource_loads(self):
        html = """
            <script type="module">
              import React from "https://esm.sh/react@18";
              import { a, b } from 'https://cdn.example.com/lib.js';
              import 'https://unpkg.com/side-effect.js';
              const m = await import('https://cdn.jsdelivr.net/npm/x');
              const w = new Worker("https://workers.example.com/w.js");
              const s = document.createElement('script'); s.src = 'https://evil.example.net/a.js';
              el.setAttribute('src', "https://attr.example.com/a.js");
              importScripts("https://importscripts.example.com/a.js");
              fetch(`https://api.example.com/data`);
              xhr.open('GET', 'https://xhr.example.com/data');
              new WebSocket("wss://socket.example.com");
              new EventSource("https://events.example.com/stream");
              new SharedWorker("https://shared.example.com/w.js");
            </script>
        """
        self.assertEqual(
            scan(html),
            [
                (2, "script", "esm.sh"),
                (3, "script", "cdn.example.com"),
                (4, "script", "unpkg.com"),
                (5, "script", "cdn.jsdelivr.net"),
                (6, "script", "workers.example.com"),
                (7, "script", "evil.example.net"),
                (8, "script", "attr.example.com"),
                (9, "script", "importscripts.example.com"),
                (10, "other", "api.example.com"),
                (11, "other", "xhr.example.com"),
                (12, "other", "socket.example.com"),
                (13, "other", "events.example.com"),
                (14, "script", "shared.example.com"),
            ],
        )

    def test_js_file(self):
        self.assertEqual(
            scan('let a;\nlet b;\nfetch("https://api.example.com/x")', ".mjs"),
            [(3, "other", "api.example.com")],
        )

    def test_line_numbers_in_later_script_block(self):
        html = "<p>1</p>\n<p>2</p>\n<script>\nlet a;\nfetch('https://api.example.com')\n</script>"
        self.assertEqual(scan(html), [(5, "other", "api.example.com")])


class TestRobustness(unittest.TestCase):
    def test_duplicates_on_same_line_collapse(self):
        self.assertEqual(
            len(scan('<script src="https://a.example.com/x.js"></script>' * 2)), 1
        )

    def test_malformed_html_does_not_crash(self):
        self.assertEqual(
            kinds('<div><script src="https://cdn.example.com/a.js"><p unclosed <<>>'),
            [("script", "cdn.example.com")],
        )

    def test_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "x.html")
            p.write_bytes(
                b'\xff\xfe<script src="https://cdn.example.com/a.js"></script>'
            )
            self.assertEqual(len(se.scan_file(p, "x.html")), 1)


class TestCollect(unittest.TestCase):
    def test_skips_dirs_and_other_extensions(self):
        with tempfile.TemporaryDirectory() as d:
            for rel in [
                "a/index.html",
                "a/style.css",
                "a/app.js",
                "a/x.mjs",
                "a/b.HTM",
                "a/readme.md",
                "a/pic.png",
                ".github/x.html",
                ".claude/x.html",
                "node_modules/x/y.js",
                ".git/x.html",
            ]:
                Path(d, rel).parent.mkdir(parents=True, exist_ok=True)
                Path(d, rel).write_text("")
            found = sorted(p.relative_to(d).as_posix() for p in se.collect([d]))
            self.assertEqual(
                found, ["a/app.js", "a/b.HTM", "a/index.html", "a/style.css", "a/x.mjs"]
            )

    def test_missing_paths_are_ignored(self):
        self.assertEqual(se.collect(["does/not/exist.html"]), [])


class TestOutput(unittest.TestCase):
    F = se.Finding(
        "my dir/a,b.html",
        7,
        "script",
        "cdn.example.com",
        "https://cdn.example.com/x.js?a=100%",
    )

    def test_json(self):
        data = json.loads(se.output([self.F], 3, "json"))
        self.assertEqual(data["files_scanned"], 3)
        self.assertEqual(data["findings"][0]["host"], "cdn.example.com")
        self.assertEqual(data["findings"][0]["line"], 7)

    def test_github_annotation_escaping(self):
        self.assertEqual(
            se.output([self.F], 1, "github"),
            "::warning file=my dir/a%2Cb.html,line=7,title=External JS::"
            "https%3A//cdn.example.com/x.js?a=100%25",
        )

    def test_text(self):
        self.assertEqual(
            se.output([self.F], 1, "text"),
            "my dir/a,b.html:7: [JS] https://cdn.example.com/x.js?a=100%",
        )
        self.assertIn("No external resources", se.output([], 4, "text"))


class TestCli(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        return subprocess.run(
            [sys.executable, str(SCANNER), *args],
            cwd=self.dir,
            input=stdin,
            capture_output=True,
            text=True,
            check=False,
        )

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        Path(self.dir, "bad dir").mkdir()
        Path(self.dir, "bad dir/a.html").write_text(
            '<script src="https://cdn.example.com/a.js"></script>'
        )
        Path(self.dir, "good.html").write_text("<p>hi</p>")

    def tearDown(self):
        self.tmp.cleanup()

    def test_exit_codes(self):
        self.assertEqual(self.run_cli("good.html").returncode, 0)
        r = self.run_cli()  # no args: scan current directory
        self.assertEqual(r.returncode, 1)
        self.assertIn("bad dir/a.html:1: [JS] https://cdn.example.com/a.js", r.stdout)
        self.assertEqual(self.run_cli("--format", "nope").returncode, 2)

    def test_files_from_nul_separated_stdin(self):
        r = self.run_cli(
            "--files-from",
            "-",
            "--format",
            "json",
            stdin="bad dir/a.html\0good.html\0deleted.html\0README.md\0",
        )
        self.assertEqual(r.returncode, 1)
        data = json.loads(r.stdout)
        self.assertEqual(data["files_scanned"], 2)
        self.assertEqual([f["file"] for f in data["findings"]], ["bad dir/a.html"])

    def test_empty_files_from_scans_nothing(self):
        r = self.run_cli("--files-from", "-", stdin="")
        self.assertEqual(r.returncode, 0)
        self.assertIn("0 file(s) scanned", r.stdout)


@unittest.skipUnless(shutil.which("jq"), "jq not installed")
class TestSlackPayload(unittest.TestCase):
    def payload(self, findings):
        args = {
            "channel": "C1",
            "actor": "a<b>",
            "sha": "0123456789abcdef",
            "commit_url": "C",
            "run_url": "R",
            "pages_base": "P/",
            "blob_base": "B",
        }
        cmd = ["jq", "-f", str(SLACK_JQ)]
        for k, v in args.items():
            cmd += ["--arg", k, v]
        r = subprocess.run(
            cmd,
            input=json.dumps({"findings": findings}),
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(r.stdout)

    @staticmethod
    def finding(file="a/x.html", line=1, kind="font", host="fonts.googleapis.com"):
        return {
            "file": file,
            "line": line,
            "kind": kind,
            "host": host,
            "url": f"https://{host}/",
        }

    def test_message_content_and_escaping(self):
        p = self.payload(
            [
                self.finding("my dir/x.html", 8),
                self.finding("b.html", 2, "script", "cdn.example.com"),
            ]
        )
        self.assertEqual(p["channel"], "C1")
        self.assertEqual(
            p["text"], "Prototype scan found 2 external resource(s) in 2 file(s)"
        )
        self.assertIn("<C|0123456> by a&lt;b&gt;", p["blocks"][0]["text"]["text"])
        files = [b["text"]["text"] for b in p["blocks"][1:-1]]
        self.assertEqual(
            files[0],
            "*<P/b.html|b.html>*\n   🔴 JS `cdn.example.com` (<B/b.html#L2|line 2>)",
        )
        self.assertIn("*<P/my%20dir/x.html|my dir/x.html>*", files[1])
        self.assertIn("🟠 Font `fonts.googleapis.com`", files[1])
        self.assertIn("<B/my%20dir/x.html#L8|line 8>", files[1])
        self.assertEqual(p["blocks"][-1]["type"], "context")
        self.assertEqual(
            p["blocks"][-1]["elements"][0]["text"],
            'Fix with Claude Code: `/fix-external-resources "my dir" b.html` · <R|Workflow run>',
        )

    def test_respects_slack_limits(self):
        many = [
            self.finding(f"f{i:02}.html", line)
            for i in range(45)
            for line in range(1, 13)
        ]
        p = self.payload(many)
        self.assertLessEqual(len(p["blocks"]), 50)
        self.assertIn("… and 2 more", p["blocks"][1]["text"]["text"])
        self.assertIn("… and 5 more file(s)", p["blocks"][-2]["elements"][0]["text"])
        for b in p["blocks"]:
            if b["type"] == "section":
                self.assertLessEqual(len(b["text"]["text"]), 3000)


if __name__ == "__main__":
    unittest.main()

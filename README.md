# zfl-prototypes

Space for ZfL prototypes that get deployed via GitHub Pages.

## Deploying a prototype

1. Add your HTML file(s) to the repo, ideally in their own folder, e.g. `my-prototype/index.html`
2. Commit and push to `main`
3. After a minute or two, find it at
   `https://digitalservicebund.github.io/zfl-prototypes/<path-to-file>`
   e.g. https://digitalservicebund.github.io/zfl-prototypes/my-prototype/

An `index.html` is served at its folder's URL, so you can leave it out of the link. Any other file needs its full name, e.g. `.../my-prototype/variant-b.html`.

> ⚠️ Everything pushed here is publicly accessible. Don't include real user data or secrets.

## Keep prototypes self-contained

Don't load anything from other servers (Google Fonts, CDN scripts like Tailwind, embeds):

- **Security:** external scripts have full control over your page. If their server gets hacked, so does your prototype.
- **Privacy:** every external file, even a font, sends visitors' IP addresses to a third party (GDPR).

Use system fonts or font files in your folder, and keep CSS and JS in your page or folder.

**Building with Claude?** The [`zfl-prototypes` skill](.claude/skills/zfl-prototypes/SKILL.md) tells Claude these rules. Claude Code uses it automatically in this repo. For claude.ai, ask the dev team to add it as a skill for you, or paste its rules into your chat or project instructions.

After every push, a [workflow](.github/workflows/scan-external-resources.yml) checks the changed files and notifies the team in Slack if it finds external resources.

To check locally (Python 3 only, no install needed):

```sh
python3 .github/scripts/scan_external.py my-prototype/
```

## For developers

The scanner (`.github/scripts/scan_external.py`) and the Slack message template (`.github/scripts/slack_payload.jq`) have tests that run in CI on every change to `.github/scripts/`. To run them locally from the repo root:

```sh
python3 -m unittest discover -s .github/scripts -v
```

The Slack payload tests need [`jq`](https://jqlang.org/) (`brew install jq`) and are skipped without it.

# Screenshot a local HTML page with headless Chrome and print its console messages.
#
# Usage: bash screenshot.sh PAGE.html OUT.png [--offline] [WIDTHxHEIGHT]
#
#   --offline     block all network access, so anything still loaded from a
#                 third-party server visibly breaks (fonts fall back, etc.)
#   WIDTHxHEIGHT  viewport size, default 1280x1600
#
# Set CHROME=/path/to/chrome if Chrome/Chromium isn't found automatically.
set -euo pipefail

page=$1 out=$2
shift 2
offline=false size=1280,1600
for arg in "$@"; do
  case $arg in
    --offline) offline=true ;;
    *x*) size=${arg/x/,} ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done

chrome=${CHROME:-}
if [ -z "$chrome" ]; then
  for c in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
           "/Applications/Chromium.app/Contents/MacOS/Chromium" \
           google-chrome chromium chromium-browser; do
    if [ -x "$c" ] || command -v "$c" >/dev/null 2>&1; then chrome=$c; break; fi
  done
fi
[ -n "$chrome" ] || { echo "Chrome/Chromium not found; set CHROME=/path/to/chrome" >&2; exit 2; }

mkdir -p "$(dirname "$out")"
out_abs="$(cd "$(dirname "$out")" && pwd)/$(basename "$out")"
page_url="file://$(cd "$(dirname "$page")" && pwd)/$(basename "$page")"
profile=$(mktemp -d)
trap 'rm -rf "$profile"' EXIT

args=(--headless --disable-gpu --hide-scrollbars --no-first-run
      --user-data-dir="$profile" --window-size="$size"
      --virtual-time-budget=8000 --enable-logging=stderr --v=0
      --screenshot="$out_abs")
$offline && args+=(--host-resolver-rules="MAP * ~NOTFOUND")

rm -f "$out_abs"
"$chrome" "${args[@]}" "$page_url" 2>&1 | sed -nE 's/^.*:CONSOLE\([0-9]+\)\] /console: /p' || true
[ -s "$out_abs" ] || { echo "no screenshot written" >&2; exit 1; }
echo "$out_abs"

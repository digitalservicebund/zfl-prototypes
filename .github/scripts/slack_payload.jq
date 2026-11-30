# Turns the JSON output of scan_external.py into a Slack chat.postMessage payload.
#
# Expects these --arg values: channel, actor, sha, commit_url, run_url,
# pages_base (…github.io/<repo>/) and blob_base (…/blob/<sha>).

def esc: gsub("&"; "&amp;") | gsub("<"; "&lt;") | gsub(">"; "&gt;");
def path_uri: split("/") | map(@uri) | join("/");

def kind_label: {script: "🔴 JS", font: "🟠 Font", other: "⚪ Other"}[.kind] // .kind;

# Slack allows 50 blocks per message and 3000 characters per section.
def max_files: 40;
def max_lines: 10;

.findings as $f
| ($f | group_by(.file)) as $files
| "Prototype scan found \($f | length) external resource(s) in \($files | length) file(s)" as $summary
# Folders of the affected files (a file in the repo root is passed as-is).
| ($f | map(.file | sub("/[^/]*$"; "") | if test(" ") then "\"\(.)\"" else . end) | unique | join(" ")) as $dirs
| {
    channel: $channel,
    text: $summary,
    blocks: (
      [{
        type: "section",
        text: {
          type: "mrkdwn",
          text: "*\($summary)* — <\($commit_url)|\($sha[0:7])> by \($actor | esc)"
        }
      }]
      + [
        $files[:max_files][]
        | .[0].file as $file
        | {
            type: "section",
            text: {
              type: "mrkdwn",
              text: (
                "*<\($pages_base)\($file | path_uri)|\($file | esc)>*\n"
                + ([.[:max_lines][]
                    | "   \(kind_label) `\(.host | esc)` (<\($blob_base)/\($file | path_uri)#L\(.line)|line \(.line)>)"
                   ] | join("\n"))
                + (if length > max_lines then "\n   … and \(length - max_lines) more" else "" end)
              )
            }
          }
      ]
      + (if ($files | length) > max_files
         then [{type: "context", elements: [{type: "mrkdwn", text: "… and \(($files | length) - max_files) more file(s)"}]}]
         else [] end)
      + [{
        type: "context",
        elements: [{
          type: "mrkdwn",
          text: "Fix with Claude Code: `/fix-external-resources \($dirs | esc)` · <\($run_url)|Workflow run>"
        }]
      }]
    ),
    unfurl_links: false,
    unfurl_media: false
  }

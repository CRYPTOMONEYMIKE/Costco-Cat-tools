# Claude backup code reviewer

Claude Code, signed in with Mike's Claude Pro account, reviews Costco Cat builds.
It is an additional reviewer, especially useful when Kepler #2 is unavailable.
It does not replace the local code checker or Kepler #2 reviews.

## For every finished Costco Cat build

1. Run the usual local checker: `python3 /workspace/tools/code_check.py <build_folder>`.
2. Create the usual uniquely named review bundle, for example
   `/workspace/<build_folder>/<name>_review_bundle_YYYY-MM-DD_v1.txt`.
   Finish writing it before starting the review. Do not include credentials.
3. Run:
   `/workspace/claude_review/review_pending.sh /path/to/<name>_review_bundle_YYYY-MM-DD_v1.txt`
4. Read `<name>_review_bundle_YYYY-MM-DD_v1.review.md` next to the bundle
   (the original `.txt` extension is replaced by `.review.md`) and report its findings.
   The scripts never apply fixes, deploy code, or send messages.
5. Keep sending the bundle to Kepler #2 when that reviewer is available.

This is a build step that the builder runs; no scheduled job was created.

## Commands

    /workspace/claude_review/review_pending.sh
        Scan known folders and review every pending bundle, oldest first.

    /workspace/claude_review/review_pending.sh --dry-run
        Show pending bundles and today's usage without calling Claude.

    /workspace/claude_review/review_pending.sh /path/to/a.txt /path/to/b.txt
        Review only the specified bundles, including older or nonstandard ones.
        Add --also-scan to review these and scan for other pending bundles.

    /workspace/claude_review/review_bundle.sh /path/to/a.txt
        Review one bundle under the same lock and daily cap.

    /workspace/claude_review/review_pending.sh --include-backlog --dry-run
        Include older bundles that existed before this helper was set up.
        Remove --dry-run to review them, subject to the daily cap.

## Where the helper looks

- /workspace/claude_review/inbox/: any .txt file here is treated as a Costco Cat review bundle.
- /workspace/kepler2_reviews/ and /workspace/costco_cat_tools/kepler2_reviews/
- /workspace/ and its immediate subfolders
- /workspace/costco_cat_tools/ and its immediate subfolders
- /workspace/review_fresh_2026-12-30/ and its immediate subfolders
- /workspace/tools/<tool>/releases/

Outside the dedicated inbox, filenames must contain `review_bundle`,
`review_fixes_bundle`, or `_bundle_` followed later by a date, such as
`name_bundle_2026-12-31_v1.txt`. Numbered split parts are supported if the
filename retains that pattern. Review each part separately and mention in the
report that other parts exist. For any other location or filename, pass the
bundle path explicitly or copy the finished bundle into the inbox.
The live bot folder /workspace/telegram, backup folders, and symlinks are excluded.

Existing bundles from before setup are recorded in state/baseline.json and skipped
during automatic scans to avoid spending the subscription on old, already reviewed
builds. Pass an old bundle's path to review it anyway.

## Limits and behavior

- One review at a time across both public entry points, using state/review.lock.
  Do not delete or replace the lock file.
- Maximum 20 attempts per calendar day in America/Whitehorse (UTC-7), shared by
  batch and single reviews. Failed attempts count too. The count resets at midnight.
- If another review holds the lock, explicitly submitted bundles are saved in
  state/queue.json. The command exits with 73; run review_pending.sh later to finish them.
- Existing nonempty .review.md files are skipped. For revised code, create a new
  bundle with a new filename. The helper warns if a reviewed bundle later changes.
- Byte-identical copies of a previously reviewed bundle reuse its review without
  another Claude call.
- A failed review stops the batch so a login or usage-limit problem does not consume
  the remaining daily allowance. The bundle remains pending.
- Exit codes: 0 success; 73 another review is running; 75 daily cap reached;
  other nonzero codes indicate an error.
- Reviews are read-only: Claude receives the bundle on stdin with all tools disabled.
- review_bundle_core.sh is an internal worker. Do not run it directly; it does not
  enforce the shared lock or daily cap.
- State lives in /workspace/claude_review/state/. If a state file is missing or corrupt,
  the helper stops rather than resetting the daily count.

## Sign-in

Check status with `/home/box/.local/bin/claude auth status --text`.
The login established on Dec 31, 2026 ends between Jan 26 and Jan 29, 2027.
Using Claude Code does not extend that end date. Before Jan 26, 2027, run
`/home/box/.local/bin/claude auth login --claudeai` in a persistent terminal and
have Mike approve the login.

# Costco Cat local code & security checker

Free, open-source, no paid keys, no Grok Bot usage. Run on every finished code build:

    /workspace/tools/code_check.py <build_folder>
    /workspace/tools/code_check.py <build_folder> --json /workspace/tools/reports/<name>.json
    /workspace/tools/code_check.py <build_folder> --offline     # skip npm audit (needs network)
    /workspace/tools/code_check.py <build_folder> --verbose     # show every finding

Checks (auto-selected by what the folder contains):
- TypeScript typecheck: tsc --noEmit when tsconfig.json exists
- ESLint: only when the project has its own ESLint config
- npm audit --omit=dev: when package-lock.json exists (--include-dev-audit adds dev deps)
- Semgrep: local rule packs in /workspace/tools/semgrep-rules (p/default or p/python + p/secrets), offline, metrics off
- Python: Ruff (E9, F, B, S, PLE...) + Bandit
- Secret-leak regex scan: AWS, private keys, GitHub/Slack/Telegram/Google/Stripe/npm tokens, JWTs, BIP39 seed phrases, hardcoded password/secret assignments. Values are masked in output.

Result per check and OVERALL: PASS / WARN / FAIL (SKIP = not applicable).
Exit code 0 = PASS or WARN, 1 = FAIL, 2 = bad target.

Installed: semgrep 1.190.0, ruff 0.17.8, bandit 1.9.4 (via uv tool, in ~/.local/bin);
eslint 10.17.0 + typescript 6.0.3 in /workspace/tools/codecheck-node (used if a project has no local copy).
Update rule packs: cd /workspace/tools/semgrep-rules && curl -sSL -o p_default.yml https://semgrep.dev/c/p/default (same for p_python, p_secrets).

## Claude backup review for every finished Costco Cat build

After the local check, create the usual uniquely named .txt review bundle and run:

    /workspace/claude_review/review_pending.sh /path/to/<name>_review_bundle_YYYY-MM-DD_v1.txt

Read the adjacent .review.md and report its findings. Do not automatically apply fixes.
Keep sending bundles to Kepler #2 when available. Claude reviews run one at a time,
with a shared limit of 20 attempts per day. See /workspace/claude_review/README.md
for scanning known folders, the inbox, and other options.

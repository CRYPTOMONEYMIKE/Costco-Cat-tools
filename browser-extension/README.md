# Costco Cat Safety Check (Read-Only) browser extension v1.1.0 🐱🔍

Checks the site in your current tab against a local list of known crypto scam and phishing domains. Read-only: it never reads or changes page content and never touches wallets. 🛡️✅🚫

- `chrome_build/`: Chrome (Manifest V3) source, the v1.1.0 source of truth.
- `firefox_build/`: Firefox (MV3) build, with the classic-script background bundle.
- `extension_tests/`, `tests/`: unit and harness tests.
- `tools/`: store package builder, screenshot/preview renderers, phishing index builder.
- Store listing, privacy policy (`PRIVACY_POLICY.md`, `privacy_policy.html`, meant for costcocat.com/extension-privacy), screenshots, test results.

The heavy store upload zips are not kept in git. Rebuild them with:

```bash
python3 tools/build_store_packages.py
python3 test_store_kit.py        # run from this folder
```

Unit tests expect the unpacked extension layout (`lib/`, `data/` next to `extension_tests/`):

```bash
cd chrome_build && cp -r ../extension_tests . && node --test extension_tests/*.test.mjs
```

Not financial advice. Not affiliated with Costco Wholesale.

# Phase 14B: Costco Cat Safety Kit CLI + Hijacked Front-End Watch

Two standalone tools, both pure Python 3.10+ standard library.

1. `costco-cat-safety-kit/`: open-source offline CLI `ccat-safety` with the subcommands `link`, `meet`, `address`, `calldata` and `secret-check`. It has a pyproject.toml, an MIT LICENSE and a README.
2. `frontend_watch/`: scheduled domain-takeover monitor for 20 official domains. It writes only to a private review queue and never posts anywhere.

Tests:

```bash
python3 -m unittest discover -s costco-cat-safety-kit/tests      # Safety Kit
python3 -m unittest discover -s tests                           # Front-End Watch
```

Both tools are standalone and do not touch the Telegram bot or the browser extension.

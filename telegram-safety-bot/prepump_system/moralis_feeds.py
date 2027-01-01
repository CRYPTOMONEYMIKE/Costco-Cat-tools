#!/usr/bin/env python3
"""Moralis Data Feeds Starter — DISABLED stub. PRIVATE, PAPER-ONLY, read-only if ever enabled.

The paid plan is Data Feeds Starter ($10/month, 10 GB included, overage $1/GB, renews 11 Dec 2026).
Auth is a separate cm_live_... key with continuum:read scope. It is NOT the Web3 Data API.
This module never calls the Web3 Data API and has no Moralis HTTP client.

Docs (checked 10 Nov 2026): Data Feeds lands decoded data in a database you run (Continuum Sink
into Postgres/ClickHouse/MySQL) or via Kafka / Arrow Flight / an account-specific Continuum
REST host from the Admin starter pack (continuum.url). There is no public request/response
holders or top-holders API. Official Solana volume for the Token Holders template
(tokenTransfers + prices) is ~530 GB typical / ~670 GB busy per month, billed uncompressed;
tokenTransfers alone ~480 / ~590 GB; swaps ~250 / ~330 GB. Filtering to specific mints does
not reduce billed volume. That will not fit the 10 GB Starter plan, so this hook stays disabled.

See reports/moralis_data_feeds_design.md. Usage hooks (record_call, record_fields_filled) log
daily counts so a Dec 7 keep-or-cancel reminder can judge usefulness if a feed is later enabled.
"""
import sys
from common import *
from v13util import ymd, meta_add

# Never flip this without Mike approving a local sink. Not stored in frozen v13_config.json.
ENABLED = False

def _key():
    """Data Feeds key from env/.env (MORALIS_API_KEY, expected to start with cm_live_). Never printed."""
    return key("MORALIS_API_KEY")

def usage(day=None):
    d = day or ymd()
    return {"calls": int(meta_get("moralis_calls_" + d, 0)),
            "fields_filled": int(meta_get("moralis_fields_filled_" + d, 0)),
            "bytes_logged": int(meta_get("moralis_bytes_" + d, 0))}

def status():
    k = _key(); u = usage()
    if not k: state = "moralis_key_missing"
    elif not ENABLED: state = "disabled_stub"
    else: state = "enabled"
    return {"state": state, "enabled": bool(ENABLED), "plan": "Data Feeds Starter",
            "key_present": bool(k),
            "key_kind": ("cm_live" if k and str(k).startswith("cm_live_") else ("present_not_cm_live" if k else "missing")),
            "calls_today": u["calls"], "fields_filled_today": u["fields_filled"], "bytes_logged_today": u["bytes_logged"],
            "note": "disabled: Data Feeds is a Continuum sink/stream, not a holders REST API; Solana holders/transfers exceed the 10 GB Starter plan; no HTTP client"}

def record_call(n=1, bytes_=0):
    """Increment daily usage counters. Does not hit the network."""
    if n: meta_add("moralis_calls_" + ymd(), int(n))
    if bytes_: meta_add("moralis_bytes_" + ymd(), int(bytes_))

def record_fields_filled(fields):
    """Count fields a feed filled that free sources lacked (for the Dec 7 usefulness read)."""
    n = fields if isinstance(fields, int) else len(fields or [])
    if n: meta_add("moralis_fields_filled_" + ymd(), int(n))
    return n

def fetch(*_a, **_k):
    """Disabled: never contacts Moralis. Returns None."""
    return None

def swaps_for_mint(_mint):
    """Would return recent swaps for a flagged mint once a local sink exists. Disabled: None."""
    return None

def transfers_for_mint(_mint):
    """Would return token transfers for a flagged mint once a local sink exists. Disabled: None."""
    return None

if __name__ == "__main__":
    print(json.dumps(status(), indent=1))

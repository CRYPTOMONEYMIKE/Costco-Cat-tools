"""Live read-only scan of a PUBLIC wallet's year-to-date Solana history for the Year-End PnL Helper.

1. getSignaturesForAddress (pages of up to 1,000) back to Jan 1 of the tax year, or until the page cap.
2. getTransaction (jsonParsed, maxSupportedTransactionVersion 1) for the newest transactions, up to the tx cap.
   Transactions from before Jan 1 are read too (up to a small extra cap) so older buys can set the cost basis.
3. Jupiter lite-api token search for symbols, DexScreener for today's SOL/USD price.
If the wallet has more history than the caps, the report says exactly what was and was not covered."""
import datetime
import time
import urllib.parse
import zoneinfo

from . import ledger
from . import net

SIG_PAGE = 1000
MAX_SIG_PAGES = 3
MAX_TX = 120            # newest transactions read in full
MAX_PRE_YEAR_TX = 30    # extra older transactions read only to set cost basis
TIME_BUDGET_S = 120
JUP_SEARCH = "https://lite-api.jup.ag/tokens/v2/search?query="
DEX_SOL = "https://api.dexscreener.com/latest/dex/tokens/" + ledger.WSOL
FALLBACK_SOL_USD = None

NOW = None  # tests can pin "now"


def tax_year_start(now=None):
    """Jan 1 00:00 Pacific of the current year (Canadian tax year), as a unix timestamp, plus the year."""
    now = now if now is not None else (NOW() if NOW else time.time())
    tz = zoneinfo.ZoneInfo("America/Vancouver")
    year = datetime.datetime.fromtimestamp(now, tz).year
    start = datetime.datetime(year, 1, 1, tzinfo=tz).timestamp()
    return int(start), year


def sol_price_usd(get_transport=None):
    try:
        d = net.http_get_json(DEX_SOL, get_transport)
        best = None
        for p in (d or {}).get("pairs") or []:
            if not isinstance(p, dict):
                continue
            base = (p.get("baseToken") or {}).get("address")
            if base != ledger.WSOL:
                continue
            try:
                price = float(p.get("priceUsd"))
            except (TypeError, ValueError):
                continue
            liq = ((p.get("liquidity") or {}).get("usd")) or 0
            if price > 0 and (best is None or liq > best[1]):
                best = (price, liq)
        return best[0] if best else FALLBACK_SOL_USD
    except Exception:  # noqa: BLE001 - price is optional; SOL amounts are still shown
        return FALLBACK_SOL_USD


def clean_symbol(s):
    s = "".join(ch for ch in str(s or "") if ch.isalnum() or ch in "._-")
    return s[:14]


def token_symbols(mints, get_transport=None):
    out = {}
    mints = [m for m in dict.fromkeys(mints) if m]
    for i in range(0, len(mints), 50):
        chunk = mints[i:i + 50]
        try:
            d = net.http_get_json(JUP_SEARCH + urllib.parse.quote(",".join(chunk), safe=","), get_transport)
        except Exception:  # noqa: BLE001 - symbols are optional; the short mint is shown instead
            d = None
        for t in d if isinstance(d, list) else []:
            if isinstance(t, dict) and t.get("id") in chunk:
                sym = clean_symbol(t.get("symbol"))
                if sym:
                    out[t["id"]] = sym
    return out


def list_signatures(wallet, year_start, rpc_transport=None):
    """Newest-first signatures back to before year_start, or until the page cap. Returns (rows, reached_year_start, exhausted)."""
    rows, before = [], None
    for _ in range(MAX_SIG_PAGES):
        opts = {"limit": SIG_PAGE}
        if before:
            opts["before"] = before
        page = net.try_endpoints("getSignaturesForAddress", [wallet, opts], rpc_transport)
        page = [r for r in page if isinstance(r, dict) and r.get("signature")] if isinstance(page, list) else []
        rows.extend(page)
        if len(page) < SIG_PAGE:
            return rows, True, True
        oldest = page[-1].get("blockTime")
        if isinstance(oldest, (int, float)) and oldest < year_start:
            return rows, True, False
        before = page[-1]["signature"]
    return rows, False, False


def scan_wallet(wallet, rpc_transport=None, get_transport=None, max_tx=MAX_TX, sleep=time.sleep):
    year_start, year = tax_year_start()
    sigs, reached, exhausted = list_signatures(wallet, year_start, rpc_transport)
    ok = [r for r in sigs if not r.get("err")]
    failed_sigs = len(sigs) - len(ok)
    year_rows = [r for r in ok if not isinstance(r.get("blockTime"), (int, float)) or r["blockTime"] >= year_start]
    pre_rows = [r for r in ok if isinstance(r.get("blockTime"), (int, float)) and r["blockTime"] < year_start]
    take_year = year_rows[:max_tx]
    take_pre = pre_rows[:MAX_PRE_YEAR_TX]
    sol_usd = sol_price_usd(get_transport)
    events, parsed_rows = [], []
    unreadable = 0
    started = time.time()
    timed_out = False
    for row in take_year + take_pre:
        if time.time() - started > TIME_BUDGET_S:
            timed_out = True
            break
        try:
            raw = net.try_endpoints("getTransaction", [row["signature"], {
                "encoding": "jsonParsed", "maxSupportedTransactionVersion": 1, "commitment": "confirmed"}], rpc_transport)
        except net.RpcError:
            unreadable += 1
            continue
        p = ledger.parse_tx(row["signature"], raw, wallet, row.get("blockTime"))
        if p is None:
            unreadable += 1
            continue
        evs = ledger.classify(p, sol_usd)
        for e in evs:
            e["failed_tx"] = p["failed"]
        events.extend(evs)
        parsed_rows.append(row)
        if rpc_transport is None:
            sleep(0.05)
    read_year = [r for r in parsed_rows if r in take_year]
    times = [r.get("blockTime") for r in read_year if isinstance(r.get("blockTime"), (int, float))]
    covered_from = min(times) if times else None
    partial = len(take_year) < len(year_rows) or (not reached) or timed_out
    if not reached and not partial:
        partial = True
    totals = ledger.build_pnl(events, year_start)
    mints = [e.get("mint") for e in events if e.get("mint")]
    symbols = token_symbols(mints, get_transport) if mints else {}
    return {
        "wallet": wallet, "year": year, "year_start": year_start, "sol_usd": sol_usd,
        "events": events, "totals": totals, "symbols": symbols,
        "signatures_seen": len(sigs), "year_txs": len(year_rows), "year_txs_read": len(read_year),
        "pre_year_read": len([r for r in parsed_rows if r in take_pre]),
        "failed_sigs": failed_sigs, "unreadable": unreadable, "timed_out": timed_out,
        "reached_year_start": reached, "history_exhausted": exhausted,
        "covered_from": covered_from, "partial": partial, "max_tx": max_tx,
        "newest": max(times) if times else None,
    }

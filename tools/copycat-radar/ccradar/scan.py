"""Port of src/lib/scan.ts (runScan)."""
import time

from .aggregate import aggregate_solana_pairs
from .api import ApiError, fetch_dex_search, fetch_dex_token, fetch_rug_report
from .classify import classify_query
from .demo import build_serial_rugger_demo
from .group import group_by_creator
from .official import OFFICIAL_CCAT_MINT, canonical_mint_for_query, is_official_reference_query, normalize_ticker
from .rank import pick_clones, pick_original, rank_tokens
from .secrets import STOP_MESSAGE
from .signals import build_verdict, collect_spoof_warnings, compute_gap

RUGCHECK_LIMIT = 6


def empty_result(query_raw, now, errors):
    query = classify_query(query_raw)
    official = is_official_reference_query(query_raw, query["normalized"] if query["kind"] == "mint" else None)
    return {
        "ok": False,
        "fictional": False,
        "query": query,
        "officialReference": official,
        "officialMint": OFFICIAL_CCAT_MINT if official else None,
        "verdict": "error" if errors else "empty",
        "headline": "Scan could not finish" if errors else "Nothing to scan yet",
        "plainEnglish": errors[0] if errors else "Paste a Solana contract address or a ticker, then tap Scan.",
        "cloneCount": 0,
        "tokens": [],
        "original": None,
        "clones": [],
        "creatorGroups": [],
        "gap": None,
        "spoofWarnings": [],
        "notices": [],
        "errors": errors,
        "scannedAt": now,
        "sources": {"dexscreener": "failed" if errors else "skipped", "rugcheck": "skipped"},
    }


def error_message(error):
    if isinstance(error, ApiError):
        return str(error)
    if isinstance(error, Exception):
        return str(error)
    return "Something went wrong while reading public data."


def load_rug(tokens, fetch_impl, timeout_ms):
    notices = []
    if len(tokens[:RUGCHECK_LIMIT]) == 0:
        return {"tokens": tokens, "status": "skipped", "notices": notices}
    ok = 0
    failed = 0
    updated = []
    for index, token in enumerate(tokens):
        if index >= RUGCHECK_LIMIT:
            t = dict(token)
            t["rugError"] = "Skipped to stay within public rate limits."
            updated.append(t)
            continue
        try:
            rug = fetch_rug_report(token["mint"], fetch_impl, timeout_ms)
            ok += 1
            t = dict(token)
            t["rug"] = rug
            t["rugError"] = None
            t["name"] = token["name"] or rug.get("name") or token["name"]
            t["symbol"] = token["symbol"] or rug.get("symbol") or token["symbol"]
            updated.append(t)
        except Exception as error:  # noqa: BLE001 - mirrors the web catch-all
            failed += 1
            t = dict(token)
            t["rug"] = None
            t["rugError"] = error_message(error)
            updated.append(t)
    if failed and ok:
        notices.append("Some RugCheck reports were unavailable. Ranking still uses DexScreener liquidity, volume, and age.")
        return {"tokens": updated, "status": "partial", "notices": notices}
    if failed and not ok:
        notices.append("RugCheck is unavailable right now. You can still compare liquidity, volume, age, and lookalike tickers.")
        return {"tokens": updated, "status": "failed", "notices": notices}
    return {"tokens": updated, "status": "ok", "notices": notices}


def filter_relevant(tokens, query_ticker, official_reference):
    if not query_ticker and not official_reference:
        return tokens
    ticker = normalize_ticker(query_ticker)
    kept = []
    for token in tokens:
        if token["role"] in ("original", "clone"):
            kept.append(token)
            continue
        if official_reference and token["mint"] == OFFICIAL_CCAT_MINT:
            kept.append(token)
            continue
        symbol = normalize_ticker(token["symbol"])
        name = normalize_ticker(token["name"])
        if symbol == ticker or name == ticker or ticker in name:
            kept.append(token)
    return kept if kept else tokens


def run_scan(query_raw, fetch_impl=None, now=None, timeout_ms=None, demo=None, clock_ms=None):
    now = now if now is not None else time.time() * 1000.0
    if demo == "serial":
        return build_serial_rugger_demo(now)
    query = classify_query(query_raw)
    if query["kind"] == "blocked":
        blocked = empty_result("", now, [STOP_MESSAGE])
        blocked["headline"] = "STOP"
        blocked["plainEnglish"] = STOP_MESSAGE
        return blocked
    if query["kind"] == "invalid":
        return empty_result("", now, ["That does not look like a valid Solana mint. Check every character and try again."])
    if query["kind"] == "empty":
        return empty_result(query_raw, now, ["Paste a Solana mint or a ticker such as $BONK."])

    timeout_ms = timeout_ms if timeout_ms is not None else 12_000
    official_reference = is_official_reference_query(query_raw, query["normalized"] if query["kind"] == "mint" else None)
    notices = []
    errors = []
    dex_status = "ok"
    pairs = []
    preferred_mint = query["normalized"] if query["kind"] == "mint" else canonical_mint_for_query(query["normalized"])

    try:
        if query["kind"] == "mint":
            mint_pairs = fetch_dex_token(query["normalized"], fetch_impl, timeout_ms)
            pairs.extend(mint_pairs)
            seed = aggregate_solana_pairs(mint_pairs, focus_mint=query["normalized"])
            symbol = seed[0]["symbol"] if seed else None
            if symbol:
                try:
                    pairs.extend(fetch_dex_search(symbol, fetch_impl, timeout_ms))
                except Exception as error:  # noqa: BLE001
                    dex_status = "partial"
                    notices.append("Lookalike search was incomplete: " + error_message(error))
        else:
            try:
                pairs.extend(fetch_dex_search(query["normalized"], fetch_impl, timeout_ms))
            except Exception as error:  # noqa: BLE001
                dex_status = "failed"
                errors.append(error_message(error))
            if preferred_mint:
                try:
                    mint_pairs = fetch_dex_token(preferred_mint, fetch_impl, timeout_ms)
                    pairs.extend(mint_pairs)
                    if dex_status == "failed" and len(mint_pairs):
                        dex_status = "partial"
                        errors.clear()
                        notices.append("Ticker search failed, so this scan used the known mint lookup instead.")
                except Exception as error:  # noqa: BLE001
                    if dex_status != "failed":
                        dex_status = "partial"
                        notices.append("Known mint lookup was incomplete: " + error_message(error))
    except Exception as error:  # noqa: BLE001
        dex_status = "failed"
        errors.append(error_message(error))

    if official_reference and preferred_mint != OFFICIAL_CCAT_MINT:
        try:
            pairs.extend(fetch_dex_token(OFFICIAL_CCAT_MINT, fetch_impl, timeout_ms))
        except Exception:  # noqa: BLE001
            notices.append("Official Costco Cat mint lookup on DexScreener was unavailable. The verified address is still shown.")

    if dex_status == "failed" and len(pairs) == 0:
        failed = empty_result(query_raw, now, errors if errors else ["DexScreener lookup failed."])
        failed["officialReference"] = official_reference
        failed["officialMint"] = OFFICIAL_CCAT_MINT if official_reference else None
        if official_reference:
            failed["ok"] = True
            failed["verdict"] = "official"
            failed["headline"] = "Official Verified Reference"
            failed["plainEnglish"] = ("Live pair data is unavailable right now. The official Costco Cat mint is still %s. "
                                      "Compare that full address on costcocat.com." % OFFICIAL_CCAT_MINT)
            failed["errors"] = errors
        return failed

    if query["kind"] == "ticker":
        query_ticker = query["normalized"]
    else:
        seed = aggregate_solana_pairs(pairs, focus_mint=query["normalized"])
        query_ticker = (seed[0]["symbol"] if seed else None) or ""

    snapshots = aggregate_solana_pairs(
        pairs,
        focus_mint=query["normalized"] if query["kind"] == "mint" else preferred_mint,
        query_ticker=query["normalized"] if query["kind"] == "ticker" else query_ticker,
    )

    if query["kind"] == "mint" and not any(t["mint"] == query["normalized"] for t in snapshots):
        snapshots = [{
            "mint": query["normalized"], "symbol": query_ticker or "UNKNOWN", "name": query_ticker or "Unknown token",
            "liquidityUsd": 0, "volume24h": 0, "pairCreatedAt": None, "pairCount": 0, "hasSocials": False,
            "hasWebsite": False, "dexUrl": None, "rug": None, "rugError": None,
        }] + snapshots

    if official_reference and not any(t["mint"] == OFFICIAL_CCAT_MINT for t in snapshots):
        snapshots = [{
            "mint": OFFICIAL_CCAT_MINT, "symbol": "CCAT", "name": "Costco Cat", "liquidityUsd": 0, "volume24h": 0,
            "pairCreatedAt": None, "pairCount": 0, "hasSocials": True, "hasWebsite": True, "dexUrl": None,
            "rug": None, "rugError": None,
        }] + snapshots

    if len(snapshots) == 0:
        empty = empty_result(query_raw, now, [])
        empty["ok"] = True
        empty["sources"]["dexscreener"] = dex_status
        empty["notices"] = notices
        empty["plainEnglish"] = "No Solana pairs showed up for %s. Try the full contract address." % query["display"]
        return empty

    rug = load_rug(snapshots, fetch_impl, timeout_ms)
    notices.extend(rug["notices"])

    ranked = rank_tokens(rug["tokens"], query["normalized"] if query["kind"] == "ticker" else query_ticker, now,
                         preferred_mint=OFFICIAL_CCAT_MINT if official_reference else preferred_mint, clock_ms=clock_ms)
    filtered = filter_relevant(ranked, query["normalized"] if query["kind"] == "ticker" else normalize_ticker(query_ticker),
                               official_reference)
    original = pick_original(filtered)
    clones = pick_clones(filtered)
    creator_groups = group_by_creator(filtered)
    serial_count = len([g for g in creator_groups if g["serial"]])
    verdict = build_verdict(official_reference, original, clones, serial_count, query["display"])
    return {
        "ok": True,
        "fictional": False,
        "query": query,
        "officialReference": official_reference,
        "officialMint": OFFICIAL_CCAT_MINT if official_reference else None,
        "verdict": verdict["verdict"],
        "headline": verdict["headline"],
        "plainEnglish": verdict["plainEnglish"],
        "cloneCount": len(clones),
        "tokens": filtered,
        "original": original,
        "clones": clones,
        "creatorGroups": creator_groups,
        "gap": compute_gap(original, clones, now),
        "spoofWarnings": collect_spoof_warnings(original, clones),
        "notices": notices,
        "errors": errors,
        "scannedAt": now,
        "sources": {"dexscreener": dex_status, "rugcheck": rug["status"]},
    }

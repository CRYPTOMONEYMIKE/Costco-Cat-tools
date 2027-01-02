"""LST peg checks (port of lst-peg web v1 src/lib/inspect.ts).

Fair value: SPL Stake Pool total_lamports / pool_token_supply; mSOL uses Marinade's on-chain msol_price.
Market price: Jupiter lite price (LST USD / SOL USD). Spread = (market - fair) / fair.

Changes vs the web v1, from Kepler #2's optional notes (Dec 23 2026):
- Note 1: a pasted custom account is decoded as a stake pool ONLY if its owner is an SPL Stake Pool program
  (the web also tried any account >= 282 bytes).
- Note 3: network timeouts (see net.py) and a concurrency limit in the Telegram layer.
- Note 4: a pool whose last_update_epoch is behind the current epoch gets a stale-data banner.
- Note 6: the calculator also shows the difference vs the unstake value AFTER the withdrawal fee.
Extra hardening: the decoded pool_mint must be a real token mint, and a market price more than 50% away from fair
value is treated as bad price data ("Needs More Data") instead of a verdict, so a broken price feed never shows a
fake depeg.
"""
import math
from datetime import datetime, timezone

from .base58 import is_solana_pubkey
from .catalog import CURATED_LSTS, SOL_MINT, find_curated_by_address, find_curated_by_mint
from .guard import inspect_lst_input
from .marinade import MARINADE_PROGRAM, MARINADE_STATE, decode_marinade_state
from .net import NetworkUnavailableError
from .stake_pool import TOKEN_PROGRAMS, decode_stake_pool, fee_fraction, is_stake_pool_program
from .verdict import compute_spread, market_only_verdict, verdict_from_spread

PRICE_SANITY_LIMIT_PCT = 50.0


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _market_ratio(lst_usd, sol_usd):
    if not lst_usd or not sol_usd:
        return None
    r = lst_usd / sol_usd
    return r if math.isfinite(r) and r > 0 else None


def _fee_label(decoded):
    if not decoded:
        return None, "Pool withdrawal fees may apply."
    sol_fee = fee_fraction(decoded.get("solWithdrawalFee"))
    stake_fee = fee_fraction(decoded.get("stakeWithdrawalFee"))
    if sol_fee is None and stake_fee is None:
        return None, "Pool withdrawal fees may apply."
    chosen = sol_fee if sol_fee is not None else stake_fee
    sol_text = "not decoded" if sol_fee is None else "%.3f%%" % (sol_fee * 100)
    stake_text = "not decoded" if stake_fee is None else "%.3f%%" % (stake_fee * 100)
    return chosen, "SOL withdrawal fee %s; stake withdrawal fee %s." % (sol_text, stake_text)


def build_check(**a):
    prices = a["prices"]
    lst_usd = (prices.get(a["mint"]) or {}).get("usdPrice")
    sol_usd = (prices.get(SOL_MINT) or {}).get("usdPrice")
    market = _market_ratio(lst_usd, sol_usd)
    fees = _fee_label(a.get("decoded"))
    fair = a.get("fairSolPerLst")
    spread = None
    price_suspect = False
    if fair and market:
        spread = compute_spread(market, fair)
        if abs(spread["spreadPct"]) > PRICE_SANITY_LIMIT_PCT:
            price_suspect = True
            spread = None
            verdict = {"kind": "needs-data", "badge": "Needs More Data",
                       "headline": "The market price feed returned a value far away from fair value, so it looks "
                                   "unreliable right now.",
                       "kidExplain": "The on-chain fair value is shown below. Try again in a few minutes for the "
                                     "market comparison."}
        else:
            verdict = verdict_from_spread(spread["spreadPct"])
    elif a["kind"] == "market-only":
        verdict = market_only_verdict()
    else:
        verdict = {"kind": "needs-data", "badge": "Needs More Data",
                   "headline": "Fair value or market price is missing for this token right now.",
                   "kidExplain": "We could not finish the comparison. Try again in a moment."}
    decoded = a.get("decoded")
    current = a.get("currentEpoch")
    last = int(decoded["lastUpdateEpoch"]) if decoded else None
    stale = bool(decoded is not None and current is not None and last is not None and last < current)
    return {
        "symbol": a["symbol"], "name": a["name"], "mint": a["mint"], "kind": a["kind"],
        "poolAddress": a.get("poolAddress"), "marinadeState": a.get("marinadeState"), "notes": a["notes"],
        "marketSolPerLst": market, "lstUsd": lst_usd, "solUsd": sol_usd, "fairSolPerLst": fair,
        "totalLamports": str(decoded["totalLamports"]) if decoded else None,
        "poolTokenSupply": str(decoded["poolTokenSupply"]) if decoded else None,
        "lastUpdateEpoch": str(last) if decoded else None,
        "marinadePriceRaw": str(a["marinadePriceRaw"]) if a.get("marinadePriceRaw") else None,
        "msolSupply": str(a["marinadeSupply"]) if a.get("marinadeSupply") else None,
        "currentEpoch": current, "spread": spread, "verdict": verdict, "priceSuspect": price_suspect,
        "stale": stale, "epochsBehind": (current - last) if stale else 0,
        "withdrawalFeeFraction": None if a["kind"] == "marinade" else fees[0],
        "withdrawalFeeLabel": ("Marinade delayed unstake uses a ticket. Instant liquid unstake can charge a separate "
                               "pool fee.") if a["kind"] == "marinade" else fees[1],
        "checkedAtUtc": a["checkedAtUtc"],
        "sourceAccount": a.get("poolAddress") or a.get("marinadeState"),
    }


def _curated_row(item, pool_accounts, marinade, prices, epoch, now):
    base = dict(symbol=item["symbol"], name=item["name"], mint=item["mint"], kind=item["kind"], notes=item["notes"],
                prices=prices, currentEpoch=epoch, checkedAtUtc=now)
    if item["kind"] == "spl-stake-pool":
        account = pool_accounts.get(item["pool"])
        decoded = None
        fair = None
        if account and is_stake_pool_program(account["owner"]):
            try:
                decoded = decode_stake_pool(account["data"])
                if decoded["poolMint"] != item["mint"]:
                    decoded = None
                else:
                    fair = decoded["fairSolPerLst"]
            except ValueError:
                decoded = None
        return build_check(poolAddress=item["pool"], marinadeState=None, fairSolPerLst=fair, decoded=decoded, **base)
    if item["kind"] == "marinade":
        return build_check(poolAddress=None, marinadeState=item.get("marinadeState") or MARINADE_STATE,
                           fairSolPerLst=marinade["fairSolPerLst"] if marinade else None, decoded=None,
                           marinadeSupply=marinade["msolSupply"] if marinade else None,
                           marinadePriceRaw=marinade["msolPriceRaw"] if marinade else None, **base)
    return build_check(poolAddress=None, marinadeState=None, fairSolPerLst=None, decoded=None, **base)


def load_dashboard(client):
    now = _utc_now()
    pool_addresses = [i["pool"] for i in CURATED_LSTS if i.get("pool")]
    mints = [SOL_MINT] + [i["mint"] for i in CURATED_LSTS]
    accounts = client.get_multiple_accounts(pool_addresses)
    marinade_account = client.get_account(MARINADE_STATE)
    prices = client.get_prices(mints)
    epoch = client.get_epoch()
    pool_by_address = dict(zip(pool_addresses, accounts, strict=True))
    marinade = None
    if marinade_account and marinade_account["owner"] == MARINADE_PROGRAM:
        try:
            marinade = decode_marinade_state(marinade_account["data"])
        except ValueError:
            marinade = None
    return [_curated_row(i, pool_by_address, marinade, prices, epoch, now) for i in CURATED_LSTS]


def _fail(reason, verdict="invalid-input"):
    return {"ok": False, "verdict": verdict, "reason": reason}


def _mint_check(client, address, account, epoch, now):
    prices = client.get_prices([SOL_MINT, address])
    row = build_check(symbol="Custom mint", name="Unknown mint", mint=address, kind="market-only",
                      notes="This mint is not in the curated list, and the public RPC cannot scan every stake pool. "
                            "Paste the SPL Stake Pool address to compute fair value. Market price is shown when "
                            "Jupiter has it.",
                      poolAddress=None, marinadeState=None, prices=prices, fairSolPerLst=None, decoded=None,
                      currentEpoch=epoch, checkedAtUtc=now)
    if row["marketSolPerLst"] is None:
        return _fail("Jupiter has no market price for that mint right now, and it is not a curated LST or an SPL "
                     "Stake Pool, so there is nothing to compare.", "no-data")
    return {"ok": True, "mode": "single", "row": row}


def inspect_custom_address(client, address):
    now = _utc_now()
    curated = find_curated_by_address(address)
    if curated:
        rows = load_dashboard(client)
        match = next((r for r in rows if r["mint"] == curated["mint"]), None)
        if not match:
            return _fail("Could not load that curated token.", "rpc-unavailable")
        return {"ok": True, "mode": "single", "row": match}
    epoch = client.get_epoch()
    account = client.get_account(address)
    if not account:
        return _fail("No account was found at that address.", "not-found")
    # Kepler #2 note 1: only accounts owned by an SPL Stake Pool program are decoded as stake pools.
    if is_stake_pool_program(account["owner"]):
        try:
            decoded = decode_stake_pool(account["data"])
        except ValueError as e:
            return _fail("That stake pool account could not be decoded (%s)." % e, "not-lst")
        mint_acct = client.get_account(decoded["poolMint"])
        if not mint_acct or mint_acct["owner"] not in TOKEN_PROGRAMS or len(mint_acct["data"]) < 82:
            return _fail("That account is owned by a stake pool program, but its pool token mint is not a real "
                         "token mint, so it is not treated as a stake pool.", "not-lst")
        prices = client.get_prices([SOL_MINT, decoded["poolMint"]])
        known = find_curated_by_mint(decoded["poolMint"])
        row = build_check(symbol=known["symbol"] if known else "Custom LST",
                          name=known["name"] if known else "Custom SPL Stake Pool token",
                          mint=decoded["poolMint"], kind=known["kind"] if known else "custom-spl",
                          notes=known["notes"] if known else "Decoded live from the pasted stake pool account.",
                          poolAddress=address, marinadeState=None, prices=prices,
                          fairSolPerLst=decoded["fairSolPerLst"], decoded=decoded, currentEpoch=epoch,
                          checkedAtUtc=now)
        return {"ok": True, "mode": "single", "row": row}
    if account["owner"] == MARINADE_PROGRAM and address == MARINADE_STATE:
        rows = load_dashboard(client)
        return {"ok": True, "mode": "single", "row": next(r for r in rows if r["symbol"] == "mSOL")}
    if account["owner"] in TOKEN_PROGRAMS and len(account["data"]) == 82:
        return _mint_check(client, address, account, epoch, now)
    return _fail("That address is not a curated LST, an SPL Stake Pool, or a token mint this check can read.",
                 "not-lst")


def run_check(raw, client):
    """Top-level entry. The secret guard runs first, before any network call."""
    g = inspect_lst_input(raw)
    if not g["ok"]:
        return {"ok": False, "verdict": "secret-blocked" if g["refused_private"] else "invalid-input",
                "reason": g["reason"], "refused_private": g["refused_private"]}
    try:
        if g["overview"]:
            rows = load_dashboard(client)
            return {"ok": True, "mode": "overview", "rows": rows, "amount": None}
        target = g["target"]
        if "symbol" in target:
            rows = load_dashboard(client)
            row = next(r for r in rows if r["symbol"] == target["symbol"])
            res = {"ok": True, "mode": "single", "row": row}
        else:
            address = target["address"]
            if not is_solana_pubkey(address):
                return _fail("That is not a public Solana address.")
            res = inspect_custom_address(client, address)
        res["amount"] = g["amount"]
        return res
    except NetworkUnavailableError:
        return _fail("The public Solana data sources did not answer. Please try again in a minute.",
                     "rpc-unavailable")

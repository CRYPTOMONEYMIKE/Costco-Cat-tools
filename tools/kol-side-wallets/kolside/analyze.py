"""Find wallets linked to a caller wallet by direct on-chain SOL / token transfers.

Read-only. Links are evidence-based leads, never proof of ownership.
"""
from . import labels
from .net import BudgetExceeded, RpcReadError

MAX_SIGNATURES = 6000    # newest signatures scanned (failed ones included)
SIG_PAGE = 1000          # RPC maximum per page
MAX_SIG_PAGES = 6        # at most 6,000 signatures scanned, failed ones included
MAX_TRANSACTIONS = 60    # transactions decoded per lookup
MAX_COUNTERPARTIES_CHECKED = 60
MAX_LEADS = 15
ACCOUNT_CHECK_RESERVE = 6   # seconds kept back so counterparty account checks can still run
MAX_TX_PER_LEAD = 5

LEAD_LABEL = "Evidence-based lead, not proof of ownership"


def _keys(tx):
    msg = (tx.get("transaction") or {}).get("message") or {}
    out = []
    for k in msg.get("accountKeys") or []:
        if isinstance(k, dict):
            out.append((k.get("pubkey"), bool(k.get("signer"))))
        else:
            out.append((k, False))
    loaded = (tx.get("meta") or {}).get("loadedAddresses") or {}
    for k in (loaded.get("writable") or []) + (loaded.get("readonly") or []):
        out.append((k, False))
    return out


def _all_instructions(tx):
    msg = (tx.get("transaction") or {}).get("message") or {}
    ixs = list(msg.get("instructions") or [])
    for inner in (tx.get("meta") or {}).get("innerInstructions") or []:
        ixs.extend(inner.get("instructions") or [])
    return ixs


def _token_account_owners(tx):
    """token account address -> owner, from pre/post token balances."""
    keys = [k for k, _ in _keys(tx)]
    owners = {}
    meta = tx.get("meta") or {}
    for b in (meta.get("preTokenBalances") or []) + (meta.get("postTokenBalances") or []):
        idx = b.get("accountIndex")
        if isinstance(idx, int) and 0 <= idx < len(keys) and b.get("owner"):
            owners[keys[idx]] = b["owner"]
    return owners


def _ui_amount(info):
    if "tokenAmount" in info and isinstance(info["tokenAmount"], dict):
        try:
            return float(info["tokenAmount"].get("uiAmountString") or info["tokenAmount"].get("uiAmount") or 0)
        except (TypeError, ValueError):
            return 0.0
    if "amount" in info:
        try:
            return float(info["amount"])
        except (TypeError, ValueError):
            return 0.0
    return 0.0


def classify_swap(tx):
    """Return a reason string if the transaction is a swap / trade, else None."""
    progs = {ix.get("programId") for ix in _all_instructions(tx)}
    for p in progs:
        if p in labels.DEX_PROGRAMS:
            return "swap via " + labels.DEX_PROGRAMS[p]
    # Any other program (unknown router, launchpad, NFT, bridge, escrow...) means this is not a plain
    # wallet-to-wallet transfer, so its transfers are not used as links.
    others = sorted(p for p in progs if p and p not in labels.PLAIN_PROGRAMS)
    if others:
        return "non-transfer program " + others[0][:4] + "…" + others[0][-4:]
    logs = (tx.get("meta") or {}).get("logMessages") or []
    for line in logs:
        low = line.lower()
        if "instruction: swap" in low or "depositforswap" in low or "instruction: route" in low \
                or "instruction: buy" in low or "instruction: sell" in low:
            return "swap (program log)"
    return None


def extract_transfers(tx, wallet):
    """Direct SOL and token transfers in tx that involve wallet. Returns list of dicts."""
    owners = _token_account_owners(tx)
    keys = _keys(tx)
    signers = {k for k, s in keys if s}
    out = []
    recipients_by_mint = {}
    parsed = []
    for ix in _all_instructions(tx):
        p = ix.get("parsed")
        if not isinstance(p, dict):
            continue
        prog = ix.get("program")
        typ = p.get("type")
        info = p.get("info") if isinstance(p.get("info"), dict) else {}
        if prog == "system" and typ in ("transfer", "transferWithSeed"):
            src, dst = info.get("source"), info.get("destination")
            lamports = info.get("lamports")
            if not src or not dst or not isinstance(lamports, int):
                continue
            if src != dst:
                recipients_by_mint.setdefault((src, "SOL"), set()).add(dst)
            parsed.append(("SOL", None, src, dst, lamports / 1e9, src))
        elif prog in ("spl-token", "spl-token-2022") and typ in ("transfer", "transferChecked"):
            src_ta, dst_ta = info.get("source"), info.get("destination")
            if not src_ta or not dst_ta:
                continue
            mint = info.get("mint")
            src = owners.get(src_ta, src_ta)
            dst = owners.get(dst_ta, dst_ta)
            amt = _ui_amount(info)
            if mint is None:
                # plain transfer: mint from balances of the source token account
                mint = _mint_of(tx, src_ta)
            recipients_by_mint.setdefault((src, mint), set()).add(dst)
            parsed.append(("TOKEN", mint, src, dst, amt, info.get("authority") or info.get("multisigAuthority")))
    for kind, mint, src, dst, amt, authority in parsed:
        if wallet not in (src, dst) or src == dst:
            continue
        mass_key = "SOL" if kind == "SOL" else mint
        if len(recipients_by_mint.get((src, mass_key), ())) >= labels.MASS_RECIPIENTS:
            out.append({"skip": "mass distribution"})
            continue
        if kind == "SOL":
            if amt < labels.SOL_DUST:
                out.append({"skip": "dust"})
                continue
            asset = "SOL"
        else:
            if mint in labels.STABLES:
                if amt < labels.STABLE_DUST:
                    out.append({"skip": "dust"})
                    continue
                asset = labels.STABLES[mint]
            elif mint == labels.WRAPPED_SOL:
                if amt < labels.SOL_DUST:
                    out.append({"skip": "dust"})
                    continue
                asset = "wSOL"
            else:
                if amt <= labels.TOKEN_DUST_UI:
                    out.append({"skip": "dust"})
                    continue
                asset = "token " + (mint[:4] + "\u2026" + mint[-4:] if mint else "?")
        direction = "out" if src == wallet else "in"
        counterparty = dst if direction == "out" else src
        # An incoming transfer the wallet never signed can be unsolicited (spam / address poisoning).
        signed = wallet in signers or (direction == "out" and authority == wallet)
        out.append({
            "kind": kind, "asset": asset, "mint": mint, "amount": amt, "direction": direction,
            "counterparty": counterparty, "wallet_signed": bool(signed),
        })
    return out


def _mint_of(tx, token_account):
    keys = [k for k, _ in _keys(tx)]
    meta = tx.get("meta") or {}
    for b in (meta.get("preTokenBalances") or []) + (meta.get("postTokenBalances") or []):
        idx = b.get("accountIndex")
        if isinstance(idx, int) and 0 <= idx < len(keys) and keys[idx] == token_account:
            return b.get("mint")
    return None


def counterparty_exclusion(addr, info, exchanges, wallet):
    """Why a counterparty is not a side-wallet candidate, or None."""
    if addr == wallet:
        return "same wallet"
    if addr in exchanges:
        return "exchange: " + exchanges[addr]
    if addr in labels.KNOWN_PROGRAMS:
        return "program account"
    if info is None:
        return None  # account closed or never funded since; the address itself can still be a wallet
    if info.get("executable"):
        return "program account"
    owner = info.get("owner")
    if owner not in labels.SYSTEM_OWNED:
        if owner in (labels.TOKEN_PROGRAM, labels.TOKEN_2022_PROGRAM):
            return "token account"
        return "program-owned account"
    return None


def find_links(wallet, client, exchanges=None, known=None, max_signatures=MAX_SIGNATURES,
               max_transactions=MAX_TRANSACTIONS):
    exchanges = labels.load_exchanges() if exchanges is None else exchanges
    known = known or {}
    stats = {"signatures_seen": 0, "transactions_read": 0, "failed_skipped": 0, "swap_skipped": 0,
             "other_program_skipped": 0,
             "mass_distribution_skipped": 0, "dust_skipped": 0, "unavailable_transactions": 0, "excluded_counterparties": {},
             "partial": False, "partial_reason": None}
    # Page past failed transactions (spam / failed bots can flood an address) until we have
    # max_transactions successful signatures, max_signatures signatures, or the page cap.
    sigs = []
    before = None
    pages = 0
    exhausted = False
    try:
        while len(sigs) < max_signatures and pages < MAX_SIG_PAGES:
            page = client.signatures(wallet, limit=SIG_PAGE, before=before)
            pages += 1
            if not page:
                exhausted = True
                break
            sigs.extend(page)
            before = page[-1].get("signature")
            if len(page) < SIG_PAGE:
                exhausted = True
                break
            if sum(1 for x in sigs if not x.get("err")) >= max_transactions:
                break
        sigs = sigs[:max_signatures]
    except BudgetExceeded as e:
        stats["partial"], stats["partial_reason"] = True, str(e)
    except RpcReadError as e:
        if not sigs:
            raise
        stats["partial"], stats["partial_reason"] = True, str(e)
    if getattr(client, "history_incomplete", False) and not stats["partial"]:
        stats["partial"] = True
        stats["partial_reason"] = "some public RPC nodes could not confirm the available transaction history"
    stats["signatures_seen"] = len(sigs)
    stats["history_exhausted"] = exhausted
    if not exhausted and not stats["partial"] and sum(1 for x in sigs if not x.get("err")) < max_transactions:
        stats["partial"] = True
        stats["partial_reason"] = ("signature scan cap reached (%d signatures) before %d successful transactions; "
                                   "most recent signatures on this wallet failed" % (len(sigs), max_transactions))
    if sigs:
        stats["newest_block_time"] = sigs[0].get("blockTime")
        stats["oldest_block_time"] = sigs[-1].get("blockTime")

    leads = {}
    todo = [s for s in sigs if not s.get("err")]
    stats["failed_skipped"] = len(sigs) - len(todo)
    wanted = todo[:max_transactions]
    reserve = min(ACCOUNT_CHECK_RESERVE, client.deadline / 4)
    if hasattr(client, "transactions"):
        fetched = client.transactions([s["signature"] for s in wanted], reserve=reserve)
    else:
        fetched = None
    for s in wanted:
        if fetched is not None:
            if s["signature"] not in fetched:
                stats["partial"], stats["partial_reason"] = True, "time or call limit reached"
                break
            tx = fetched[s["signature"]]
            if tx is None:
                # null inside a batch: re-check singly so a pruned batch host is not mistaken for missing data
                try:
                    tx = client.transaction(s["signature"])
                except BudgetExceeded as e:
                    stats["partial"], stats["partial_reason"] = True, str(e)
                    tx = None
                except RpcReadError:
                    tx = None
        elif client.time_left() <= reserve:
            stats["partial"], stats["partial_reason"] = True, "time limit reached"
            break
        else:
            if not client.budget_ok():
                stats["partial"], stats["partial_reason"] = True, "time or call limit reached"
                break
            try:
                tx = client.transaction(s["signature"])
            except BudgetExceeded as e:
                stats["partial"], stats["partial_reason"] = True, str(e)
                break
            except RpcReadError:
                stats["unavailable_transactions"] += 1
                continue
        if not tx:
            stats["unavailable_transactions"] += 1
            continue
        if (tx.get("meta") or {}).get("err"):
            continue
        stats["transactions_read"] += 1
        why_skip = classify_swap(tx)
        if why_skip:
            if why_skip.startswith("non-transfer"):
                stats["other_program_skipped"] += 1
            else:
                stats["swap_skipped"] += 1
            continue
        for t in extract_transfers(tx, wallet):
            if t.get("skip") == "mass distribution":
                stats["mass_distribution_skipped"] += 1
                continue
            if t.get("skip") == "dust":
                stats["dust_skipped"] += 1
                continue
            cp = t["counterparty"]
            lead = leads.setdefault(cp, {"wallet": cp, "transfers": [], "in": 0, "out": 0})
            lead[t["direction"]] += 1
            lead["transfers"].append({
                "signature": s["signature"], "block_time": tx.get("blockTime") or s.get("blockTime"),
                "direction": t["direction"], "asset": t["asset"], "amount": t["amount"],
                "kind": t["kind"], "wallet_signed": t["wallet_signed"],
                "solscan": "https://solscan.io/tx/" + s["signature"],
            })
    if stats["unavailable_transactions"] and not stats["partial"]:
        stats["partial"] = True
        stats["partial_reason"] = "%d transaction(s) could not be read" % stats["unavailable_transactions"]
    if len(todo) > max_transactions and not stats["partial"]:
        stats["partial"], stats["partial_reason"] = True, "transaction cap reached (%d)" % max_transactions

    # Check counterparties: drop exchanges, programs, token accounts and program-owned accounts.
    cps = sorted(leads, key=lambda c: -len(leads[c]["transfers"]))[:MAX_COUNTERPARTIES_CHECKED]
    infos = {}
    for i in range(0, len(cps), 100):
        chunk = cps[i:i + 100]
        if client.calls >= client.max_calls or client.time_left() <= 0.2:
            stats["partial"] = True
            stats["partial_reason"] = stats["partial_reason"] or "time or call limit reached before account checks"
            break
        try:
            vals = client.accounts(chunk)
        except RpcReadError:
            stats["partial"] = True
            stats["partial_reason"] = stats["partial_reason"] or "account check failed"
            break
        for a, v in zip(chunk, vals, strict=False):
            infos[a] = v
        if len(vals) != len(chunk):
            stats["partial"] = True
            stats["partial_reason"] = stats["partial_reason"] or "account check returned incomplete data"
    kept = []
    unchecked = 0
    for cp, lead in leads.items():
        why = counterparty_exclusion(cp, infos.get(cp), exchanges, wallet)
        if why:
            stats["excluded_counterparties"][why] = stats["excluded_counterparties"].get(why, 0) + 1
            continue
        if cp not in infos:
            # An unchecked account could be owned by a program, so don't report it as a wallet.
            unchecked += 1
            continue
        lead["account_checked"] = True
        kept.append(lead)
    if unchecked:
        stats["unchecked_counterparties"] = unchecked
        stats["partial"] = True
        stats["partial_reason"] = stats["partial_reason"] or (
            "%d counterparty account(s) could not be checked and were left out" % unchecked)

    for lead in kept:
        both = lead["in"] > 0 and lead["out"] > 0
        signed_in = any(t["wallet_signed"] for t in lead["transfers"] if t["direction"] == "in")
        n = len(lead["transfers"])
        if both:
            lead["strength"] = "stronger lead"
            lead["why"] = "SOL or tokens moved both ways between the two wallets"
        elif lead["out"] > 0:
            lead["strength"] = "lead"
            lead["why"] = "direct transfer signed by the caller wallet" + (" (%d transfers)" % n if n > 1 else "")
        elif signed_in:
            lead["strength"] = "lead" if n >= 2 else "weak lead"
            lead["why"] = "direct transfer signed by the caller wallet" + (" (%d transfers)" % n if n > 1 else "")
        else:
            lead["strength"] = "weak lead"
            lead["why"] = "incoming transfer(s) the caller wallet did not sign; could be unsolicited"
        lead["label"] = LEAD_LABEL
        if lead["wallet"] in known:
            e = known[lead["wallet"]]
            lead["also_listed_caller"] = ", ".join(e.get("handles", []))
        lead["transfer_count"] = n
        lead["transfers"].sort(key=lambda t: t.get("block_time") or 0, reverse=True)
        lead["transfers_total"] = n
        lead["transfers"] = lead["transfers"][:MAX_TX_PER_LEAD]
    order = {"stronger lead": 0, "lead": 1, "weak lead": 2}
    kept.sort(key=lambda l: (order[l["strength"]], -l["transfer_count"]))
    stats["leads_found"] = len(kept)
    stats["rpc_calls"] = client.calls
    stats["rpc_retries"] = client.retries
    return {"leads": kept[:MAX_LEADS], "stats": stats}

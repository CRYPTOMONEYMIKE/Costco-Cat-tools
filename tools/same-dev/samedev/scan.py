"""Live read-only lookups and analysis for Same-Dev Bag Check."""
import urllib.parse

from . import net
from .addresses import is_solana_address

SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id, not a secret
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id, not a secret
SYSTEM_PROGRAM = "11111111111111111111111111111111"  # noqa: S105  # nosec B105 - public program id, not a secret

DEAD_MC = 5000.0          # same "dead" line as /dev (safety_tools.DEAD_MC)
LOW_LIQ = 1000.0          # pool liquidity under $1,000 = hard to sell
RUGGED_LIQ = 100.0        # liquidity under $100 = pulled / gone
MAX_OTHERS = 50           # RugCheck lists at most 50 creator tokens
MAX_WALLET_MINTS = 40     # held coins looked up for a wallet
SIG_PAGE = 1000
MAX_SIG_PAGES = 3
MAX_FUNDING_TX = 4

B58 = set("123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz")


def safe_addr(a):
    return isinstance(a, str) and is_solana_address(a)


def num(x):
    try:
        if x is None or isinstance(x, bool):
            return None
        v = float(x)
    except (TypeError, ValueError):
        return None
    if v != v or v in (float("inf"), float("-inf")):
        return None
    return v


def clean_label(s, n=18):
    s = "".join(ch for ch in str(s or "") if ch.isprintable() and ch not in "@<>")
    s = " ".join(s.split())
    return s[:n] if s else "?"


# ---------------------------------------------------------------- classification

def account_kind(address, rpc_transport=None):
    """'mint' if the address is an SPL/Token-2022 mint, 'wallet' otherwise (system account, program, or missing)."""
    res = net.try_endpoints("getAccountInfo", [address, {"encoding": "jsonParsed"}], rpc_transport)
    val = res.get("value") if isinstance(res, dict) else None
    if not isinstance(val, dict):
        return "wallet"
    data = val.get("data")
    if val.get("owner") in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM) and isinstance(data, dict):
        parsed = data.get("parsed")
        if isinstance(parsed, dict) and parsed.get("type") == "mint":
            return "mint"
    return "wallet"


def resolve_dex_pair(pair, get_transport=None):
    """DexScreener link may point at a pair; return its Solana base token mint, or the address itself."""
    try:
        d = net.http_get_json("https://api.dexscreener.com/latest/dex/pairs/solana/" + pair, get_transport)
    except Exception:  # noqa: BLE001
        return pair
    pairs = []
    if isinstance(d, dict):
        if isinstance(d.get("pairs"), list):
            pairs = d["pairs"]
        elif isinstance(d.get("pair"), dict):
            pairs = [d["pair"]]
    for p in pairs:
        base = (p or {}).get("baseToken") or {}
        addr = base.get("address")
        if safe_addr(addr):
            return addr
    return pair


# ---------------------------------------------------------------- data sources

def rugcheck_report(mint, get_transport=None):
    try:
        d = net.http_get_json("https://api.rugcheck.xyz/v1/tokens/%s/report" % mint, get_transport)
    except Exception:  # noqa: BLE001
        return None
    return d if isinstance(d, dict) and not d.get("error") else None


def jup_tokens(mints, get_transport=None):
    """Jupiter lite-api search by mint list (up to 100 per call). Returns {mint: token dict}."""
    out = {}
    mints = [m for m in dict.fromkeys(mints) if safe_addr(m)]
    for k in range(0, len(mints), 50):
        chunk = mints[k:k + 50]
        url = "https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(",".join(chunk))
        d = None
        try:
            d = net.http_get_json(url, get_transport)
        except Exception:  # noqa: BLE001 - one failed batch just leaves those names/prices unknown
            d = None
        if isinstance(d, list):
            for t in d:
                if isinstance(t, dict) and safe_addr(t.get("id")):
                    out[t["id"]] = t
    return out


def dex_liquidity(mints, get_transport=None):
    """Best (largest) DexScreener pool liquidity and market cap per mint, as a fallback."""
    out = {}
    mints = [m for m in dict.fromkeys(mints) if safe_addr(m)]
    for k in range(0, len(mints), 30):
        chunk = mints[k:k + 30]
        d = None
        try:
            d = net.http_get_json("https://api.dexscreener.com/latest/dex/tokens/" + ",".join(chunk), get_transport)
        except Exception:  # noqa: BLE001 - DexScreener is only a fallback
            d = None
        for p in (d.get("pairs") or []) if isinstance(d, dict) else []:
            if not isinstance(p, dict) or p.get("chainId") != "solana":
                continue
            mint = (p.get("baseToken") or {}).get("address")
            if mint not in chunk:
                continue
            liq = num((p.get("liquidity") or {}).get("usd"))
            mc = num(p.get("marketCap")) or num(p.get("fdv"))
            cur = out.setdefault(mint, {"liquidity": None, "mcap": None,
                                        "symbol": (p.get("baseToken") or {}).get("symbol"),
                                        "name": (p.get("baseToken") or {}).get("name")})
            if liq is not None and (cur["liquidity"] is None or liq > cur["liquidity"]):
                cur["liquidity"] = liq
            if mc is not None and cur["mcap"] is None:
                cur["mcap"] = mc
    return out


# ---------------------------------------------------------------- funding wallet

def _system_transfers_to(tx, target):
    found = []
    msg = ((tx or {}).get("transaction") or {}).get("message") or {}
    groups = [msg.get("instructions") or []]
    for inner in ((tx.get("meta") or {}).get("innerInstructions") or []):
        groups.append(inner.get("instructions") or [])
    for g in groups:
        for ins in g:
            if not isinstance(ins, dict) or ins.get("program") != "system":
                continue
            p = ins.get("parsed")
            if not isinstance(p, dict) or p.get("type") not in ("transfer", "createAccount", "transferWithSeed"):
                continue
            info = p.get("info") or {}
            dest = info.get("destination") or info.get("newAccount")
            src = info.get("source")
            if dest == target and safe_addr(src) and src != target:
                found.append((src, num(info.get("lamports")) or 0))
    return found


def funding_wallet(creator, rpc_transport=None):
    """Find the wallet that first sent SOL to the creator.

    Returns {"funder": addr|None, "lamports": n, "complete": bool, "checked": bool, "note": str}.
    complete=False means the creator has more history than we page through, so the first funding is not visible."""
    out = {"funder": None, "lamports": 0, "complete": False, "checked": False, "note": ""}
    if not safe_addr(creator):
        return out
    before = None
    sigs = []
    try:
        for _ in range(MAX_SIG_PAGES):
            p = {"limit": SIG_PAGE}
            if before:
                p["before"] = before
            res = net.try_endpoints("getSignaturesForAddress", [creator, p], rpc_transport)
            page = res if isinstance(res, list) else []
            sigs += page
            if len(page) < SIG_PAGE:
                # Health fix Dec 29 2026: a short page from an endpoint that drops older history is not the end
                # of the creator's history.
                src = net.last_signature_endpoint() if rpc_transport is None else None
                if src is not None and net.FULL_HISTORY_HOST not in str(src):
                    out["note"] = "history lookup incomplete"
                    return out
                out["complete"] = True
                break
            before = page[-1].get("signature")
    except Exception:  # noqa: BLE001
        out["note"] = "history lookup failed"
        return out
    out["checked"] = True
    if not out["complete"]:
        out["note"] = "creator has more than %s transactions, so its very first funding is not visible" % (
            MAX_SIG_PAGES * SIG_PAGE)
        return out
    good = [s for s in sigs if isinstance(s, dict) and not s.get("err")]
    oldest = list(reversed(good))[:MAX_FUNDING_TX]
    for s in oldest:
        tx = None
        try:
            tx = net.try_endpoints("getTransaction", [s.get("signature"), {
                "encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}], rpc_transport)
        except Exception:  # noqa: BLE001 - skip a transaction we cannot read
            tx = None
        if not isinstance(tx, dict):
            continue
        tr = _system_transfers_to(tx, creator)
        if tr:
            src, lamports = max(tr, key=lambda t: t[1])
            out["funder"] = src
            out["lamports"] = lamports
            return out
        keys = [k.get("pubkey") if isinstance(k, dict) else k
                for k in ((tx.get("transaction") or {}).get("message") or {}).get("accountKeys") or []]
        if creator in keys:
            i = keys.index(creator)
            meta = tx.get("meta") or {}
            pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
            if i < len(pre) and i < len(post) and post[i] > pre[i] and keys and keys[0] != creator and safe_addr(keys[0]):
                out["funder"] = keys[0]
                out["lamports"] = post[i] - pre[i]
                return out
    out["note"] = "no incoming SOL transfer found in the creator's earliest transactions"
    return out


# ---------------------------------------------------------------- status + verdict

def coin_status(c):
    """alive | low-liq | rugged/dead | unknown"""
    mc, liq = c.get("mcap"), c.get("liquidity")
    if c.get("rugged"):
        return "rugged/dead"
    if mc is None and liq is None:
        return "unknown"
    if liq is not None and liq < RUGGED_LIQ:
        return "rugged/dead"
    if mc is not None and mc < DEAD_MC:
        return "rugged/dead"
    if liq is not None and liq < LOW_LIQ:
        return "low-liq"
    return "alive"


def _merge_coin(mint, rc_entry, jup, dex, rugged=False):
    jup = jup or {}
    dex = dex or {}
    rc_entry = rc_entry or {}
    mc = num(jup.get("mcap"))
    if mc is None:
        mc = num(rc_entry.get("marketCap"))
    if mc is None:
        mc = dex.get("mcap")
    liq = num(jup.get("liquidity"))
    if liq is None:
        liq = dex.get("liquidity")
    c = {
        "mint": mint,
        "symbol": clean_label(jup.get("symbol") or dex.get("symbol") or ""),
        "name": clean_label(jup.get("name") or dex.get("name") or "", 28),
        "mcap": mc, "liquidity": liq, "rugged": bool(rugged),
        "createdAt": rc_entry.get("createdAt") or jup.get("createdAt"),
        "dev": jup.get("dev") if safe_addr(jup.get("dev")) else None,
    }
    if c["symbol"] == "?":
        c["symbol"] = c["name"] if c["name"] != "?" else mint[:4] + "\u2026"
    c["status"] = coin_status(c)
    return c


def verdict_for_token(others, dev_mints, history_flag, funder_coins):
    """Return (icon, level, plain-English verdict)."""
    listed = len(others)
    dead = sum(1 for c in others if c["status"] == "rugged/dead")
    total = max(listed, int(dev_mints or 0) - 1 if dev_mints else 0)
    if history_flag:
        return ("\U0001F6A9", "high",
                "Careful! RugCheck marks this creator's history as a danger sign: coins they made before later "
                "crashed to almost nothing.")
    if total >= 50 or (total >= 10 and listed and dead / max(listed, 1) >= 0.6):
        if listed:
            tail = " and %d of the %d we can see are dead or rugged" % (dead, listed)
        else:
            tail = ""
        return ("\U0001F6A9", "high",
                "Careful! This dev makes lots of coins (%d other%s launched%s). Serial launchers usually move on "
                "fast and leave holders behind." % (total, "" if total == 1 else "s", tail))
    if total >= 10:
        return ("\u26A0\uFE0F", "medium",
                "Heads up: this dev has launched about %d other coins. People who launch that many often abandon "
                "their older coins." % total)
    if dead >= 3:
        return ("\u26A0\uFE0F", "medium",
                "Heads up: %d of this dev's other coins are now dead or rugged. Check that before trusting this one."
                % dead)
    if funder_coins:
        return ("\u26A0\uFE0F", "medium",
                "Heads up: the wallet that funded this dev also launched %d coin%s of its own. Linked wallets can "
                "mean the same person is behind more launches." % (len(funder_coins), "" if len(funder_coins) == 1 else "s"))
    if total >= 1:
        return ("\U0001F7E1", "low",
                "This dev launched %d other coin%s. Look at how those did (below) before trusting this one." % (
                    total, "" if total == 1 else "s"))
    if listed == 0 and dev_mints in (None, 0, 1):
        return ("\u2705", "fresh",
                "No other coins found from this dev. That can be a good sign, but a brand-new dev has no track "
                "record yet, so it is not a guarantee.")
    return ("\U0001F7E1", "low", "Creator history is incomplete. Check the details below.")


def analyze_token(mint, rpc_transport=None, get_transport=None, with_funding=True):
    rc = rugcheck_report(mint, get_transport)
    jup_self = jup_tokens([mint], get_transport).get(mint) or {}
    rc = rc or {}
    creator = rc.get("creator") if safe_addr(rc.get("creator")) else None
    if not creator and safe_addr(jup_self.get("dev")):
        creator = jup_self["dev"]
    ct = rc.get("creatorTokens")
    ct_list = [x for x in ct if isinstance(x, dict) and safe_addr(x.get("mint"))] if isinstance(ct, list) else []
    risks = [str(r.get("name") or "") for r in (rc.get("risks") or []) if isinstance(r, dict)]
    history_flag = any("creator history" in r.lower() for r in risks)
    audit = jup_self.get("audit") or {}
    dev_mints = audit.get("devMints")
    dev_mints = int(dev_mints) if isinstance(dev_mints, (int, float)) and not isinstance(dev_mints, bool) else None
    other_entries = [x for x in ct_list if x.get("mint") != mint][:MAX_OTHERS]
    other_mints = [x["mint"] for x in other_entries]
    jup_others = jup_tokens(other_mints, get_transport) if other_mints else {}
    need_dex = [m for m in other_mints if m not in jup_others or num(jup_others[m].get("liquidity")) is None]
    dex_others = dex_liquidity(need_dex, get_transport) if need_dex else {}
    self_dex = {}
    if num(jup_self.get("liquidity")) is None:
        self_dex = dex_liquidity([mint], get_transport)
    self_entry = next((x for x in ct_list if x.get("mint") == mint), {})
    token = _merge_coin(mint, self_entry, jup_self, self_dex.get(mint), rc.get("rugged"))
    meta = rc.get("tokenMeta") or {}
    if token["symbol"] in ("?", mint[:4] + "\u2026") and meta.get("symbol"):
        token["symbol"] = clean_label(meta.get("symbol"))
    if token["name"] == "?" and meta.get("name"):
        token["name"] = clean_label(meta.get("name"), 28)
    others = [_merge_coin(x["mint"], x, jup_others.get(x["mint"]), dex_others.get(x["mint"])) for x in other_entries]
    others.sort(key=lambda c: str(c.get("createdAt") or ""), reverse=True)
    funding = funding_wallet(creator, rpc_transport) if (creator and with_funding) else {
        "funder": None, "checked": False, "complete": False, "note": "", "lamports": 0}
    funder_coins = []
    funder_dev_mints = None
    if funding.get("funder"):
        # Coins launched by the funding wallet itself: siblings whose Jupiter dev is the funder, plus a
        # RugCheck lookup is not possible by wallet, so we check the funder's own launches via sibling devs
        # and via any creator token whose dev differs from the creator.
        for c in others:
            if c.get("dev") and c["dev"] == funding["funder"]:
                funder_coins.append(c)
    lp = rc.get("launchpad")
    launchpad = (lp.get("name") if isinstance(lp, dict) else None) or jup_self.get("launchpad")
    creator_pct = None
    supply = num((rc.get("token") or {}).get("supply"))
    cb = num(rc.get("creatorBalance"))
    if supply and cb is not None:
        creator_pct = round(100 * cb / supply, 2)
    icon, level, verdict = verdict_for_token(others, dev_mints, history_flag, funder_coins)
    return {
        "kind": "token", "mint": mint, "token": token, "creator": creator,
        "creator_found": bool(creator), "sources_ok": bool(rc) or bool(jup_self),
        "creator_list_available": isinstance(ct, list),
        "others": others, "dev_mints": dev_mints,
        "dev_migrations": audit.get("devMigrations"),
        "history_flag": history_flag, "launchpad": clean_label(launchpad, 20) if launchpad else None,
        "creator_pct": creator_pct, "funding": funding, "funder_coins": funder_coins,
        "funder_dev_mints": funder_dev_mints,
        "icon": icon, "level": level, "verdict": verdict,
    }


def held_mints(owner, rpc_transport=None):
    mints = []
    for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        res = None
        try:
            res = net.try_endpoints("getTokenAccountsByOwner", net.token_account_params(owner, prog), rpc_transport)
        except Exception:  # noqa: BLE001 - partial result is still useful
            res = None
        for a in (res.get("value") or []) if isinstance(res, dict) else []:
            try:
                info = a["account"]["data"]["parsed"]["info"]
                amt = num(info["tokenAmount"].get("uiAmount")) or 0
                mint = info.get("mint")
            except (KeyError, TypeError):
                continue
            if amt > 0 and safe_addr(mint) and mint not in mints:
                mints.append(mint)
    return mints


def analyze_wallet(owner, rpc_transport=None, get_transport=None):
    """Group the coins a PUBLIC wallet holds by their creator (dev)."""
    mints = held_mints(owner, rpc_transport)
    checked = mints[:MAX_WALLET_MINTS]
    jup = jup_tokens(checked, get_transport) if checked else {}
    missing = [m for m in checked if m not in jup or not safe_addr(jup[m].get("dev"))]
    rc_dev = {}
    for m in missing[:15]:
        rc = rugcheck_report(m, get_transport)
        if rc and safe_addr(rc.get("creator")):
            rc_dev[m] = rc["creator"]
    coins = []
    for m in checked:
        j = jup.get(m) or {}
        c = _merge_coin(m, {}, j, {})
        c["dev"] = j.get("dev") if safe_addr(j.get("dev")) else rc_dev.get(m)
        coins.append(c)
    groups = {}
    unknown = []
    for c in coins:
        if c["dev"]:
            groups.setdefault(c["dev"], []).append(c)
        else:
            unknown.append(c)
    shared = sorted([(d, cs) for d, cs in groups.items() if len(cs) >= 2], key=lambda g: -len(g[1]))
    singles = [(d, cs) for d, cs in groups.items() if len(cs) == 1]
    if shared:
        biggest = len(shared[0][1])
        dead = sum(1 for _, cs in shared for c in cs if c["status"] == "rugged/dead")
        icon, level = ("\U0001F6A9", "high") if biggest >= 3 or dead >= 2 else ("\u26A0\uFE0F", "medium")
        verdict = ("%d dev%s made more than one coin in this wallet. When several bags come from the same dev, "
                   "one person can dump them together, so the wallet is less spread out than it looks." % (
                       len(shared), "" if len(shared) == 1 else "s"))
    elif coins:
        icon, level = "\u2705", "fresh"
        verdict = "No two coins in this wallet share the same dev (among the coins whose dev we could find)."
    else:
        icon, level = "\u2753", "unknown"
        verdict = "This wallet holds no tokens right now, so there is nothing to group by dev."
    return {"kind": "wallet", "wallet": owner, "held": len(mints), "checked": len(checked), "coins": coins,
            "shared": shared, "singles": singles, "unknown": unknown,
            "icon": icon, "level": level, "verdict": verdict}

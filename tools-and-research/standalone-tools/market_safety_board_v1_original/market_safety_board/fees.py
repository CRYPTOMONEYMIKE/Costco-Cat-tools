"""/fees <CA> - pump.fun / PumpSwap creator-fee routing check (read-only public Solana RPC)."""
import base64
import os
import re
from datetime import datetime

from .net import FetchError, rpc_call
from .solana import b58decode, b58encode, find_program_address, short

DEFAULT_RPC = "https://api.mainnet-beta.solana.com"
PUMP_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
PUMPSWAP_PROGRAM = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
PUMP_FEES_PROGRAM = "pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ"
WSOL_MINT = "So11111111111111111111111111111111111111112"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
ATA_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
SYSTEM_PROGRAM = "11111111111111111111111111111111"

BC_DISC = bytes([23, 183, 248, 55, 96, 216, 172, 96])
POOL_DISC = bytes([241, 154, 109, 4, 17, 177, 109, 188])
SHARING_DISC = bytes([216, 74, 9, 0, 56, 140, 93, 75])

DOT = {"green": "🟢", "yellow": "🟡", "red": "🔴"}
NFA = "Read-only check of public on-chain data. We never ask for keys or wallet connects. Not financial advice, DYOR. 🐈"

_B58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]+$")


def _now():
    return datetime.now().astimezone().strftime("%b %d, %Y %I:%M %p %Z")


def rpc_url_default():
    return os.environ.get("SOLANA_RPC_URL") or DEFAULT_RPC


def clean_ca(ca):
    """Pull a mint out of user input (plain CA, or a pump.fun / Solscan link)."""
    s = str(ca or "").strip()
    if not s:
        return ""
    if len(s.split()) > 1 and not s.lower().startswith(("http://", "https://")):
        return s  # multiple words (e.g. a pasted seed phrase): reject as a whole
    m = re.search(r"(?:pump\.fun/(?:coin/)?|solscan\.io/token/|dexscreener\.com/solana/)([1-9A-HJ-NP-Za-km-z]{32,44})", s)
    if m:
        return m.group(1)
    return s.split()[0] if s.split() else ""


def validate_ca(ca):
    """Return (ok, reason)."""
    s = clean_ca(ca)
    if not s:
        return False, "no contract address was given. Try /fees <CA>."
    if len(s.split()) > 1:
        return False, "that looks like more than one word. Only paste the coin's public contract address; seed phrases are never needed here."
    if not _B58_RE.match(s):
        return False, "that address has characters that aren't allowed in a Solana address."
    if not (32 <= len(s) <= 44):
        return False, "that address is %d characters long; Solana addresses are 32–44." % len(s)
    try:
        if len(b58decode(s)) != 32:
            return False, "that address doesn't decode to a 32-byte Solana public key."
    except ValueError:
        return False, "that address isn't valid base58."
    return True, None


def _acct_bytes(acc):
    if not acc:
        return None
    data = acc.get("data")
    if isinstance(data, list) and data and data[1] == "base64":
        try:
            return base64.b64decode(data[0])
        except Exception:
            return None
    return None


def _pk(b, o):
    return b58encode(b[o:o + 32])


def _u64(b, o):
    return int.from_bytes(b[o:o + 8], "little")


def parse_bonding_curve(b):
    if b is None or len(b) < 49 or b[:8] != BC_DISC:
        return None
    o = 8
    out = {
        "virtual_token_reserves": _u64(b, o), "virtual_quote_reserves": _u64(b, o + 8),
        "real_token_reserves": _u64(b, o + 16), "real_quote_reserves": _u64(b, o + 24),
        "token_total_supply": _u64(b, o + 32), "complete": bool(b[48]), "creator": None,
        "is_holder_reward": False, "creator_fee_bps": None, "quote_mint": None, "account_len": len(b),
    }
    o = 49
    if len(b) >= o + 32:
        out["creator"] = _pk(b, o)
    o += 32  # 81
    o += 2   # mayhem, cashback -> 83
    if len(b) >= o + 32:
        out["quote_mint"] = _pk(b, o)
    o += 32  # 115
    if len(b) >= o + 8:
        out["creator_fee_bps"] = _u64(b, o)
    o += 8 + 1  # creator_fee_bps + can_edit -> 124
    if len(b) > o:
        out["is_holder_reward"] = bool(b[o])
    return out


def parse_pool(b):
    if b is None or len(b) < 211 or b[:8] != POOL_DISC:
        return None
    out = {"index": int.from_bytes(b[9:11], "little"), "creator": _pk(b, 11), "base_mint": _pk(b, 43),
           "quote_mint": _pk(b, 75), "coin_creator": None, "is_holder_reward": False,
           "creator_fee_bps": None, "account_len": len(b)}
    if len(b) >= 243:
        out["coin_creator"] = _pk(b, 211)
    # 243 mayhem, 244 cashback, 245..261 virtual quote i128, 261..269 creator_fee_bps, 269 can_edit, 270 holder reward
    if len(b) >= 269:
        out["creator_fee_bps"] = _u64(b, 261)
    if len(b) > 270:
        out["is_holder_reward"] = bool(b[270])
    return out


def parse_sharing_config(b):
    if b is None or len(b) < 80 or b[:8] != SHARING_DISC:
        return None
    n = int.from_bytes(b[76:80], "little")
    holders = []
    p = 80
    for _ in range(min(n, 64)):
        if len(b) < p + 34:
            break
        holders.append({"address": _pk(b, p), "share_bps": int.from_bytes(b[p + 32:p + 34], "little")})
        p += 34
    return {"version": b[9], "status": "active" if b[10] == 1 else "paused", "mint": _pk(b, 11),
            "admin": _pk(b, 43), "admin_revoked": bool(b[75]), "shareholders": holders,
            "shareholders_declared": n, "complete_list": len(holders) == n}


def _multi(url, keys, timeout):
    res = rpc_call(url, "getMultipleAccounts", [keys, {"encoding": "base64", "commitment": "confirmed"}], timeout=timeout)
    vals = res.get("value") if isinstance(res, dict) else None
    if not isinstance(vals, list) or len(vals) != len(keys):
        raise FetchError("bad_json", "The Solana RPC sent back an unexpected account list.")
    return vals


def fetch_fees(ca, rpc_url=None, timeout=12.0):
    url = rpc_url or rpc_url_default()
    out = {"ok": False, "status": "yellow", "ca": clean_ca(ca), "error": None, "error_kind": None,
           "rpc": url, "checked_at": _now(), "platform": None, "fee_mode": "unknown",
           "recipients": [], "redirected": None, "notes": [], "partial": False}
    ok, why = validate_ca(ca)
    if not ok:
        out.update({"error": why, "error_kind": "invalid_ca"})
        return out
    mint = out["ca"]
    try:
        mb = b58decode(mint)
        bc_pda, _ = find_program_address([b"bonding-curve", mb], PUMP_PROGRAM)
        pa_pda, _ = find_program_address([b"pool-authority", mb], PUMP_PROGRAM)
        pool_pda, _ = find_program_address(
            [b"pool", (0).to_bytes(2, "little"), b58decode(pa_pda), mb, b58decode(WSOL_MINT)], PUMPSWAP_PROGRAM)
        sc_pda, _ = find_program_address([b"sharing-config", mb], PUMP_FEES_PROGRAM)
        out.update({"bonding_curve_pda": bc_pda, "pool_authority_pda": pa_pda, "pumpswap_pool_pda": pool_pda,
                    "sharing_config_pda": sc_pda})
        mint_acc, bc_acc, pool_acc, sc_acc = _multi(url, [mint, bc_pda, pool_pda, sc_pda], timeout)
    except FetchError as e:
        out["error"], out["error_kind"] = e.message, e.kind
        return out
    except Exception as e:  # defensive: never crash the bot
        out["error"], out["error_kind"] = "Unexpected error while reading Solana: %s" % e, "internal"
        return out

    if mint_acc is None:
        out.update({"error": "No account exists at that address on Solana mainnet.", "error_kind": "not_found"})
        return out
    if mint_acc.get("owner") not in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
        out.update({"error": "That address exists, but it isn't a token mint (it's owned by %s)." % short(mint_acc.get("owner") or "?"),
                    "error_kind": "not_a_mint"})
        return out
    out["token_program"] = "Token-2022" if mint_acc.get("owner") == TOKEN_2022_PROGRAM else "SPL Token"

    bc = parse_bonding_curve(_acct_bytes(bc_acc)) if bc_acc and bc_acc.get("owner") == PUMP_PROGRAM else None
    pool = parse_pool(_acct_bytes(pool_acc)) if pool_acc and pool_acc.get("owner") == PUMPSWAP_PROGRAM else None
    sc = parse_sharing_config(_acct_bytes(sc_acc)) if sc_acc and sc_acc.get("owner") == PUMP_FEES_PROGRAM else None
    if sc and sc["mint"] != mint:
        sc = None
    out["bonding_curve"], out["pumpswap_pool"], out["sharing_config"] = bc, pool, sc

    if bc is None and pool is None:
        out.update({"ok": True, "platform": "not_pumpfun", "fee_mode": "not_pumpfun", "status": "yellow"})
        return out

    if bc is not None:
        out["platform"] = "pump.fun"
        out["stage"] = "graduated (bonding curve complete)" if bc["complete"] else "on the bonding curve"
        creator = bc["creator"]
    else:
        out["platform"] = "PumpSwap"
        out["stage"] = "PumpSwap pool"
        creator = pool["coin_creator"]
    if pool is not None and bc is not None and bc["complete"]:
        out["stage"] = "graduated to PumpSwap"
    if bc is not None and bc["complete"] and pool is None:
        out["notes"].append("Bonding curve is complete but the canonical PumpSwap pool wasn't found (older coins migrated to Raydium).")

    holder_reward = bool((bc and bc["is_holder_reward"]) or (pool and pool["is_holder_reward"]))
    out["holder_reward_coin"] = holder_reward
    fee_bps = None
    if pool is not None and pool["creator_fee_bps"]:
        fee_bps = pool["creator_fee_bps"]
    elif bc is not None and bc["creator_fee_bps"]:
        fee_bps = bc["creator_fee_bps"]
    out["custom_creator_fee_bps"] = fee_bps
    pool_cc = pool["coin_creator"] if pool else None
    out["creator_field"] = creator
    out["pool_coin_creator"] = pool_cc

    zero = SYSTEM_PROGRAM
    sharing_points = {sc_pda}
    routed_to_sharing = (creator in sharing_points) or (pool_cc in sharing_points)

    if sc is not None:
        out["fee_mode"] = "shared"
        out["recipients"] = [dict(h, share_pct=h["share_bps"] / 100.0) for h in sc["shareholders"]]
        out["redirected"] = True
        if not routed_to_sharing:
            out["notes"].append("A fee-sharing config exists, but the creator field doesn't point at it, so routing may be mid-change.")
            out["partial"] = True
        if not sc["complete_list"] or not sc["shareholders"]:
            out["partial"] = True
            out["notes"].append("The shareholder list couldn't be fully read.")
        if sc["status"] != "active":
            out["notes"].append("The fee-sharing config is currently paused.")
        out["status"] = "yellow"
    elif routed_to_sharing:
        out["fee_mode"] = "shared_unreadable"
        out["redirected"] = True
        out["partial"] = True
        out["notes"].append("Creator fees point at a fee-sharing config, but that config couldn't be read.")
        out["status"] = "yellow"
    elif holder_reward:
        out["fee_mode"] = "holder_rewards"
        out["redirected"] = True
        out["recipients"] = [{"address": creator, "share_bps": None, "share_pct": None, "role": "holder rewards vault/creator field"}] if creator else []
        out["status"] = "yellow"
    elif not creator or creator == zero:
        out["fee_mode"] = "no_creator"
        out["redirected"] = None
        out["notes"].append("No creator is set on this coin, so no creator fees are being routed to a creator wallet.")
        out["status"] = "yellow"
    else:
        out["fee_mode"] = "single_creator"
        out["redirected"] = False
        out["recipients"] = [{"address": creator, "share_bps": 10000, "share_pct": 100.0}]
        if pool_cc and pool_cc not in (creator, zero):
            out["redirected"] = True
            out["fee_mode"] = "creator_mismatch"
            out["recipients"] = [{"address": creator, "share_bps": None, "share_pct": None, "role": "bonding curve creator"},
                                 {"address": pool_cc, "share_bps": None, "share_pct": None, "role": "PumpSwap pool coin_creator"}]
            out["notes"].append("The bonding curve creator and the PumpSwap pool coin_creator are different wallets.")
        if fee_bps:
            out["redirected"] = True
            out["notes"].append("This coin has a custom creator fee of %.2f%%." % (fee_bps / 100.0))
        out["status"] = "yellow" if out["redirected"] else "green"

    # Vault balances (best effort; failure only marks partial)
    try:
        vault_keys, labels = [], []
        vault_owner = sc_pda if (sc is not None or routed_to_sharing) else creator
        if vault_owner and vault_owner != zero:
            cv, _ = find_program_address([b"creator-vault", b58decode(vault_owner)], PUMP_PROGRAM)
            vault_keys.append(cv); labels.append("pump_creator_vault")
            if pool is not None:
                auth, _ = find_program_address([b"creator_vault", b58decode(vault_owner)], PUMPSWAP_PROGRAM)
                ata, _ = find_program_address([b58decode(auth), b58decode(TOKEN_PROGRAM), b58decode(WSOL_MINT)], ATA_PROGRAM)
                vault_keys += [auth, ata]; labels += ["pumpswap_vault_authority", "pumpswap_vault_wsol_ata"]
        if vault_keys:
            vals = _multi(url, vault_keys, timeout)
            vaults = {}
            for lab, key, acc in zip(labels, vault_keys, vals):
                vaults[lab] = {"address": key, "exists": acc is not None,
                               "lamports": acc.get("lamports") if acc else 0}
                if lab == "pumpswap_vault_wsol_ata" and acc is not None:
                    raw = _acct_bytes(acc)
                    if raw and len(raw) >= 72:
                        vaults[lab]["wsol_amount"] = _u64(raw, 64) / 1e9
            out["vaults"] = vaults
    except FetchError as e:
        out["partial"] = True
        out["notes"].append("Fee vault balances couldn't be read: %s" % e.message)
    except Exception:
        out["partial"] = True
        out["notes"].append("Fee vault balances couldn't be read.")

    if out["partial"] and out["status"] == "green":
        out["status"] = "yellow"  # never green when part of the data couldn't be read
    out["ok"] = True
    return out


def _sol(lamports):
    return "%.4f SOL" % ((lamports or 0) / 1e9)


def format_fees(ca=None, info=None, rpc_url=None, timeout=12.0):
    """Telegram-ready text for /fees <CA>."""
    if info is None:
        info = fetch_fees(ca, rpc_url=rpc_url, timeout=timeout)
    ca_s = info.get("ca") or "?"
    head = ["💸 Creator Fee Check 🔎", "🪙 CA: %s" % ca_s]

    if not info.get("ok"):
        kind = info.get("error_kind")
        if kind == "invalid_ca":
            plain = "🤨 Hmm, %s ✏️ Please paste the coin's public Solana contract address and try again." % info.get("error")
            label = "NOT A VALID SOLANA ADDRESS"
        elif kind in ("not_found", "not_a_mint"):
            plain = "🤷 %s Double-check the CA you pasted. 🔍" % info.get("error")
            label = "ADDRESS NOT A TOKEN"
        else:
            plain = ("😕 Oops, we couldn't read Solana right now. %s ⏳ Give it a minute and try again. "
                     "Until then this is unknown, not safe. 🙏" % (info.get("error") or ""))
            label = "UNKNOWN (couldn't read the data)"
        return "\n".join(head + ["🟡 Status: %s" % label, "", plain, "", "── Technical details ──",
                                 "• RPC: %s" % info.get("rpc"), "• Problem: %s" % (kind or "unknown"),
                                 "• Checked: %s" % info.get("checked_at"), "", NFA])

    mode = info.get("fee_mode")
    recips = info.get("recipients") or []
    if mode == "not_pumpfun":
        plain = ["🤷 This token doesn't look like a pump.fun coin. We couldn't find a pump.fun bonding curve or a PumpSwap pool for it. 🧐",
                 "So there's no pump.fun creator fee setup to show here. That doesn't make it good or bad, it just means this check doesn't apply. ℹ️"]
        label = "NOT A PUMP.FUN TOKEN"
    elif mode == "single_creator" and not info.get("redirected"):
        plain = ["✅ Creator fees for this coin go to one wallet: the creator, %s. 👛" % short(recips[0]["address"]),
                 "👍 We didn't see any fee sharing or custom setup on-chain. 🔍"]
        label = "STANDARD CREATOR FEES"
    elif mode == "shared":
        bits = ", ".join("%s (%s)" % (short(r["address"]), "n/a" if r.get("share_pct") is None else "%.4g%%" % r["share_pct"]) for r in recips)
        if len(recips) == 1:
            plain = ["🔀 This coin uses pump.fun fee sharing. Creator fees go to %s instead of a plain creator wallet. 📬" % bits]
        else:
            plain = ["🔀 This coin splits its creator fees between %d wallets: %s. 📬" % (len(recips), bits)]
        plain.append("👀 That's a custom setup, so check who those wallets are before you trust the story behind the coin. 🧐")
        label = "CUSTOM FEE SHARING"
    elif mode == "holder_rewards":
        plain = ["🎁 This is a holder rewards coin, so creator fees are set aside for holders instead of going straight to the creator's wallet. 👥",
                 "👀 That's a different setup from normal, so read the details below. 🔍"]
        label = "HOLDER REWARDS COIN"
    elif mode == "creator_mismatch":
        plain = ["🤔 The bonding curve and the PumpSwap pool list different creator wallets for this coin. 🔀",
                 "👀 Worth a closer look at the details below. 🧐"]
        label = "CREATOR FIELDS DIFFER"
    elif mode == "shared_unreadable":
        plain = ["😕 This coin's creator fees point at a fee-sharing setup, but we couldn't read who gets the split. ⏳",
                 "🙏 Treat this as unknown for now and try again in a bit."]
        label = "UNKNOWN (partial data)"
    else:
        plain = ["🤷 We couldn't find a creator wallet set for this coin, so we can't say who gets creator fees. 🧐",
                 "🙏 Treat this as unknown."]
        label = "UNKNOWN CREATOR"
    status = info.get("status", "yellow")
    if status == "green" and (info.get("partial") or mode != "single_creator"):
        status = "yellow"

    lines = head + ["%s Status: %s" % (DOT[status], label), ""] + plain + ["", "── Technical details (Solana mainnet) ──"]
    if info.get("platform") and mode != "not_pumpfun":
        lines.append("• Platform: %s · stage: %s · token program: %s" % (info["platform"], info.get("stage"), info.get("token_program")))
        lines.append("• Bonding curve PDA: %s%s" % (info.get("bonding_curve_pda"), "" if info.get("bonding_curve") else " (not found)"))
        if info.get("bonding_curve"):
            lines.append("• Bonding curve creator field: %s" % info["bonding_curve"].get("creator"))
        lines.append("• PumpSwap pool PDA (index 0, WSOL quote): %s%s" % (info.get("pumpswap_pool_pda"), "" if info.get("pumpswap_pool") else " (not found)"))
        if info.get("pumpswap_pool"):
            lines.append("• PumpSwap pool coin_creator: %s" % info["pumpswap_pool"].get("coin_creator"))
        sc = info.get("sharing_config")
        lines.append("• Fee-sharing config PDA: %s%s" % (info.get("sharing_config_pda"), "" if sc else " (none)"))
        if sc:
            lines.append("• Sharing config: %s · admin %s · admin revoked: %s" % (sc["status"], sc["admin"], "yes" if sc["admin_revoked"] else "no"))
        for r in recips:
            share = "" if r.get("share_pct") is None else " · %.2f%%" % r["share_pct"]
            role = " (%s)" % r["role"] if r.get("role") else ""
            lines.append("• Fee recipient%s: %s%s" % (role, r["address"], share))
        if info.get("custom_creator_fee_bps"):
            lines.append("• Custom creator fee: %.2f%% (%d bps)" % (info["custom_creator_fee_bps"] / 100.0, info["custom_creator_fee_bps"]))
        for lab, v in (info.get("vaults") or {}).items():
            extra = ""
            if "wsol_amount" in v:
                extra = " · holds %.4f WSOL" % v["wsol_amount"]
            elif lab != "pumpswap_vault_authority":
                extra = " · balance %s" % _sol(v["lamports"])
            lines.append("• %s: %s%s%s" % (lab.replace("_", " "), v["address"], "" if v["exists"] else " (not created yet)", extra))
        lines.append("• Redirected / custom: %s" % {True: "yes", False: "no", None: "unknown"}[info.get("redirected")])
    else:
        lines.append("• Token program: %s" % info.get("token_program"))
        lines.append("• Bonding curve PDA %s and PumpSwap pool PDA %s were not found." % (info.get("bonding_curve_pda"), info.get("pumpswap_pool_pda")))
    for n in info.get("notes") or []:
        lines.append("• Note: %s" % n)
    if info.get("partial"):
        lines.append("• Partial result: some data couldn't be read.")
    lines += ["• Checked: %s" % info.get("checked_at"), "", NFA]
    return "\n".join(lines)

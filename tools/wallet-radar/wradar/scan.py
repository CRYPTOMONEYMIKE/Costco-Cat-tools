"""Live lookups (port of wallet-radar web lib/solanaScan.ts, lib/evmScan.ts and lib/scan.ts).

Fixes vs the web app:
- Token-2022 mint details are loaded from the endpoint that answered the Token-2022 account query (the web app used
  the SPL endpoint, which may be a different, failing RPC).
- If there are more than 80 Token-2022 mints, the result says the permanent-delegate check covered the first 80.
- If some mint accounts come back unparsed, the result is marked partial instead of silently "ok".
- GoPlus answers with code != 1 are classified (4029 = rate limit) instead of always "upstream".
"""
import time

from .evm_parse import findings_from_evm_approvals, parse_goplus_approvals
from .net import (SOLANA_RPCS, LookupError_, classify_lookup_error, goplus_get, rpc_post)
from .score import apply_score, chain_label_for
from .secret_guard import guard_wallet_input
from .solana_parse import (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, findings_from_solana_accounts, parse_mint_account,
                           parse_token_accounts)

T22_MINT_CAP = 80


class ScanTransport:
    """Default network transport. Tests pass a fake with the same two methods."""

    def rpc(self, endpoint, method, params):
        return rpc_post(endpoint, method, params)

    def goplus(self, chain_id, address):
        return goplus_get(chain_id, address)


def _try_endpoints(endpoints, worker):
    last = None
    for endpoint in endpoints:
        try:
            return worker(endpoint), endpoint
        except Exception as e:  # noqa: BLE001 - classified below
            last = e
    status, message = classify_lookup_error(last if last is not None else LookupError_("no endpoint"))
    err = LookupError_(message, status)
    raise err


def _load_program_accounts(transport, endpoints, owner, program_id):
    def worker(rpc):
        result = transport.rpc(rpc, "getTokenAccountsByOwner", [owner, {"programId": program_id},
                                                                 {"encoding": "jsonParsed"}])
        return parse_token_accounts(result, owner)
    return _try_endpoints(endpoints, worker)


def _load_mints(transport, endpoint, mints):
    out = {}
    for i in range(0, len(mints), 100):
        chunk = mints[i:i + 100]
        result = transport.rpc(endpoint, "getMultipleAccounts", [chunk, {"encoding": "jsonParsed"}])
        values = result.get("value") if isinstance(result, dict) and isinstance(result.get("value"), list) else []
        for index, mint in enumerate(chunk):
            parsed = parse_mint_account(mint, values[index] if index < len(values) else None)
            if parsed:
                out[mint] = parsed
    return out


def scan_solana_wallet(address, transport=None, endpoints=None, deadline_s=60):
    transport = transport or ScanTransport()
    endpoints = list(endpoints or SOLANA_RPCS)
    started = time.monotonic()
    try:
        spl, spl_endpoint = _load_program_accounts(transport, endpoints, address, SPL_TOKEN_PROGRAM)
        t22, t22_endpoint, t22_warning = [], spl_endpoint, None
        try:
            order = [spl_endpoint] + [e for e in endpoints if e != spl_endpoint]
            t22, t22_endpoint = _load_program_accounts(transport, order, address, TOKEN_2022_PROGRAM)
        except Exception:  # noqa: BLE001
            t22_warning = "Token-2022 accounts could not be loaded from the public RPC. SPL token checks still ran."

        accounts = list(spl) + list(t22)
        all_t22_mints = list(dict.fromkeys(a["mint"] for a in t22))
        t22_mints = all_t22_mints[:T22_MINT_CAP]
        mints, mint_warning, cap_note = {}, None, None
        if len(all_t22_mints) > T22_MINT_CAP:
            cap_note = ("This wallet holds %d different Token-2022 tokens; permanent-delegate checks covered the first "
                        "%d." % (len(all_t22_mints), T22_MINT_CAP))
        if t22_mints:
            last_err = None
            for ep in [t22_endpoint] + [e for e in endpoints if e != t22_endpoint]:
                if time.monotonic() - started > deadline_s:
                    break
                try:
                    mints = _load_mints(transport, ep, t22_mints)
                    last_err = None
                    break
                except Exception as e:  # noqa: BLE001
                    last_err = e
            if last_err is not None:
                mint_warning = ("Token-2022 mint details could not be loaded, so permanent-delegate checks may be "
                                "incomplete.")
            elif len(mints) < len(t22_mints):
                mint_warning = ("Details for %d of %d Token-2022 mints could not be read, so permanent-delegate checks "
                                "may be incomplete." % (len(t22_mints) - len(mints), len(t22_mints)))

        parsed = findings_from_solana_accounts(address, accounts, mints)
        notes = list(parsed["notes"])
        for n in (t22_warning, mint_warning, cap_note):
            if n:
                notes.append(n)
        partial = bool(t22_warning or mint_warning or cap_note)
        result = apply_score({
            "address": address,
            "chainKind": "solana",
            "chainLabel": "Solana",
            "emptyReclaimableCount": parsed["emptyReclaimableCount"],
            "findings": parsed["findings"],
            "notes": notes,
            "source": "live",
            "provider": spl_endpoint,
            "status": "partial" if partial else "ok",
            "statusMessage": "Live Solana lookup finished with a partial result." if partial
            else "Live Solana lookup finished.",
            "tokenAccountCount": len(accounts),
        })
        return {"ok": True, "result": result}
    except LookupError_ as e:
        return {"ok": False, "status": e.status or "network",
                "message": str(e) or "Public Solana RPC lookup failed. Try again in a moment."}
    except Exception as e:  # noqa: BLE001
        status, message = classify_lookup_error(e)
        return {"ok": False, "status": status, "message": message}


def scan_evm_wallet(address, chain_id, transport=None):
    transport = transport or ScanTransport()
    try:
        try:
            payload = transport.goplus(chain_id, address)
        except LookupError_ as e:
            status, message = classify_lookup_error(e, e.http_status)
            return {"ok": False, "status": status, "message": message}
        if not isinstance(payload, dict):
            return {"ok": False, "status": "upstream", "message": "GoPlus approval lookup did not succeed."}
        code = payload.get("code")
        if code != 1:
            msg = payload.get("message") if isinstance(payload.get("message"), str) else ""
            if code == 4029 or "too many" in msg.lower() or "rate" in msg.lower():
                return {"ok": False, "status": "rate_limit",
                        "message": "The public lookup service is rate-limiting requests. Wait a moment and try again."}
            return {"ok": False, "status": "upstream",
                    "message": ("GoPlus approval lookup did not succeed: %s" % msg[:120]) if msg
                    else "GoPlus approval lookup did not succeed."}
        approvals = parse_goplus_approvals(payload)
        findings = findings_from_evm_approvals(approvals)
        notes = []
        if len(approvals) == 0:
            notes.append("No token approvals were reported for this public address on the selected chain.")
        elif len(findings) == 0:
            notes.append("Approvals were found, but none looked unlimited or flagged as risky.")
        result = apply_score({
            "address": address,
            "chainKind": "evm",
            "chainLabel": chain_label_for("evm", chain_id),
            "chainId": chain_id,
            "emptyReclaimableCount": 0,
            "findings": findings,
            "notes": notes,
            "source": "live",
            "provider": "GoPlus Approval Security API",
            "status": "ok",
            "statusMessage": "Live EVM approval lookup finished.",
            "approvalCount": len(approvals),
        })
        return {"ok": True, "result": result}
    except Exception as e:  # noqa: BLE001
        status, message = classify_lookup_error(e)
        return {"ok": False, "status": status, "message": message}


def scan_public_wallet(raw, transport=None):
    """Guard first (no network for secrets / invalid input), then scan."""
    g = guard_wallet_input(raw)
    if not g["ok"]:
        return {"ok": False, "status": "invalid", "message": g["message"], "kind": g["kind"]}
    if g["kind"] == "solana":
        return scan_solana_wallet(g["address"], transport=transport)
    return scan_evm_wallet(g["address"], g["chainId"], transport=transport)

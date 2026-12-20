"""Phase 12B #6 — EIP-7702 Sweeper / Delegation Check (/sweeper <0xWallet>).

Strictly read-only. Calls eth_getCode on Ethereum, Base, BSC and Arbitrum through
free public RPCs (per-call timeouts, bounded fallback RPCs), detects the EIP-7702
delegation designator 0xef0100 + 20-byte delegate, and asks the free GoPlus
Address Security API whether each delegate is flagged. Zero API keys.
"""

import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from . import net
from .safety import (
    CHAINS, CHAIN_ORDER, NFA_LINE, SECRET_WARNING, now_pt_str, parse_wallet_input,
    safe_addr, short,
)

GOPLUS_HOST = "api.gopluslabs.io"
RPC_TIMEOUT = 6.0
GOPLUS_TIMEOUT = 8.0
CHAIN_BUDGET_SEC = 16.0  # hard wall-clock cap per chain across all fallback RPCs

DESIGNATOR_RE = re.compile(r"^0xef0100([0-9a-f]{40})$", re.IGNORECASE)

# Well-known EIP-7702 delegate implementations (informational label only).
KNOWN_DELEGATES = {
    "0x5A7FC11397E9A8AD41BF10BF13F22B0A63F96F6D".lower(): "MetaMask EIP-7702 Delegator (StatelessDeleGator)",
}

GOPLUS_FLAG_LABELS = {
    "phishing_activities": "phishing activity",
    "stealing_attack": "stealing attacks",
    "honeypot_related_address": "linked to honeypots",
    "blacklist_doubt": "suspected on a blacklist",
    "cybercrime": "cybercrime",
    "money_laundering": "money laundering",
    "financial_crime": "financial crime",
    "blackmail_activities": "blackmail activity",
    "darkweb_transactions": "dark-web transactions",
    "sanctioned": "sanctioned",
    "fake_kyc": "fake KYC",
    "malicious_mining_activities": "malicious mining",
    "fake_token": "fake tokens",
    "mixer": "mixer use",
    "gas_abuse": "gas abuse",
}


@dataclass
class ChainCode:
    chain_id: str
    status: str  # ok | error
    kind: str = ""  # eoa | delegated | delegated_odd | contract
    delegate: str | None = None
    code_bytes: int = 0
    error: str | None = None
    rpc_used: str | None = None
    attempts: int = 0


@dataclass
class DelegateInfo:
    address: str
    chains: list = field(default_factory=list)
    goplus_status: str = "skipped"  # ok | error | skipped
    flags: list = field(default_factory=list)
    is_contract: bool | None = None
    label: str | None = None
    error: str | None = None


def _allowed_rpc_hosts(chain_id):
    return {urllib.parse.urlsplit(u).hostname for u in CHAINS[chain_id]["rpcs"]}


def classify_code(code):
    """Return (kind, delegate, code_bytes). Raises ValueError on malformed code."""
    if not isinstance(code, str) or not code.lower().startswith("0x"):
        raise ValueError("bad code")
    h = code[2:].lower()
    if not re.fullmatch(r"[0-9a-f]*", h) or len(h) % 2:
        raise ValueError("bad code hex")
    n = len(h) // 2
    if n == 0:
        return "eoa", None, 0
    if h.startswith("ef0100"):
        m = DESIGNATOR_RE.match(code)
        if m:
            return "delegated", safe_addr("0x" + m.group(1)), 23
        return "delegated_odd", None, n
    return "contract", None, n


def fetch_chain_code(chain_id, wallet, rpc_call=None, timeout=RPC_TIMEOUT, budget=CHAIN_BUDGET_SEC):
    rpc_call = rpc_call or net.rpc_call
    res = ChainCode(chain_id=chain_id, status="error")
    start = time.monotonic()
    errors = []
    for url in CHAINS[chain_id]["rpcs"]:
        left = budget - (time.monotonic() - start)
        if left <= 0.5:
            errors.append("time budget used up")
            break
        res.attempts += 1
        try:
            code = rpc_call(url, "eth_getCode", [wallet, "latest"], timeout=min(timeout, left),
                            allowed_hosts=_allowed_rpc_hosts(chain_id))
            kind, delegate, n = classify_code(code)
            res.status, res.kind, res.delegate, res.code_bytes = "ok", kind, delegate, n
            res.rpc_used = urllib.parse.urlsplit(url).hostname
            res.error = None
            return res
        except net.HttpError as e:
            errors.append(e.kind)
        except ValueError:
            errors.append("bad_response")
        except Exception:
            errors.append("network")
    res.error = ", ".join(dict.fromkeys(errors)) or "no response"
    return res


def fetch_delegate_info(delegate, chain_id, fetch=None, timeout=GOPLUS_TIMEOUT):
    fetch = fetch or net.fetch
    info = DelegateInfo(address=delegate, label=KNOWN_DELEGATES.get(delegate.lower()))
    url = f"https://{GOPLUS_HOST}/api/v1/address_security/{delegate.lower()}?chain_id={chain_id}"
    try:
        data = fetch(url, None, timeout=timeout, allowed_hosts={GOPLUS_HOST})
    except net.HttpError as e:
        info.goplus_status, info.error = "error", e.kind
        return info
    except Exception:
        info.goplus_status, info.error = "error", "network"
        return info
    if not isinstance(data, dict):
        info.goplus_status, info.error = "error", "bad_json"
        return info
    code = str(data.get("code"))
    result = data.get("result")
    if code in ("4029", "429"):
        info.goplus_status, info.error = "error", "rate_limited"
        return info
    if code not in ("1", "2") or not isinstance(result, dict):
        info.goplus_status, info.error = "error", "api_error"
        return info
    info.goplus_status = "ok" if code == "1" else "partial"
    for k, label in GOPLUS_FLAG_LABELS.items():
        if str(result.get(k, "0")) == "1":
            info.flags.append(label)
    try:
        if int(result.get("number_of_malicious_contracts_created") or 0) > 0:
            info.flags.append("created malicious contracts")
    except (TypeError, ValueError):
        pass
    if "contract_address" in result:
        info.is_contract = str(result.get("contract_address")) == "1"
    return info


def check_sweeper(raw, rpc_call=None, fetch=None):
    """Run the delegation check. Returns a result dict (never contains secret input)."""
    p = parse_wallet_input(raw, allow_chain=False)
    if p["status"] != "ok":
        return {"status": p["status"], "reason": p.get("reason"), "notes": []}
    wallet = p["wallet"]
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(fetch_chain_code, c, wallet, rpc_call) for c in CHAIN_ORDER]
        chains = []
        for c, f in zip(CHAIN_ORDER, futs):
            try:
                chains.append(f.result(timeout=CHAIN_BUDGET_SEC + 5))
            except Exception:
                chains.append(ChainCode(chain_id=c, status="error", error="timeout"))

    delegates = {}
    for cc in chains:
        if cc.status == "ok" and cc.kind == "delegated" and cc.delegate:
            delegates.setdefault(cc.delegate, []).append(cc.chain_id)
    dinfos = {}
    if delegates:
        with ThreadPoolExecutor(max_workers=4) as ex:
            items = list(delegates.items())
            futs = [ex.submit(fetch_delegate_info, d, cids[0], fetch) for d, cids in items]
            for (d, cids), f in zip(items, futs):
                try:
                    info = f.result(timeout=GOPLUS_TIMEOUT + 5)
                except Exception:
                    info = DelegateInfo(address=d, goplus_status="error", error="timeout")
                info.chains = cids
                dinfos[d] = info
    return {"status": "ok", "wallet": wallet, "notes": p.get("notes", []), "chains": chains,
            "delegates": dinfos, "checked_at": now_pt_str()}


# ------------------------------------------------------------------ rendering
SWEEPER_USAGE = (
    "🧹 EIP-7702 Sweeper / Delegation Check 🔎\n\n"
    "Paste a PUBLIC EVM wallet address to see if it has been handed over to another contract "
    "(an EIP-7702 delegation) on Ethereum, Base, BSC or Arbitrum. 🕵️\n\n"
    "👉 How to use it:\n"
    "• /sweeper 0xYourPublicWallet\n\n"
    "🔒 Read-only — NEVER paste a seed phrase or private key.\n\n" + NFA_LINE
)

SOLANA_HINT = ("🟣 That looks like a Solana address. /sweeper and /approvals are for EVM wallets "
               "(Ethereum, Base, BSC, Arbitrum) that start with 0x. For Solana wallets try /wallet or /drain. 🔎✅")


def input_error_reply(status, reason=None, cmd="/sweeper"):
    if status == "secret":
        return SECRET_WARNING
    if status == "solana":
        return SOLANA_HINT
    if status == "empty":
        return SWEEPER_USAGE if cmd == "/sweeper" else None
    if status == "too_long":
        return "✋ That message is too long. Send just the command and one public 0x wallet address. 🔎"
    if status == "bad_chain":
        return ("❓ I don't know that chain. Use one of: eth, base, bsc, arbitrum — or leave it off to check all four. 🧭\n"
                "👉 Example: /approvals 0xYourPublicWallet base")
    why = f" ({reason})" if reason else ""
    return (f"❓ That doesn't look like an EVM wallet address{why}. 🤔\n"
            f"👉 Try: {cmd} 0x followed by 40 letters/numbers, e.g. /sweeper 0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045\n"
            "🔒 Only ever paste a PUBLIC address — never a seed phrase or private key.")


def _chain_line(cc, dinfos):
    name = CHAINS[cc.chain_id]["name"]
    if cc.status != "ok":
        return f"• {name}: ⚪ COULDN'T CHECK ({cc.error}) — not counted as clean"
    if cc.kind == "eoa":
        return f"• {name}: ✅ no code (normal wallet, no delegation)"
    if cc.kind == "delegated":
        info = dinfos.get(cc.delegate)
        tag = ""
        if info and info.flags:
            tag = " 🚩 FLAGGED by GoPlus"
        elif info and info.goplus_status in ("ok", "partial") and not info.flags:
            tag = " ❔ not flagged by GoPlus (unknown ≠ safe)"
        else:
            tag = " ⚪ GoPlus lookup unavailable"
        return f"• {name}: 🚨 DELEGATED → {cc.delegate}{tag}"
    if cc.kind == "delegated_odd":
        return f"• {name}: ⚠️ code starts with the 7702 marker 0xef0100 but has an odd length ({cc.code_bytes} bytes) — check by hand"
    return f"• {name}: 📄 smart-contract code ({cc.code_bytes} bytes), not a 7702 delegation"


def render_sweeper(res):
    st = res.get("status")
    if st != "ok":
        return input_error_reply(st, res.get("reason"), "/sweeper")
    wallet = res["wallet"]
    chains = res["chains"]
    dinfos = res["delegates"]
    ok = [c for c in chains if c.status == "ok"]
    failed = [c for c in chains if c.status != "ok"]
    delegated = [c for c in ok if c.kind in ("delegated", "delegated_odd")]
    contracts = [c for c in ok if c.kind == "contract"]
    flagged = [d for d in dinfos.values() if d.flags]
    lines = []

    if delegated:
        names = ", ".join(CHAINS[c.chain_id]["name"] for c in delegated)
        if flagged:
            lines.append(f"🚩 DANGER: this wallet is DELEGATED on {names}, and the contract it points to is FLAGGED by GoPlus! 🚨")
        else:
            lines.append(f"⚠️ HEADS UP: this wallet is DELEGATED to another contract on {names}. 🔎")
        lines += [
            "",
            "🧒 Simple version:",
            "• Someone (maybe you, maybe a trick) signed a special permission that lets another contract run code AS your wallet. 🎭",
            "• If that contract is a \"sweeper\", a bot can grab coins the moment they land in your wallet. 🧹💸",
            "• So please DON'T send more ETH, BNB or gas money into this wallet just to \"test\" it. 🚫",
            "",
            "✅ Safe next steps (read-only, you do them yourself):",
            "1. Open your wallet app and look for the delegation / smart-account setting. Rabby, MetaMask and Ambire can show and remove (revoke) an EIP-7702 delegation. 🦊",
            "2. If you did NOT set this up yourself, treat the wallet as compromised: move any assets that are still safe to a brand-new wallet. 🏃",
            "3. If a sweeper keeps grabbing funds, look up a trusted recovery guide (for example the BuidlGuidl EIP-7702 recovery guide) — and NEVER trust anyone who DMs you offering paid recovery. 🙅",
            "4. Check your token approvals too with /approvals " + wallet + " 🔐",
        ]
    elif not ok:
        lines.append("⚪ COULDN'T CHECK: none of the 4 chains answered right now, so I can't say anything about this wallet yet. Try again in a few minutes. 🔁")
    elif failed:
        lines.append(f"🟡 PARTIAL: no EIP-7702 delegation found on the {len(ok)} chain(s) that answered, but "
                     f"{len(failed)} chain(s) couldn't be checked — so this is NOT a clean result. 🔁")
    else:
        lines.append("✅ No EIP-7702 delegation detected on Ethereum, Base, BSC or Arbitrum. 🎉")
    if not delegated and ok:
        lines += ["", "ℹ️ This check only looks for EIP-7702 delegations. It does NOT check classic token/NFT approvals — "
                  "run /approvals " + wallet + " for those. 🔐"]
    if contracts and not delegated:
        lines.append("📄 Note: on " + ", ".join(CHAINS[c.chain_id]["name"] for c in contracts)
                     + " this address holds smart-contract code (it may be a contract or smart wallet, not a plain wallet).")

    lines += ["", f"👛 Wallet: {wallet}"] + list(res.get("notes") or [])
    lines += ["", "🔬 Technical details:"]
    lines += [_chain_line(c, dinfos) for c in chains]
    for d, info in dinfos.items():
        on = ", ".join(CHAINS[c]["name"] for c in info.chains)
        lines.append(f"• Delegate {d} (on {on})")
        if info.label:
            lines.append(f"   ↳ known implementation: {info.label}")
        if info.goplus_status in ("ok", "partial"):
            if info.flags:
                lines.append("   ↳ GoPlus address security flags: " + ", ".join(info.flags))
            else:
                lines.append("   ↳ GoPlus address security: no malicious flags listed (this does not prove it is safe)")
            if info.is_contract is False:
                lines.append("   ↳ GoPlus says this delegate is not a contract on that chain — unusual, check by hand")
            if info.goplus_status == "partial":
                lines.append("   ↳ GoPlus returned partial data")
        else:
            lines.append(f"   ↳ GoPlus lookup unavailable ({info.error}) — delegate reputation unknown")
        lines.append(f"   ↳ explorer: {CHAINS[info.chains[0]]['explorer']}{d}")
    lines += ["", "ℹ️ EIP-7702 lets a normal wallet temporarily act like a smart contract by pointing to a delegate contract. "
              "Drainers trick people into signing a delegation to a sweeper contract. Each chain stores its own delegation, "
              "which is why all four are checked.",
              f"🕒 Checked {res.get('checked_at', now_pt_str())} (PT)", "", NFA_LINE]
    return "\n".join(lines)


def sweeper_reply(raw, rpc_call=None, fetch=None):
    return render_sweeper(check_sweeper(raw, rpc_call=rpc_call, fetch=fetch))

"""Phase 12B #7 — EVM Token & NFT Approval Viewer (/approvals <0xWallet> [chain]).

Strictly read-only, never connects a wallet. Uses the free GoPlus Approval Security
v2 APIs (no key):
  token_approval_security   (ERC-20)
  nft721_approval_security  (ERC-721)
  nft1155_approval_security (ERC-1155)
across Ethereum (1), Base (8453), BSC (56), Arbitrum (42161), or one requested chain.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from . import net
from .safety import (
    CHAINS, CHAIN_ORDER, NFA_LINE, format_ts_pt, now_pt_str, parse_wallet_input,
    safe_addr, sanitize_untrusted_text, short,
)
from .sweeper import GOPLUS_HOST, input_error_reply

GOPLUS_TIMEOUT = 12.0
ENDPOINTS = {
    "erc20": "token_approval_security",
    "erc721": "nft721_approval_security",
    "erc1155": "nft1155_approval_security",
}
KIND_LABEL = {"erc20": "ERC-20 token", "erc721": "ERC-721 NFT", "erc1155": "ERC-1155 NFT"}
MAX_LISTED = 25
UINT_MAX = (1 << 256) - 1
# Treat allowances at/above 2^255 (half of uint256 max) as effectively unlimited.
UNLIMITED_THRESHOLD = 1 << 255


@dataclass
class Approval:
    chain_id: str
    kind: str
    asset_address: str
    asset_label: str
    spender: str
    amount: str
    unlimited: bool
    approved_for_all: bool
    token_id: str | None
    spender_name: str | None
    spender_tag: str | None
    spender_is_contract: bool | None
    spender_verified: bool | None
    malicious: bool
    reasons: list = field(default_factory=list)
    unknown: bool = False
    asset_malicious: bool = False
    approved_time: int | None = None

    @property
    def risky(self):
        return self.malicious or (self.unlimited and self.unknown) or (self.approved_for_all and self.unknown)


@dataclass
class EndpointResult:
    chain_id: str
    kind: str
    status: str  # ok | partial | unsupported | error
    approvals: list = field(default_factory=list)
    error: str | None = None


def _truthy(v):
    return str(v).strip() in ("1", "true", "True")


def is_unlimited(amount, decimals=None):
    s = str(amount if amount is not None else "").strip()
    if not s:
        return False
    if s.lower() in ("unlimited", "infinite", "max", "infinity"):
        return True
    try:
        if s.lower().startswith("0x"):
            raw = int(s, 16)
            return raw >= UNLIMITED_THRESHOLD
        d = Decimal(s)
    except (InvalidOperation, ValueError):
        return False
    if not d.is_finite():
        return True
    try:
        dec = int(decimals) if decimals is not None else 18
    except (TypeError, ValueError):
        dec = 18
    dec = min(max(dec, 0), 36)
    # GoPlus returns human-readable amounts; compare raw units against 2^255.
    return d * (Decimal(10) ** dec) >= UNLIMITED_THRESHOLD or d >= Decimal(10) ** 30


def _spender_flags(ai):
    reasons = []
    malicious = False
    mb = ai.get("malicious_behavior")
    if isinstance(mb, list) and mb:
        malicious = True
        reasons.append("GoPlus lists malicious behaviour: " + ", ".join(
            sanitize_untrusted_text(str(x).replace("_", " "), 40) for x in mb[:3]))
    if _truthy(ai.get("doubt_list")):
        malicious = True
        reasons.append("GoPlus marks it doubtful / high risk")
    is_contract = None
    if ai.get("is_contract") is not None:
        is_contract = _truthy(ai.get("is_contract"))
        if not is_contract:
            malicious = True
            reasons.append("spender is a normal wallet address, not a contract (common in drainer approvals)")
    verified = None
    if ai.get("is_open_source") is not None:
        verified = _truthy(ai.get("is_open_source"))
    trusted = _truthy(ai.get("trust_list"))
    name = ai.get("contract_name")
    tag = ai.get("tag")
    unknown = (not malicious) and (not trusted) and (verified is False or (not name and not tag))
    return malicious, reasons, unknown, is_contract, verified, name, tag


def parse_approval_result(chain_id, kind, result):
    out = []
    if not isinstance(result, list):
        return out
    for item in result[:2000]:
        if not isinstance(item, dict):
            continue
        if kind == "erc20":
            asset = safe_addr(item.get("token_address"))
            label = sanitize_untrusted_text(item.get("token_symbol") or item.get("token_name"), 16)
        else:
            asset = safe_addr(item.get("nft_address"))
            label = sanitize_untrusted_text(item.get("nft_name") or item.get("nft_symbol"), 24)
        if not asset:
            continue
        asset_mal = _truthy(item.get("malicious_address"))
        alist = item.get("approved_list")
        if not isinstance(alist, list):
            continue
        for a in alist[:200]:
            if not isinstance(a, dict):
                continue
            spender = safe_addr(a.get("approved_contract"))
            if not spender:
                continue
            ai = a.get("address_info") if isinstance(a.get("address_info"), dict) else {}
            mal, reasons, unknown, is_c, ver, name, tag = _spender_flags(ai)
            if kind == "erc20":
                amount = str(a.get("approved_amount") if a.get("approved_amount") is not None else "?")
                unlimited = is_unlimited(amount, item.get("decimals"))
                for_all = False
                token_id = None
            else:
                for_all = kind == "erc1155" or _truthy(a.get("approved_for_all"))
                token_id = a.get("approved_token_id")
                token_id = re.sub(r"[^0-9]", "", str(token_id))[:40] if token_id not in (None, "") else None
                unlimited = for_all
                amount = "ALL NFTs in collection" if for_all else (f"NFT #{token_id}" if token_id else "single NFT")
            try:
                t = int(a.get("approved_time")) if a.get("approved_time") else None
            except (TypeError, ValueError):
                t = None
            out.append(Approval(
                chain_id=chain_id, kind=kind, asset_address=asset, asset_label=label, spender=spender,
                amount=sanitize_untrusted_text(amount, 32), unlimited=unlimited, approved_for_all=for_all,
                token_id=token_id,
                spender_name=sanitize_untrusted_text(name, 28) if name else None,
                spender_tag=sanitize_untrusted_text(tag, 20) if tag else None,
                spender_is_contract=is_c, spender_verified=ver, malicious=mal, reasons=reasons,
                unknown=unknown, asset_malicious=asset_mal, approved_time=t))
    return out


def fetch_endpoint(chain_id, kind, wallet, fetch=None, timeout=GOPLUS_TIMEOUT):
    fetch = fetch or net.fetch
    er = EndpointResult(chain_id=chain_id, kind=kind, status="error")
    url = f"https://{GOPLUS_HOST}/api/v2/{ENDPOINTS[kind]}/{chain_id}?addresses={wallet.lower()}"
    data = None
    for attempt in range(2):  # one bounded retry on timeout/network/rate-limit
        try:
            data = fetch(url, None, timeout=timeout, allowed_hosts={GOPLUS_HOST})
            break
        except net.HttpError as e:
            er.error = e.kind
            if e.kind == "http_error" and e.status == 404:
                er.status, er.error = "unsupported", "endpoint not found"
                return er
            if e.kind not in ("timeout", "network", "rate_limited"):
                return er
        except Exception:
            er.error = "network"
    if data is None:
        return er
    if not isinstance(data, dict):
        er.error = "bad_json"
        return er
    code = str(data.get("code"))
    if code in ("4029", "429"):
        er.error = "rate_limited"
        return er
    if code in ("2018", "2020", "2022"):
        er.status, er.error = "unsupported", "not supported by GoPlus for this chain"
        return er
    result = data.get("result")
    if code == "2" and isinstance(result, list):
        er.status = "partial"
        er.approvals = parse_approval_result(chain_id, kind, result)
        er.error = "GoPlus returned partial data"
        return er
    if code != "1" or not isinstance(result, list):
        if code == "2029":
            er.error = "GoPlus has no data for this wallet on this chain (code 2029)"
        else:
            er.error = f"api_error (code {code[:6]})" if code else "api_error"
        return er
    er.status = "ok"
    er.approvals = parse_approval_result(chain_id, kind, result)
    return er


def check_approvals(raw, fetch=None):
    p = parse_wallet_input(raw, allow_chain=True)
    if p["status"] != "ok":
        return {"status": p["status"], "reason": p.get("reason"), "wallet": p.get("wallet"), "notes": []}
    wallet = p["wallet"]
    chains = CHAIN_ORDER if p["chain"] == "all" else [p["chain"]]
    jobs = [(c, k) for c in chains for k in ENDPOINTS]
    results = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch_endpoint, c, k, wallet, fetch) for c, k in jobs]
        for (c, k), f in zip(jobs, futs):
            try:
                results.append(f.result(timeout=GOPLUS_TIMEOUT * 2 + 6))
            except Exception:
                results.append(EndpointResult(chain_id=c, kind=k, status="error", error="timeout"))
    return {"status": "ok", "wallet": wallet, "chains": chains, "notes": p.get("notes", []),
            "results": results, "checked_at": now_pt_str()}


APPROVALS_USAGE = (
    "🔐 EVM Token & NFT Approval Viewer 🔎\n\n"
    "Paste a PUBLIC EVM wallet to list the open token and NFT approvals (permissions you gave apps to move your stuff) "
    "on Ethereum, Base, BSC and Arbitrum, and see which ones are unlimited or risky. 🕵️\n\n"
    "👉 How to use it:\n"
    "• /approvals 0xYourPublicWallet\n"
    "• /approvals 0xYourPublicWallet base   (or eth, bsc, arbitrum)\n\n"
    "🔒 Read-only — this never connects your wallet. NEVER paste a seed phrase or private key.\n\n" + NFA_LINE
)


def _fmt_amount(a):
    if a.unlimited and a.kind == "erc20":
        return "UNLIMITED"
    return a.amount


def render_approvals(res):
    st = res.get("status")
    if st != "ok":
        if st == "empty":
            return APPROVALS_USAGE
        return input_error_reply(st, res.get("reason"), "/approvals")
    wallet = res["wallet"]
    results = res["results"]
    approvals = [a for r in results for a in r.approvals]
    approvals.sort(key=lambda a: (not a.malicious, not a.risky, not a.unlimited, not a.unknown))
    total = len(approvals)
    unlimited = [a for a in approvals if a.unlimited]
    malicious = [a for a in approvals if a.malicious]
    unknown = [a for a in approvals if a.unknown]
    risky = [a for a in approvals if a.risky]

    problems = [r for r in results if r.status in ("error", "partial")]
    unsupported = [r for r in results if r.status == "unsupported"]
    answered = [r for r in results if r.status in ("ok", "partial")]
    incomplete = bool(problems or unsupported)

    lines = []
    if not answered:
        lines.append("⚪ COULDN'T CHECK: GoPlus didn't answer for any requested chain right now, so I can't say anything about approvals yet. Try again in a few minutes. 🔁")
    elif total == 0 and not incomplete:
        lines.append("✅ No open token or NFT approvals found on the checked chain(s). 🎉")
    elif total == 0:
        lines.append("🟡 PARTIAL: no open approvals found in the data that came back, but some checks didn't fully complete — so this is NOT a clean result. 🔁")
    else:
        icon = "🚩" if malicious else ("⚠️" if risky or unlimited else "🔎")
        lines.append(f"{icon} Found {total} open approval(s): {len(unlimited)} unlimited/for-all, "
                     f"{len(malicious)} with a flagged spender, {len(unknown)} with an unknown/unverified spender."
                     + (" ⚠️ Some checks were incomplete." if incomplete else ""))
        lines += [
            "",
            "🧒 Simple version:",
            "• An approval is a permission you once gave an app to move your tokens or NFTs. 📝",
            "• An UNLIMITED approval lets that app take ALL of that token, any time. ♾️",
            "• If you don't use an app anymore, that permission is an open door. 🚪",
        ]
    if answered and total:
        lines += [
            "",
            "✅ What to do:",
            "1. Go to revoke.cash yourself (type it in, don't click links from strangers) and connect your own wallet there. 🔗",
            "2. Revoke the 🚩 flagged and unlimited approvals you don't need. Each revoke is a small transaction that costs gas. ⛽",
            "3. NEVER use a \"revoke\" link sent by DM — fake revoke pages are a common trap. 🙅",
        ]
        for c in res["chains"]:
            lines.append(f"   • {CHAINS[c]['name']}: {CHAINS[c]['revoke'].format(addr=wallet)}")

    lines += ["", f"👛 Wallet: {wallet}"] + list(res.get("notes") or [])
    lines += ["", "🔬 Technical details (per chain / type):"]
    for r in results:
        cn = CHAINS[r.chain_id]["name"]
        kl = KIND_LABEL[r.kind]
        if r.status == "ok":
            lines.append(f"• {cn} {kl}: {len(r.approvals)} open approval(s)")
        elif r.status == "partial":
            lines.append(f"• {cn} {kl}: 🟡 partial data — {len(r.approvals)} found, more may exist")
        elif r.status == "unsupported":
            lines.append(f"• {cn} {kl}: ⚪ not available from GoPlus ({r.error}) — not counted as clean")
        else:
            lines.append(f"• {cn} {kl}: ⚪ COULDN'T CHECK ({r.error}) — not counted as clean")

    if approvals:
        lines += ["", "📋 Approvals (riskiest first):"]
        for i, a in enumerate(approvals[:MAX_LISTED], 1):
            flags = []
            if a.malicious:
                flags.append("🚩 flagged spender")
            if a.unlimited:
                flags.append("♾️ unlimited" if a.kind == "erc20" else "♾️ approved for ALL")
            if a.unknown:
                flags.append("❔ unknown/unverified spender")
            if a.asset_malicious and a.kind == "erc20":
                flags.append("⚠️ token itself flagged")
            who = a.spender_name or a.spender_tag or "unnamed"
            if a.spender_tag and a.spender_name:
                who = f"{a.spender_name} / {a.spender_tag}"
            lines.append(f"{i}. [{CHAINS[a.chain_id]['name']} · {a.kind.upper()}] {a.asset_label} → spender {short(a.spender, 4)} ({who}) · {_fmt_amount(a)}"
                         + (" · " + ", ".join(flags) if flags else ""))
            for why in a.reasons[:3]:
                lines.append(f"     ↳ {why}")
            if a.approved_time:
                lines.append(f"     ↳ last approved {format_ts_pt(a.approved_time)} · asset {short(a.asset_address, 4)}")
        if len(approvals) > MAX_LISTED:
            lines.append(f"… and {len(approvals) - MAX_LISTED} more (see revoke.cash for the full list).")

    lines += ["", "ℹ️ Data: GoPlus Approval Security (free, no key). GoPlus may lag behind the chain or miss very new approvals.",
              f"🕒 Checked {res.get('checked_at', now_pt_str())} (PT)", "", NFA_LINE]
    return "\n".join(lines)


def approvals_reply(raw, fetch=None):
    return render_approvals(check_approvals(raw, fetch=fetch))

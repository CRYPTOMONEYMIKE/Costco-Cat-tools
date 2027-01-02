"""GoPlus approval parsing and findings (port of wallet-radar web lib/evmParse.ts).

Telegram hardening: third-party token symbols / names / spender names are cleaned before display.
"""
from .score import is_unlimited_amount
from .solana_parse import clean_label


def _as_record(value):
    return value if isinstance(value, dict) else None


def _js_string(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (list, dict)):
        return ""
    return str(value)


def _as_flag(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool) and value == 1) or value == "1" or value is True


def parse_goplus_approvals(payload):
    root = _as_record(payload)
    result = root.get("result") if root and isinstance(root.get("result"), list) else []
    approvals = []
    for token in result:
        token_rec = _as_record(token)
        if not token_rec:
            continue
        lst = token_rec.get("approved_list") if isinstance(token_rec.get("approved_list"), list) else []
        for item in lst:
            approval = _as_record(item)
            if not approval:
                continue
            info = _as_record(approval.get("address_info"))
            behaviors = []
            if info and isinstance(info.get("malicious_behavior"), list):
                behaviors += [_js_string(x) if not isinstance(x, (dict, list)) else "[object Object]"
                              for x in info["malicious_behavior"]]
            if isinstance(token_rec.get("malicious_behavior"), list):
                behaviors += [_js_string(x) if not isinstance(x, (dict, list)) else "[object Object]"
                              for x in token_rec["malicious_behavior"]]
            approvals.append({
                "tokenAddress": _js_string(token_rec.get("token_address")),
                "tokenSymbol": _js_string(token_rec.get("token_symbol")) or "token",
                "tokenName": _js_string(token_rec.get("token_name")) or "Unknown token",
                "spender": _js_string(approval.get("approved_contract")),
                "spenderName": (_js_string(info.get("contract_name")) if info else "")
                or (_js_string(info.get("tag")) if info else "") or "Unknown spender",
                "amount": _js_string(approval.get("approved_amount")),
                "maliciousSpender": (info is not None and _as_flag(info.get("doubt_list"))) or len(behaviors) > 0,
                "maliciousToken": _as_flag(token_rec.get("malicious_address")),
                "doubtList": info is not None and _as_flag(info.get("doubt_list")),
                "trustList": info is not None and _as_flag(info.get("trust_list")),
                "behaviors": behaviors,
            })
    return approvals


def findings_from_evm_approvals(approvals):
    findings = []
    for approval in approvals:
        unlimited = is_unlimited_amount(approval["amount"])
        risky = unlimited or approval["maliciousSpender"] or approval["maliciousToken"] or not approval["trustList"]
        if not risky and not unlimited:
            continue
        symbol = clean_label(approval["tokenSymbol"]) or "tokens"
        if unlimited and (approval["maliciousSpender"] or len(approval["behaviors"]) > 0):
            plain = ("This contract is allowed to spend unlimited %s from your wallet, and public risk data flags the "
                     "spender as dangerous. Revoke it if you did not mean to give that permission." % symbol)
        elif unlimited:
            plain = ("This contract is allowed to spend unlimited %s from your wallet. Unlimited approvals are a "
                     "favorite trick of drainers." % symbol)
        elif approval["maliciousSpender"] or len(approval["behaviors"]) > 0:
            plain = ("This spender can still move %s %s from your wallet, and public risk data flags it as dangerous."
                     % (clean_label(approval["amount"], 40) or "some", symbol))
        else:
            plain = ("This contract is allowed to spend %s %s from your wallet. If you no longer use that app, revoke "
                     "the leftover approval." % (clean_label(approval["amount"], 40) or "some", symbol))
        findings.append({
            "id": "evm-%s-%s" % (approval["tokenAddress"], approval["spender"]),
            "severity": "danger" if (unlimited or approval["maliciousSpender"] or approval["maliciousToken"]) else "caution",
            "title": ("Unlimited %s approval" % symbol) if unlimited else ("%s approval still open" % symbol),
            "plainEnglish": plain,
            "receipts": [
                {"label": "Token", "value": "%s (%s)" % (clean_label(approval["tokenName"], 40) or "Unknown token", symbol)},
                {"label": "Token address", "value": approval["tokenAddress"]},
                {"label": "Spender", "value": approval["spender"]},
                {"label": "Spender name", "value": clean_label(approval["spenderName"], 40) or "Unknown spender"},
                {"label": "Allowance", "value": ("Unlimited (%s)" % approval["amount"]) if unlimited else approval["amount"]},
                {"label": "Risk flags", "value": clean_label(", ".join(approval["behaviors"]), 120)
                    or ("doubt_list" if approval["doubtList"] else "none reported")},
            ],
        })
    return findings

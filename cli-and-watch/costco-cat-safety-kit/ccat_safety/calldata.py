"""Offline EVM calldata decoder: flags approvals, permits, transferFrom and hidden multicall contents."""
import re

SELECTORS = {
    "095ea7b3": "approve(address,uint256)",
    "a22cb465": "setApprovalForAll(address,bool)",
    "d505accf": "permit(address,address,uint256,uint256,uint8,bytes32,bytes32)",
    "23b872dd": "transferFrom(address,address,uint256)",
    "ac9650d8": "multicall(bytes[])",
    "5ae401dc": "multicall(uint256,bytes[])",
    "1f0464d1": "multicall(bytes32,bytes[])",
    "39509351": "increaseAllowance(address,uint256)",
    "a9059cbb": "transfer(address,uint256)",
    "42842e0e": "safeTransferFrom(address,address,uint256)",
    "b88d4fde": "safeTransferFrom(address,address,uint256,bytes)",
    "f242432a": "safeTransferFrom(address,address,uint256,uint256,bytes)",
    "2b67b570": "permit(address,address,uint256,uint256,bytes)  [ERC-4494 NFT]",
    "30adf81f": "permit (Permit2, single)",
    "2a2d80d1": "permit (Permit2, batch)",
    "36c78516": "transferFrom (Permit2)",
    "0a211a70": "transferFrom (Permit2, batch)",
    "87517c45": "approve (Permit2)",
    "d0e30db0": "deposit()  [wrap ETH]",
    "3593564c": "execute (Uniswap Universal Router)",
}
MULTICALL = {"ac9650d8", "5ae401dc", "1f0464d1"}
PERMIT_LIKE = {"30adf81f", "2a2d80d1", "87517c45", "36c78516", "0a211a70", "2b67b570"}
UNLIMITED_MIN = 1 << 255
MAX_HEX_CHARS = 400_000
MAX_DEPTH = 4


class CalldataError(ValueError):
    pass


def normalize(text):
    t = re.sub(r"\s+", "", str(text or ""))
    if t.lower().startswith("0x"):
        t = t[2:]
    if not t:
        raise CalldataError("No calldata given.")
    if not re.fullmatch(r"[0-9a-fA-F]+", t):
        raise CalldataError("Calldata must be hex (0-9, a-f), optionally starting with 0x.")
    if len(t) % 2:
        raise CalldataError("Calldata has an odd number of hex characters, so it is incomplete or damaged.")
    if len(t) > MAX_HEX_CHARS:
        raise CalldataError("Calldata is too long to check safely.")
    if len(t) == 40:
        raise CalldataError("That is 20 bytes long: it looks like a wallet address, not transaction calldata. Use 'address' instead.")
    if len(t) < 8:
        raise CalldataError("Calldata is shorter than a 4-byte function selector.")
    return t.lower()


def _word(data, i, base=8):
    w = data[base + i * 64: base + (i + 1) * 64]
    return w


def _int(w):
    try:
        return int(w or "0", 16)
    except ValueError:
        return 0


def _addr(w):
    return "0x" + (w[-40:] if len(w) >= 40 else w.rjust(40, "0"))


def _unlimited(w):
    return _int(w) >= UNLIMITED_MIN


def _amount(w):
    v = _int(w)
    if v >= UNLIMITED_MIN:
        return "UNLIMITED" + (" (max uint256)" if v == (1 << 256) - 1 else "")
    return str(v) + " (raw units)"


def _need(data, words, out, name):
    if len(data) < 8 + 64 * words:
        out["warn"].append("%s: the arguments are cut short (incomplete calldata)." % name)
        out["incomplete"] = True
        _bump(out, "caution")
        return False
    return True


def _bump(out, level):
    order = {"ok": 0, "info": 0, "caution": 1, "danger": 2}
    if order[level] > order[out["level"]]:
        out["level"] = level


def _multicall_items(data, sel):
    base = 8
    idx = 0 if sel == "ac9650d8" else 1
    off = _int(_word(data, idx)) * 2
    arr = base + off
    n = _int(data[arr:arr + 64])
    if n > 10_000:
        raise ValueError("unreasonable array length")
    heads = arr + 64
    items = []
    for i in range(min(n, 50)):
        o = _int(data[heads + i * 64: heads + i * 64 + 64]) * 2
        lp = heads + o
        ln = _int(data[lp: lp + 64]) * 2
        if ln < 0 or lp + 64 + ln > len(data):
            raise ValueError("truncated item")
        items.append(data[lp + 64: lp + 64 + ln])
    return n, items


def _decode(data, depth, out, label=""):
    sel = data[:8]
    name = SELECTORS.get(sel) or "unknown function"
    call = {"selector": "0x" + sel, "function": name, "depth": depth, "args": {}}
    out["calls"].append(call)
    pre = ("inside multicall: " if depth else "")

    if sel in ("095ea7b3", "39509351"):
        fname = "approve" if sel == "095ea7b3" else "increaseAllowance"
        if not _need(data, 2, out, fname):
            return
        spender, amt = _addr(_word(data, 0)), _word(data, 1)
        call["args"] = {"spender": spender, "amount": _amount(amt), "unlimited": _unlimited(amt)}
        if _unlimited(amt):
            out["flags"].append(pre + "%s gives %s UNLIMITED permission to spend this token. If that address is a thief, "
                                     "they can take all of it, even later." % (fname, spender))
            _bump(out, "danger")
        elif _int(amt) == 0 and sel == "095ea7b3":
            out["notes"].append(pre + "approve sets the allowance for %s to 0 (this is how you revoke)." % spender)
        else:
            out["warn"].append(pre + "%s lets %s spend up to %s of this token." % (fname, spender, _amount(amt)))
            _bump(out, "caution")
    elif sel == "a22cb465":
        if not _need(data, 2, out, "setApprovalForAll"):
            return
        op, approved = _addr(_word(data, 0)), _int(_word(data, 1)) != 0
        call["args"] = {"operator": op, "approved": approved}
        if approved:
            out["flags"].append(pre + "setApprovalForAll gives %s permission to move ALL of your NFTs in this collection. "
                                     "This is the #1 NFT drainer trick." % op)
            _bump(out, "danger")
        else:
            out["notes"].append(pre + "setApprovalForAll turns OFF permission for %s (this is how you revoke)." % op)
    elif sel == "d505accf":
        if not _need(data, 4, out, "permit"):
            return
        owner, spender, val = _addr(_word(data, 0)), _addr(_word(data, 1)), _word(data, 2)
        call["args"] = {"owner": owner, "spender": spender, "value": _amount(val), "deadline": _int(_word(data, 3))}
        out["flags"].append(pre + "permit is a signed permission that lets %s spend %s of %s's tokens%s. Fake sites use "
                                 "permit signatures to drain wallets." % (
                                     spender, "an UNLIMITED amount" if _unlimited(val) else "up to " + _amount(val), owner,
                                     "" ))
        _bump(out, "danger")
    elif sel in ("23b872dd", "42842e0e", "b88d4fde"):
        if not _need(data, 3, out, name):
            return
        frm, to = _addr(_word(data, 0)), _addr(_word(data, 1))
        call["args"] = {"from": frm, "to": to, "id_or_amount": str(_int(_word(data, 2)))}
        out["warn"].append(pre + "%s moves tokens/NFTs FROM %s TO %s. Only a contract you already approved can do this."
                           % (name.split("(")[0], frm, to))
        _bump(out, "caution")
    elif sel == "f242432a":
        if not _need(data, 4, out, name):
            return
        frm, to = _addr(_word(data, 0)), _addr(_word(data, 1))
        call["args"] = {"from": frm, "to": to, "id": str(_int(_word(data, 2))), "amount": str(_int(_word(data, 3)))}
        out["warn"].append(pre + "safeTransferFrom moves NFTs FROM %s TO %s." % (frm, to))
        _bump(out, "caution")
    elif sel in MULTICALL:
        call["args"] = {}
        try:
            n, items = _multicall_items(data, sel)
        except Exception:
            out["warn"].append(pre + "multicall: the bundle could not be fully read (incomplete or unusual encoding).")
            out["incomplete"] = True
            _bump(out, "caution")
            return
        call["args"] = {"inner_calls": n}
        out["warn"].append(pre + "multicall bundles %d action(s) into one transaction. Thieves hide a bad approve inside a "
                                 "bundle, so check every inner call." % n)
        _bump(out, "caution")
        if n > len(items):
            out["notes"].append("Only the first %d inner calls are shown." % len(items))
            out["incomplete"] = True
        if depth + 1 > MAX_DEPTH:
            out["incomplete"] = True
            out["notes"].append("Bundle nesting is too deep; inner calls beyond depth %d were not decoded." % MAX_DEPTH)
            return
        for c in items:
            if len(c) >= 8:
                _decode(c, depth + 1, out)
            else:
                out["incomplete"] = True
    elif sel in PERMIT_LIKE:
        out["flags"].append(pre + "%s: a signature/permission that lets someone else move your tokens or NFTs. Only "
                                 "continue if you fully trust the site." % name)
        _bump(out, "danger")
    elif sel == "a9059cbb":
        if _need(data, 2, out, "transfer"):
            to = _addr(_word(data, 0))
            call["args"] = {"to": to, "amount": _amount(_word(data, 1))}
            out["notes"].append(pre + "transfer sends %s of this token to %s. Check the receiver and amount." % (
                _amount(_word(data, 1)), to))
    elif sel in SELECTORS:
        out["notes"].append(pre + "%s: a normal-looking action. Still check the site and amounts before signing." % name)
    else:
        out["warn"].append(pre + "Unknown function 0x%s. This tool cannot tell what it does, so do not sign unless you "
                                 "trust the site and understand it." % sel)
        _bump(out, "caution")


def decode_calldata(text):
    data = normalize(text)
    out = {"level": "ok", "calls": [], "flags": [], "warn": [], "notes": [], "incomplete": False,
           "bytes": len(data) // 2}
    _decode(data, 0, out)
    if len(data) > 8 and (len(data) - 8) % 64:
        out["notes"].append("The argument data is not a whole number of 32-byte words (unusual, or packed data).")
    return out

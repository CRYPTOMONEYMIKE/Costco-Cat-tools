"""On-chain SNS (.sol / .sns) name resolution for sol-name-check.

Follows the resolution rules of @bonfida/spl-name-service 4.0.1 (resolveSns):
  1. If the domain is tokenized (name-tokenizer NFT record tag 2 = active), the current NFT holder is the owner.
  2. Else a SOL record V2 that is fresh (staleness id == registry owner) and self-signed (RoA id == content) redirects.
  3. Else a legacy SOL record V1 with a valid ed25519 signature by the registry owner redirects.
  4. Else the registry owner. An off-curve owner is a program address (PDA), reported as such.
If a branch cannot be checked (RPC failure, malformed record), the result says "could not fully resolve"
instead of guessing the registry owner.
"""
import base64
import hashlib
import re

from . import keys
from . import rpc as RPC

NAME_PROGRAM = keys.b58decode("namesLPneVptA9Z5rqUDD9tMTWEJwofgaYwp8cawRkX")
ROOT = keys.b58decode("58PwtjSDuFHuUkYjH9BYnnQKHfwo9reZhC2zMJv9JPkx")
TOKENIZER = keys.b58decode("nftD3vbNkNqfj2Sd3HZwbpw4BxxKWr4AjGb9X38JeZk")
RECORDS_CENTRAL = keys.b58decode("2pMnqHvei2N5oDcVGCRdZx48gqti199wr5CsyTTafsbo")
REVERSE_CLASS = keys.b58decode("33m47vH6Eav6jr5Ry86XjhRft2jRBLDnDgPSHoquXi2Z")
NAME_OFFERS = keys.b58decode("85iDfUvr3HJyLM2zcq5BXSiDvUWfw6cSE1FfNBo8Ap29")
SPL_LEGACY_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SPL_2022_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
HASH_PREFIX = b"SPL Name Service"
HEADER_LEN = 96
TAG_ACTIVE = 2

LABEL_RE = re.compile(r"^[a-z0-9_\-\U00000080-\U0010FFFF]{1,64}$")


def hashed_name(name):
    return hashlib.sha256(HASH_PREFIX + name.encode("utf-8")).digest()


def name_account_key(hashed, cls=None, parent=None):
    return keys.find_program_address([hashed, cls or bytes(32), parent or bytes(32)], NAME_PROGRAM)[0]


def domain_key(domain):
    """domain: TLD-trimmed, e.g. 'bonfida' or 'sub.bonfida'. Returns (key, parent, is_sub)."""
    parts = domain.split(".")
    if len(parts) == 1:
        return name_account_key(hashed_name(domain), None, ROOT), ROOT, False
    if len(parts) == 2:
        parent = name_account_key(hashed_name(parts[1]), None, ROOT)
        return name_account_key(hashed_name("\0" + parts[0]), None, parent), parent, True
    raise ValueError("too many dots")


def record_v1_key(domain):
    k, _, is_sub = domain_key(domain)
    if is_sub:
        return name_account_key(hashed_name("\x01SOL"), None, k)
    return name_account_key(hashed_name("\x01SOL"), None, k)


def record_v2_key(domain):
    k, _, _ = domain_key(domain)
    return name_account_key(hashed_name("\x02SOL"), RECORDS_CENTRAL, k)


def nft_record_key(domain_k):
    return keys.find_program_address([b"nft_record", domain_k], TOKENIZER)[0]


def domain_mint(domain_k):
    return keys.find_program_address([b"tokenized_name", domain_k], TOKENIZER)[0]


def reverse_key(domain_k, parent=None):
    return name_account_key(hashed_name(keys.b58encode(domain_k)), REVERSE_CLASS, parent)


def primary_key(wallet):
    return keys.find_program_address([b"favourite_domain", keys.b58decode(wallet)], NAME_OFFERS)[0]


def parse_input(text):
    """Classify user input. Returns dict(kind=..., ...) with kind in name | wallet | invalid."""
    raw = (text or "").strip()
    raw = raw.strip("'\"`<> ")
    if not raw:
        return {"kind": "invalid", "reason": "empty", "input": ""}
    if len(raw) > 200:
        return {"kind": "invalid", "reason": "too_long", "input": raw[:60]}
    low = raw.lower()
    # strip URL-ish prefixes people sometimes paste
    low = re.sub(r"^(https?://)?(www\.)?", "", low)
    low = low.rstrip("/")
    if keys.is_pubkey(raw):
        return {"kind": "wallet", "wallet": raw, "input": raw}
    tld = None
    for t in (".sol", ".sns"):
        if low.endswith(t):
            tld = t
            low = low[: -len(t)]
            break
    if not low or "." in low and len(low.split(".")) > 2:
        return {"kind": "invalid", "reason": "bad_name", "input": raw[:60]}
    labels = low.split(".")
    for lab in labels:
        if not lab or len(lab.encode("utf-8")) > 64 or any(c.isspace() for c in lab) or "/" in lab or "@" in lab:
            return {"kind": "invalid", "reason": "bad_name", "input": raw[:60]}
    if any(ord(c) < 0x20 for c in low):
        return {"kind": "invalid", "reason": "bad_name", "input": raw[:60]}
    return {"kind": "name", "domain": low, "tld": tld or ".sol", "had_tld": bool(tld), "input": raw,
            "is_sub": len(labels) == 2}


def _data(acct):
    if not acct:
        return None
    d = acct.get("data")
    if isinstance(d, list) and d:
        try:
            return base64.b64decode(d[0])
        except (ValueError, TypeError):
            return None
    return None


def _verify_ed25519(pubkey_bytes, signature, message):
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError:
        return None
    try:
        Ed25519PublicKey.from_public_bytes(pubkey_bytes).verify(signature, message)
        return True
    except (InvalidSignature, ValueError):
        return False


def _vlen(v):
    if v == 0:
        return 0
    if v == 2:
        return 20
    if v in (1, 3):
        return 32
    return None


def decode_record_v2(data):
    """Return dict(staleness_validation, roa_validation, staleness_id, roa_id, content) or None if malformed."""
    if data is None or len(data) < HEADER_LEN + 8:
        return None
    sv = int.from_bytes(data[96:98], "little")
    rv = int.from_bytes(data[98:100], "little")
    clen = int.from_bytes(data[100:104], "little")
    body = data[104:]
    sl, rl = _vlen(sv), _vlen(rv)
    if sl is None or rl is None or len(body) < sl + rl:
        return None
    content = body[sl + rl:]
    if clen and len(content) < clen:
        return None
    if clen:
        content = content[:clen]
    return {"staleness_validation": sv, "roa_validation": rv, "staleness_id": body[:sl],
            "roa_id": body[sl:sl + rl], "content": content}


def _nft_holder(domain_k, notes):
    """Current holder of a tokenized domain's NFT. Returns base58 owner or None."""
    mint = keys.b58encode(domain_mint(domain_k))
    largest = RPC.get_token_largest_accounts(mint)
    cands = [a.get("address") for a in largest if str(a.get("amount", "0")) == "1" and a.get("address")]
    if not cands:
        return None
    accts = RPC.get_multiple_accounts(cands[:3])
    for acct in accts:
        d = _data(acct)
        if acct and acct.get("owner") in (SPL_LEGACY_ID, SPL_2022_ID) and d and len(d) >= 72:
            if int.from_bytes(d[64:72], "little") == 1:
                return keys.b58encode(d[32:64])
    return None


def resolve_many(domains, accounts_fn=None):
    """Resolve TLD-trimmed domains. Returns list of result dicts (same order).

    Result keys: domain, registered, status (resolved | not_registered | unresolved | error),
    address (pay-to), via (registry | nft | sol_record_v2 | sol_record_v1), registry_owner,
    tokenized, off_curve, notes.
    """
    accounts_fn = accounts_fn or RPC.get_multiple_accounts
    domains = list(domains)
    plan = []
    all_keys = []
    for d in domains:
        k, parent, is_sub = domain_key(d)
        ks = [k, nft_record_key(k), record_v1_key(d), record_v2_key(d)]
        plan.append((d, k, parent, is_sub, len(all_keys)))
        all_keys.extend(keys.b58encode(x) for x in ks)
    vals = accounts_fn(all_keys) if all_keys else []
    out = []
    for d, k, parent, is_sub, off in plan:
        reg_a, nft_a, v1_a, v2_a = vals[off:off + 4]
        res = {"domain": d, "domain_key": keys.b58encode(k), "registered": False, "status": "not_registered",
               "address": None, "via": None, "registry_owner": None, "tokenized": False,
               "off_curve": False, "is_sub": is_sub, "notes": []}
        reg = _data(reg_a)
        if not reg_a or reg is None or len(reg) < HEADER_LEN or reg_a.get("owner") != keys.b58encode(NAME_PROGRAM):
            out.append(res)
            continue
        res["registered"] = True
        owner = reg[32:64]
        res["registry_owner"] = keys.b58encode(owner)
        res["parent_ok"] = reg[0:32] == parent
        # 1. tokenized?
        nft = _data(nft_a)
        if nft_a and nft and len(nft) >= 1 and nft_a.get("owner") == keys.b58encode(TOKENIZER) and nft[0] == TAG_ACTIVE:
            res["tokenized"] = True
            try:
                holder = _nft_holder(k, res["notes"])
            except RPC.RpcError as e:
                holder = None
                res["notes"].append("NFT holder lookup failed: %s" % e)
            if holder:
                res.update(status="resolved", address=holder, via="nft")
            else:
                res.update(status="unresolved")
                res["notes"].append("This name is an NFT (tokenized) and the current NFT holder could not be found.")
            out.append(_finish(res))
            continue
        # 2. SOL record V2
        v2 = _data(v2_a)
        if v2_a and v2:
            rec = decode_record_v2(v2)
            if rec is None:
                res.update(status="unresolved")
                res["notes"].append("The SOL record (V2) on this name is malformed.")
                out.append(_finish(res))
                continue
            if rec["roa_validation"] != 1 or rec["staleness_validation"] != 1:
                res.update(status="unresolved")
                res["notes"].append("The SOL record (V2) on this name uses an unexpected validation type.")
                out.append(_finish(res))
                continue
            if len(rec["content"]) != 32:
                res.update(status="unresolved")
                res["notes"].append("The SOL record (V2) on this name is malformed.")
                out.append(_finish(res))
                continue
            if rec["staleness_id"] == owner:
                if rec["roa_id"] == rec["content"]:
                    res.update(status="resolved", address=keys.b58encode(rec["content"]), via="sol_record_v2")
                    out.append(_finish(res))
                    continue
                res.update(status="unresolved")
                res["notes"].append("The SOL record (V2) on this name is not correctly signed.")
                out.append(_finish(res))
                continue
            res["notes"].append("An old SOL record (V2) from a previous owner is ignored.")
        # 3. SOL record V1
        v1 = _data(v1_a)
        if v1_a and v1 and len(v1) >= HEADER_LEN + 96:
            target = v1[HEADER_LEN:HEADER_LEN + 32]
            sig = v1[HEADER_LEN + 32:HEADER_LEN + 96]
            msg = (target + record_v1_key(d)).hex().encode()
            ok = _verify_ed25519(owner, sig, msg)
            if ok is True:
                res.update(status="resolved", address=keys.b58encode(target), via="sol_record_v1")
                out.append(_finish(res))
                continue
            if ok is None:
                res.update(status="unresolved")
                res["notes"].append("Could not verify the legacy SOL record signature on this system.")
                out.append(_finish(res))
                continue
            res["notes"].append("A legacy SOL record with an invalid signature is ignored.")
        # 4. registry owner
        res.update(status="resolved", address=res["registry_owner"], via="registry")
        out.append(_finish(res))
    return out


def _finish(res):
    if res.get("address"):
        res["off_curve"] = not keys.on_curve(keys.b58decode(res["address"]))
    return res


def resolve(domain):
    return resolve_many([domain])[0]


def _reverse_name(data):
    if not data or len(data) < HEADER_LEN + 4:
        return None
    body = data[HEADER_LEN:]
    n = int.from_bytes(body[:4], "little")
    if n <= 0 or n > 200 or len(body) < 4 + n:
        return None
    try:
        return body[4:4 + n].decode("utf-8")
    except UnicodeDecodeError:
        return None


def reverse_wallet(wallet, accounts_fn=None):
    """Primary .sol name of a wallet. Returns dict(wallet, primary, stale, status)."""
    accounts_fn = accounts_fn or RPC.get_multiple_accounts
    res = {"wallet": wallet, "primary": None, "stale": False, "status": "no_primary", "notes": []}
    pk = keys.b58encode(primary_key(wallet))
    acc = accounts_fn([pk])[0]
    d = _data(acc)
    if not acc or not d or len(d) < 33 or acc.get("owner") != keys.b58encode(NAME_OFFERS):
        return res
    name_k = d[1:33]
    reg_a = accounts_fn([keys.b58encode(name_k)])[0]
    reg = _data(reg_a)
    if not reg_a or not reg or len(reg) < HEADER_LEN:
        res["status"] = "unresolved"
        res["notes"].append("The primary-name account points to a name that no longer exists.")
        return res
    parent = reg[0:32]
    is_sub = parent != ROOT
    rk = reverse_key(name_k, parent if is_sub else None)
    rv = accounts_fn([keys.b58encode(rk)])[0]
    name = _reverse_name(_data(rv))
    if name is None:
        res["status"] = "unresolved"
        res["notes"].append("Could not read the name behind this wallet's primary-name setting.")
        return res
    name = name.lstrip("\0")
    if is_sub:
        prv = accounts_fn([keys.b58encode(reverse_key(parent))])[0]
        pname = _reverse_name(_data(prv))
        if not pname:
            res["status"] = "unresolved"
            res["notes"].append("Could not read the parent name of this wallet's primary subdomain.")
            return res
        name = name + "." + pname
    # stale if the wallet no longer owns the name
    owner = keys.b58encode(reg[32:64])
    nft_a = accounts_fn([keys.b58encode(nft_record_key(name_k))])[0]
    nft = _data(nft_a)
    if nft_a and nft and nft_a.get("owner") == keys.b58encode(TOKENIZER) and nft[0] == TAG_ACTIVE:
        try:
            holder = _nft_holder(name_k, res["notes"])
            res["stale"] = holder != wallet
        except RPC.RpcError:
            res["notes"].append("Could not check who holds this name's NFT right now.")
    else:
        res["stale"] = owner != wallet
    res.update(primary=name, status="ok", name_key=keys.b58encode(name_k))
    return res

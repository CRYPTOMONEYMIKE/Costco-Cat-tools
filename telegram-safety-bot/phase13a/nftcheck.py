"""Phase 13A: /nftcheck — Solana Spam / Drainer NFT & cNFT Link/Metadata Checker.

Accepts either:
  * A public Solana wallet address (scans NFTs + cNFTs when Helius DAS is available,
    with graceful fallback to free public Solana RPC + on-chain Metaplex Metadata PDA decoding
    + SSRF-guarded off-chain metadata JSON inspection)
  * A single Solana NFT mint address (or Solscan/SolanaFM/MagicEden/Tensor URL containing one)

Every link/domain found in NFT names, symbols, URIs, descriptions, external_url, or attributes is:
  1. Defanged (hxxps://example[.]com/...) so it can never be clicked in Telegram
  2. Checked against Costco Cat's hardened lookalike_v2 engine (blocklist + confusable skeleton + brand rules)
  3. Scored with spam/drainer lure rules (claim vouchers, fake airdrops, URL-in-name, unverified cNFT lures)

Read-only. Never connects a wallet. Never fabricates data. Never gives a green badge on partial coverage.
"""

import importlib
import os
import re
import sys
import urllib.parse

from .metaplex import parse_metaplex_metadata
from .rpc import RpcError, SolanaNftRpcClient, normalize_metadata_uri
from .safety import (
    NFA_LINE,
    SECRET_WARNING,
    TOKEN_PROGRAM_2022,
    TOKEN_PROGRAM_CLASSIC,
    defang_url,
    derive_metadata_pda,
    is_valid_solana_address,
    looks_like_secret,
    mask_banned_words,
    now_pt_str,
    sanitize_display_text,
    short_addr,
)

MAX_WALLET_NFTS = 25
MAX_META_FETCHES = 12
MAX_FLAGGED_SHOWN = 6

BENIGN_STORAGE_HOSTS = frozenset({
    "arweave.net",
    "ipfs.io",
    "cloudflare-ipfs.com",
    "nftstorage.link",
    "w3s.link",
    "dweb.link",
    "gateway.pinata.cloud",
    "mypinata.cloud",
    "shdw-drive.genesysgo.net",
    "gateway.irys.xyz",
    "uploader.irys.xyz",
    "ar-io.net",
    "metaplex.com",
    "cdn.helius-rpc.com",
})

SUSPICIOUS_TLDS = frozenset({
    "xyz", "top", "click", "cfd", "vip", "gift", "claim", "fan", "shop",
    "win", "live", "club", "icu", "buzz", "monster", "quest", "sbs", "mom",
    "lol", "rest", "cyou", "bond", "bar", "pro", "site", "online", "fun",
    "pw", "cc", "tk", "ml", "ga", "cf", "gq", "work", "cash", "money", "drop",
})

_HIGH_LURE_RE = re.compile(
    r"(?i)\b("
    r"claim\s+(?:now|your|reward|airdrop|voucher|usdc|usdt|sol|jup|bonk|tokens?|prize|bonus)"
    r"|redeem\s+(?:now|your|voucher|reward|at|on|here)"
    r"|connect\s+(?:your\s+)?wallet"
    r"|verify\s+(?:your\s+)?wallet"
    r"|swap\s+(?:voucher|ticket|pass)\s+(?:at|on|for)"
    r"|airdrop\s+(?:voucher|ticket|pass|claim|reward|drop)"
    r"|mystery\s+box\s+(?:claim|voucher|reward)"
    r"|you\s+(?:won|have\s+been\s+selected|are\s+eligible)"
    r"|limited\s+time\s+claim"
    r"|visit\s+[a-z0-9\-]+\.[a-z]{2,}"
    r")\b"
)

_MED_LURE_RE = re.compile(
    r"(?i)\b("
    r"voucher|airdrop|claim|redeem|reward|bonus|prize|eligible|gift\s*box|mystery\s*box|"
    r"free\s*mint|mint\s*pass|lucky\s*draw|giveaway|raffle|whitelist\s*pass|staking\s*pass"
    r")\b"
)

_AMOUNT_BAIT_RE = re.compile(
    r"(?i)(?:\$\s*\d[\d,]*(?:\.\d+)?|\b\d[\d,]*(?:\.\d+)?\s*(?:usdc|usdt|sol|jup|bonk|eth|btc|wsol|pyth|jto)\b)"
)

_URL_RE = re.compile(
    r"(?i)\b(?:https?://|hxxps?://|www\.)[^\s<>\"'\]\)]+"
)

_BARE_DOMAIN_RE = re.compile(
    r"(?i)(?<![@\w/.-])\b([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9-]{1,63})*\."
    r"(?:com|io|xyz|fun|fan|top|net|org|app|gg|me|co|site|online|vip|click|cfd|claim|gift|ai|sol|link|pro|info|biz|live|club|shop|win|finance|exchange|trade|network|money|cash|drop|mint|dev|pages|workers|vercel|netlify|icu|sbs|quest|cc|pw|to|fi|wtf|lol))\b"
    r"(?:/[^\s<>\"'\]\)]*)?"
)

_SOL_ADDR_RE = re.compile(r"\b([1-9A-HJ-NP-Za-km-z]{32,44})\b")
_EVM_ADDR_RE = re.compile(r"\b0x[0-9a-fA-F]{40}\b")

_LOOKALIKE_CACHE = {"tried": False, "mod": None}


def _load_lookalike():
    if _LOOKALIKE_CACHE["tried"]:
        return _LOOKALIKE_CACHE["mod"]
    _LOOKALIKE_CACHE["tried"] = True
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [
        os.environ.get("CCAT_LOOKALIKE_DIR"),
        os.path.dirname(here),
        "/workspace/telegram",
    ]
    for d in cands:
        if d and os.path.isfile(os.path.join(d, "lookalike_v2.py")) and d not in sys.path:
            sys.path.append(d)
    try:
        _LOOKALIKE_CACHE["mod"] = importlib.import_module("lookalike_v2")
    except Exception:
        _LOOKALIKE_CACHE["mod"] = None
    return _LOOKALIKE_CACHE["mod"]


def _extract_host(url):
    s = re.sub(r"(?i)^hxxp", "http", str(url or "").strip())
    if not re.match(r"(?i)^https?://", s):
        s = "https://" + s
    try:
        u = urllib.parse.urlsplit(s)
        return (u.hostname or "").lower().rstrip(".")
    except Exception:
        return ""


def _is_benign_storage_host(host):
    h = (host or "").lower().rstrip(".")
    if not h:
        return False
    if h in BENIGN_STORAGE_HOSTS:
        return True
    return any(h.endswith("." + b) for b in BENIGN_STORAGE_HOSTS)


def extract_urls_from_text(text):
    """Extract unique URLs and bare domains from untrusted NFT text fields."""
    if not text:
        return []
    s = str(text)
    found = []
    seen = set()

    def _add(raw):
        cleaned = raw.rstrip(".,;:!?)\"']}>")
        if not cleaned or len(cleaned) < 4:
            return
        host = _extract_host(cleaned)
        if not host or "." not in host:
            return
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            found.append(cleaned)

    for m in _URL_RE.finditer(s):
        _add(m.group(0))
    for m in _BARE_DOMAIN_RE.finditer(s):
        cand = m.group(0)
        if not any(cand.lower() in x.lower() for x in found):
            _add(cand)
    return found


def local_url_risk(url):
    """Local heuristic risk check for a URL/domain found in an NFT."""
    host = _extract_host(url)
    if not host:
        return {"level": "low", "note": "unparsed host", "source": "local"}
    if _is_benign_storage_host(host):
        return {"level": "storage", "note": "standard NFT storage host", "source": "local"}

    tld = host.rsplit(".", 1)[-1] if "." in host else ""
    low_url = str(url).lower()
    reasons = []
    level = "low"

    if re.search(r"(claim|airdrop|voucher|redeem|drainer|reward|bonus|usdc|jup-drop|sol-drop|connect|verify|mintpass|giftbox)", low_url):
        reasons.append("claim/voucher lure words in link")
        level = "high"

    if tld in SUSPICIOUS_TLDS:
        reasons.append(f"frequently abused .{tld} TLD")
        if level == "low":
            level = "medium"

    brand_hits = re.findall(
        r"(phantom|solflare|jupiter|jup|raydium|pumpfun|pump-fun|tensor|magiceden|magic-eden|solana|orca|meteora|bonk|backpack|hyperliquid|opensea|uniswap|coinbase|binance|ledger)",
        host,
    )
    if brand_hits:
        reasons.append(f"brand keyword '{brand_hits[0]}' on unverified domain")
        level = "high"

    if not reasons:
        return {"level": "medium", "note": "external link inside NFT metadata", "source": "local"}
    return {"level": level, "note": "; ".join(reasons), "source": "local"}


def default_url_checker(url):
    """Check a URL via lookalike_v2 (blocklist + confusable + brand rules) + local heuristics."""
    host = _extract_host(url)
    if _is_benign_storage_host(host):
        return {"level": "storage", "note": "standard NFT storage host", "source": "local"}

    clean = re.sub(r"(?i)^hxxp", "http", str(url or "").strip())
    mod = _load_lookalike()
    if mod is not None and hasattr(mod, "lookalike_v2"):
        try:
            r = mod.lookalike_v2(clean)
            if isinstance(r, dict) and not r.get("bad"):
                if r.get("official"):
                    return {"level": "official", "note": f"official {r.get('official')} domain", "source": "lookalike_v2"}
                if r.get("lookalike") or r.get("level") == "high" or r.get("blocklisted"):
                    flags = r.get("flags") or []
                    note = "; ".join(str(x) for x in flags[:2]) or f"look-alike of {r.get('brand') or 'a known brand'}"
                    return {"level": "high", "note": mask_banned_words(note), "source": "lookalike_v2"}
                loc = local_url_risk(url)
                loc["source"] = "lookalike_v2+local"
                return loc
        except Exception:
            pass
    return local_url_risk(url)


def inspect_nft_metadata(nft, url_checker=None):
    """Analyze a single NFT's on-chain + off-chain metadata for spam/drainer lures and links.

    nft dict keys (all optional except mint):
      mint, name, symbol, uri, description, external_url, attributes (list of dicts),
      compressed (bool), collection_verified (bool or None)

    Returns a structured assessment dict with risk ('high' | 'medium' | 'low'),
    score (0-100), reasons (list[str]), links (list[dict with defanged url & level]).
    """
    checker = url_checker or default_url_checker
    mint = str(nft.get("mint") or "")
    name = str(nft.get("name") or "")
    symbol = str(nft.get("symbol") or "")
    uri = str(nft.get("uri") or "")
    desc = str(nft.get("description") or "")
    ext_url = str(nft.get("external_url") or "")
    attrs = nft.get("attributes") or []
    compressed = bool(nft.get("compressed"))
    col_verified = nft.get("collection_verified")

    score = 0
    reasons = []
    links_out = []
    seen_hosts = set()

    # 1. URLs inside NFT name or symbol — strongest Solana spam NFT signal
    name_urls = extract_urls_from_text(name + " " + symbol)
    for u in name_urls:
        res = checker(u)
        if res.get("level") == "storage":
            continue
        defanged = defang_url(u)
        links_out.append({"url": defanged, "where": "name", "level": res.get("level", "medium"), "note": res.get("note", "")})
        seen_hosts.add(_extract_host(u))
        if res.get("level") == "high":
            score += 65
            reasons.append(f"High-risk link inside NFT name ({res.get('note')})")
        elif res.get("level") != "official":
            score += 45
            reasons.append("Website link embedded directly inside NFT name/symbol")

    # 2. external_url field
    if ext_url:
        ext_urls = extract_urls_from_text(ext_url) or [ext_url]
        for u in ext_urls[:2]:
            res = checker(u)
            if res.get("level") in ("storage", "official"):
                continue
            defanged = defang_url(u)
            h = _extract_host(u)
            if h not in seen_hosts:
                seen_hosts.add(h)
                links_out.append({"url": defanged, "where": "external_url", "level": res.get("level", "medium"), "note": res.get("note", "")})
            if res.get("level") == "high":
                score += 60
                reasons.append(f"High-risk external link ({res.get('note')})")
            elif res.get("level") == "medium" and col_verified is not True:
                score += 20
                reasons.append(f"Unverified NFT points to external link ({res.get('note')})")

    # 3. URLs inside description & attributes
    attr_text_parts = []
    if isinstance(attrs, list):
        for a in attrs[:20]:
            if isinstance(a, dict):
                attr_text_parts.append(f"{a.get('trait_type', '')}: {a.get('value', '')}")
            elif isinstance(a, str):
                attr_text_parts.append(a)
    body_text = " ".join([desc, " ".join(attr_text_parts)])
    for u in extract_urls_from_text(body_text)[:5]:
        res = checker(u)
        if res.get("level") in ("storage", "official"):
            continue
        h = _extract_host(u)
        if h not in seen_hosts:
            seen_hosts.add(h)
            links_out.append({"url": defang_url(u), "where": "description", "level": res.get("level", "medium"), "note": res.get("note", "")})
        if res.get("level") == "high":
            score += 60
            reasons.append(f"High-risk link in description ({res.get('note')})")
        else:
            score += 30
            reasons.append("External link in NFT description")

    # 4. Metadata URI host itself (if NOT a standard storage host and looks suspicious)
    if uri:
        norm_uri, norm_note = normalize_metadata_uri(uri)
        if norm_note == "insecure_http":
            score += 15
            reasons.append("Metadata URI uses insecure http://")
        uri_host = _extract_host(norm_uri or uri)
        if uri_host and not _is_benign_storage_host(uri_host):
            res = checker(norm_uri or uri)
            if res.get("level") == "high":
                score += 55
                reasons.append(f"High-risk metadata URI host ({res.get('note')})")
                if uri_host not in seen_hosts:
                    seen_hosts.add(uri_host)
                    links_out.append({"url": defang_url(uri), "where": "metadata_uri", "level": "high", "note": res.get("note", "")})

    # 5. Claim / voucher / airdrop bait text
    full_text = f"{name} {symbol} {body_text}"
    has_high_lure = bool(_HIGH_LURE_RE.search(full_text))
    has_med_lure = bool(_MED_LURE_RE.search(full_text))
    has_amount_bait = bool(_AMOUNT_BAIT_RE.search(full_text))

    if has_high_lure:
        score += 45
        reasons.append("Contains urgent claim/redeem/wallet-connect lure wording")
    elif has_med_lure and has_amount_bait:
        score += 40
        reasons.append("Combines reward/voucher wording with dollar or token amount bait")
    elif has_med_lure and (links_out or compressed or col_verified is False):
        score += 25
        reasons.append("Contains airdrop/voucher/claim wording")

    # 6. Unverified cNFT booster
    if compressed and col_verified is not True and (links_out or has_high_lure or has_med_lure):
        score += 15
        reasons.append("Unverified compressed NFT (cNFT) with lure signals")

    score = min(100, score)
    dedup_reasons = []
    for r in reasons:
        if r not in dedup_reasons:
            dedup_reasons.append(r)

    if score >= 55 or any(l.get("level") == "high" for l in links_out):
        risk = "high"
    elif score >= 25:
        risk = "medium"
    else:
        risk = "low"

    return {
        "mint": mint,
        "name": sanitize_display_text(name or "(Unnamed NFT)", max_len=64),
        "compressed": compressed,
        "collection_verified": col_verified,
        "risk": risk,
        "score": score,
        "reasons": [mask_banned_words(r) for r in dedup_reasons[:4]],
        "links": links_out[:4],
    }


def _extract_target_address(raw_text):
    """Extract a Solana address from raw command text or explorer URLs.

    Returns (address, kind_hint) where kind_hint is 'solana', 'evm', 'empty', or 'invalid'.
    """
    s = str(raw_text or "").strip()
    s = re.sub(r"^/nftcheck(?:@\w+)?\s*", "", s, flags=re.I).strip()
    if not s:
        return None, "empty"
    if _EVM_ADDR_RE.search(s):
        return _EVM_ADDR_RE.search(s).group(0), "evm"
    for m in _SOL_ADDR_RE.finditer(s):
        cand = m.group(1)
        if is_valid_solana_address(cand):
            return cand, "solana"
    return None, "invalid"


def _asset_from_das(item):
    """Normalize a Helius DAS asset object into our inspect_nft_metadata input shape."""
    if not isinstance(item, dict):
        return None
    content = item.get("content") or {}
    meta = content.get("metadata") or {}
    links = content.get("links") or {}
    compression = item.get("compression") or {}
    grouping = item.get("grouping") or []

    col_verified = None
    if isinstance(grouping, list):
        for g in grouping:
            if isinstance(g, dict) and g.get("group_key") == "collection":
                if "verified" in g:
                    col_verified = bool(g.get("verified"))
                else:
                    col_verified = True
                break

    return {
        "mint": str(item.get("id") or ""),
        "name": str(meta.get("name") or ""),
        "symbol": str(meta.get("symbol") or ""),
        "uri": str(content.get("json_uri") or ""),
        "description": str(meta.get("description") or ""),
        "external_url": str(links.get("external_url") or ""),
        "attributes": meta.get("attributes") if isinstance(meta.get("attributes"), list) else [],
        "compressed": bool(compression.get("compressed")),
        "collection_verified": col_verified,
    }


def _inspect_single_mint(mint, client, url_checker=None):
    """Inspect a single Solana NFT / cNFT mint."""
    partial_notes = []
    source = "Public Solana RPC"
    nft_obj = None

    if client.has_helius:
        try:
            das_res = client.das_get_asset(mint)
            if isinstance(das_res, dict) and das_res.get("id"):
                nft_obj = _asset_from_das(das_res)
                source = "Helius DAS (NFT + cNFT)"
        except RpcError as e:
            partial_notes.append(f"Helius DAS unavailable ({e.kind}); fell back to public RPC")

    if nft_obj is None:
        try:
            pda = derive_metadata_pda(mint)
            acc = client.get_multiple_accounts([pda])
            vals = (acc or {}).get("value") if isinstance(acc, dict) else None
            entry = vals[0] if isinstance(vals, list) and vals else None
            if entry and isinstance(entry, dict):
                data_field = entry.get("data")
                b64 = data_field[0] if isinstance(data_field, list) and data_field else None
                parsed = parse_metaplex_metadata(b64) if b64 else None
                if parsed:
                    nft_obj = {
                        "mint": mint,
                        "name": parsed.get("name", ""),
                        "symbol": parsed.get("symbol", ""),
                        "uri": parsed.get("uri", ""),
                        "description": "",
                        "external_url": "",
                        "attributes": [],
                        "compressed": False,
                        "collection_verified": parsed.get("collection_verified"),
                    }
        except RpcError as e:
            partial_notes.append(f"On-chain metadata lookup failed ({e.kind})")

    if nft_obj is None:
        return {
            "ok": False,
            "target": mint,
            "target_type": "mint",
            "source": source,
            "scanned": 0,
            "cnfts_checked": client.has_helius and source.startswith("Helius"),
            "meta_fetched": 0,
            "assessments": [],
            "partial_notes": partial_notes or ["No Metaplex NFT metadata account found for this mint"],
        }

    meta_fetched = 0
    if nft_obj.get("uri") and not (nft_obj.get("description") or nft_obj.get("external_url")):
        off, err = client.fetch_metadata_json(nft_obj["uri"])
        if off is not None:
            meta_fetched += 1
            nft_obj["name"] = nft_obj["name"] or str(off.get("name") or "")
            nft_obj["description"] = str(off.get("description") or "")
            nft_obj["external_url"] = str(off.get("external_url") or "")
            if isinstance(off.get("attributes"), list):
                nft_obj["attributes"] = off["attributes"]
        elif err:
            partial_notes.append(f"Off-chain metadata JSON not fetched ({err})")

    assessment = inspect_nft_metadata(nft_obj, url_checker=url_checker)
    return {
        "ok": True,
        "target": mint,
        "target_type": "mint",
        "source": source,
        "scanned": 1,
        "cnfts_checked": source.startswith("Helius"),
        "meta_fetched": meta_fetched,
        "assessments": [assessment],
        "partial_notes": partial_notes,
    }


def _inspect_wallet(wallet, client, url_checker=None):
    """Scan a public Solana wallet's NFTs (and cNFTs when Helius DAS is available)."""
    partial_notes = []
    nfts = []
    source = "Public Solana RPC"
    cnfts_checked = False
    total_found = 0

    if client.has_helius:
        try:
            das = client.das_get_assets_by_owner(wallet, limit=MAX_WALLET_NFTS)
            items = (das or {}).get("items") if isinstance(das, dict) else None
            if isinstance(items, list):
                source = "Helius DAS (SPL + Token-2022 + cNFTs)"
                cnfts_checked = True
                total_found = int(das.get("total") or len(items))
                for it in items[:MAX_WALLET_NFTS]:
                    norm = _asset_from_das(it)
                    if norm and norm.get("mint"):
                        nfts.append(norm)
                if total_found > MAX_WALLET_NFTS:
                    partial_notes.append(
                        f"Wallet holds {total_found} NFTs; checked the first {MAX_WALLET_NFTS}"
                    )
        except RpcError as e:
            partial_notes.append(f"Helius DAS unavailable ({e.kind}); fell back to public RPC")

    if not cnfts_checked:
        source = "Public Solana RPC (SPL + Token-2022)"
        partial_notes.append(
            "Compressed NFTs (cNFTs) were not scanned (public RPC only lists standard SPL/Token-2022 NFTs)"
        )
        mints = []
        rpc_ok = 0
        for prog_label, prog_id in (("SPL", TOKEN_PROGRAM_CLASSIC), ("Token-2022", TOKEN_PROGRAM_2022)):
            try:
                res = client.get_token_accounts_by_owner(wallet, prog_id)
                rpc_ok += 1
                vals = (res or {}).get("value") if isinstance(res, dict) else None
                if not isinstance(vals, list):
                    partial_notes.append(f"{prog_label} token list returned unexpected shape")
                    continue
                for row in vals:
                    info = (((row or {}).get("account") or {}).get("data") or {}).get("parsed", {}).get("info") or {}
                    ta = info.get("tokenAmount") or {}
                    mint = info.get("mint")
                    if (
                        mint
                        and str(ta.get("amount", "")) == "1"
                        and int(ta.get("decimals", -1)) == 0
                    ):
                        if mint not in mints:
                            mints.append(mint)
            except RpcError as e:
                partial_notes.append(f"{prog_label} NFT lookup failed ({e.kind})")

        if rpc_ok == 0:
            return {
                "ok": False,
                "target": wallet,
                "target_type": "wallet",
                "source": source,
                "scanned": 0,
                "cnfts_checked": False,
                "meta_fetched": 0,
                "assessments": [],
                "partial_notes": partial_notes,
            }

        total_found = len(mints)
        if total_found > MAX_WALLET_NFTS:
            partial_notes.append(
                f"Wallet holds {total_found} standard NFTs; checked the first {MAX_WALLET_NFTS}"
            )
            mints = mints[:MAX_WALLET_NFTS]

        if mints:
            pdas = [derive_metadata_pda(m) for m in mints]
            try:
                multi = client.get_multiple_accounts(pdas)
                vals = (multi or {}).get("value") if isinstance(multi, dict) else None
                if isinstance(vals, list):
                    for m, entry in zip(mints, vals):
                        parsed = None
                        if isinstance(entry, dict):
                            df = entry.get("data")
                            b64 = df[0] if isinstance(df, list) and df else None
                            if b64:
                                parsed = parse_metaplex_metadata(b64)
                        if parsed:
                            nfts.append({
                                "mint": m,
                                "name": parsed.get("name", ""),
                                "symbol": parsed.get("symbol", ""),
                                "uri": parsed.get("uri", ""),
                                "description": "",
                                "external_url": "",
                                "attributes": [],
                                "compressed": False,
                                "collection_verified": parsed.get("collection_verified"),
                            })
                        else:
                            nfts.append({
                                "mint": m,
                                "name": "(No on-chain Metaplex metadata)",
                                "symbol": "",
                                "uri": "",
                                "description": "",
                                "external_url": "",
                                "attributes": [],
                                "compressed": False,
                                "collection_verified": None,
                            })
                else:
                    partial_notes.append("Metadata batch lookup returned unexpected shape")
            except RpcError as e:
                partial_notes.append(f"On-chain metadata batch lookup failed ({e.kind})")

    meta_fetched = 0
    meta_skipped = 0
    for nft in nfts:
        if nft.get("uri") and not (nft.get("description") or nft.get("external_url")):
            if meta_fetched >= MAX_META_FETCHES:
                meta_skipped += 1
                continue
            off, err = client.fetch_metadata_json(nft["uri"])
            if off is not None:
                meta_fetched += 1
                nft["name"] = nft["name"] or str(off.get("name") or "")
                nft["description"] = str(off.get("description") or "")
                nft["external_url"] = str(off.get("external_url") or "")
                if isinstance(off.get("attributes"), list):
                    nft["attributes"] = off["attributes"]
            elif err:
                meta_skipped += 1

    if meta_skipped > 0:
        partial_notes.append(
            f"{meta_skipped} NFT off-chain metadata file(s) could not be fetched or exceeded per-check cap"
        )

    assessments = [inspect_nft_metadata(n, url_checker=url_checker) for n in nfts]
    risk_rank = {"high": 0, "medium": 1, "low": 2}
    assessments.sort(key=lambda a: (risk_rank.get(a["risk"], 3), -a["score"]))

    return {
        "ok": True,
        "target": wallet,
        "target_type": "wallet",
        "source": source,
        "scanned": len(assessments),
        "total_found": total_found,
        "cnfts_checked": cnfts_checked,
        "meta_fetched": meta_fetched,
        "assessments": assessments,
        "partial_notes": partial_notes,
    }


def analyze_nftcheck(text, client=None, url_checker=None):
    """Run /nftcheck on a pasted Solana wallet or NFT mint address.

    Returns a structured dict with 'reply' (formatted Telegram text).
    """
    raw = "" if text is None else str(text)
    if looks_like_secret(raw, context="nftcheck"):
        return {"secret": True, "ok": False, "reply": SECRET_WARNING}

    addr, kind = _extract_target_address(raw)
    if kind == "empty":
        reply = (
            "🖼️ Solana NFT & cNFT Link Check 🔎🛡️\n\n"
            "Paste a PUBLIC Solana wallet address or a single NFT mint address, and I'll scan its NFTs "
            "for fake airdrop vouchers, drainer links, and lookalike claim sites.\n\n"
            "💡 Examples:\n"
            "• /nftcheck <public Solana wallet>\n"
            "• /nftcheck <Solana NFT mint address>\n\n"
            "🙈 Golden rule: If a random NFT shows up in your wallet telling you to 'claim USDC/SOL', "
            "hide it in Phantom/Solflare — never click links in NFT descriptions.\n\n"
            + NFA_LINE
        )
        return {"secret": False, "ok": False, "usage": True, "reply": reply}

    if kind == "evm":
        reply = (
            "🟡 That looks like an EVM (0x…) address, not a Solana address. 🔎\n\n"
            "💡 /nftcheck scans Solana NFTs & cNFTs. For EVM wallets, try:\n"
            "• /sweeper <0xWallet> — EIP-7702 sweeper check\n"
            "• /approvals <0xWallet> — open ERC-20 & NFT approvals\n\n"
            + NFA_LINE
        )
        return {"secret": False, "ok": False, "reply": reply}

    if kind != "solana" or not addr:
        reply = (
            "🟡 I couldn't find a valid Solana wallet or NFT mint address in that message. 🔎\n\n"
            "💡 Send just the PUBLIC Solana address (32–44 base58 characters):\n"
            "/nftcheck <public Solana wallet or NFT mint>\n\n"
            + NFA_LINE
        )
        return {"secret": False, "ok": False, "reply": reply}

    rpc_client = client or SolanaNftRpcClient()

    # Determine whether addr is a Token Mint or a Wallet
    target_type = "wallet"
    detect_note = None
    try:
        acc_info = rpc_client.get_account_info(addr)
        val = (acc_info or {}).get("value") if isinstance(acc_info, dict) else None
        if isinstance(val, dict):
            owner = val.get("owner")
            parsed_type = ((val.get("data") or {}).get("parsed") or {}).get("type") if isinstance(val.get("data"), dict) else None
            if owner in (TOKEN_PROGRAM_CLASSIC, TOKEN_PROGRAM_2022) and parsed_type == "mint":
                target_type = "mint"
    except RpcError as e:
        detect_note = f"Account type lookup failed ({e.kind}); assumed wallet"

    if target_type == "mint":
        res = _inspect_single_mint(addr, rpc_client, url_checker=url_checker)
    else:
        res = _inspect_wallet(addr, rpc_client, url_checker=url_checker)

    if detect_note:
        res.setdefault("partial_notes", []).insert(0, detect_note)

    res["secret"] = False
    res["reply"] = format_nftcheck_reply(res)
    return res


def format_nftcheck_reply(res):
    """Format /nftcheck output: 13-year-old plain English on top, technical details below."""
    target = res.get("target") or ""
    target_type = res.get("target_type") or "wallet"
    assessments = res.get("assessments") or []
    partial_notes = res.get("partial_notes") or []
    ok = bool(res.get("ok"))

    high = [a for a in assessments if a.get("risk") == "high"]
    med = [a for a in assessments if a.get("risk") == "medium"]
    flagged = high + med
    partial = bool(partial_notes) or not ok

    lines = []
    if not ok:
        lines.append("🟡 PARTIAL / UNAVAILABLE — COULD NOT FINISH NFT CHECK ⚠️🔎")
        lines.append("")
        lines.append(
            "I couldn't reach Solana data cleanly right now, so I can't tell you this wallet or NFT is safe. "
            "Please try again in a minute, and NEVER click links inside NFT descriptions. 🛡️"
        )
    elif high:
        lines.append(f"🔴 HIGH RISK — {len(high)} SPAM / DRAINER NFT(S) FOUND 🚨🖼️")
        lines.append("")
        lines.append(
            "Watch out! One or more NFTs here look like fake airdrop or voucher traps trying to pull you "
            "to a dangerous website. 🛑\n"
            "👉 What to do: Hide them in Phantom or Solflare and ignore them. "
            "Do NOT open links from NFT names or descriptions, and do NOT connect your wallet to 'claim' or 'burn' sites. 🙈"
        )
    elif med:
        lines.append(f"🟡 CAUTION — {len(med)} SUSPICIOUS NFT(S) FOUND ⚠️🖼️")
        lines.append("")
        lines.append(
            "No confirmed drainer domain showed up, but one or more NFTs have claim/voucher wording or "
            "unverified external links. Treat unexpected NFTs as spam: hide them and don't click links. 🛡️"
        )
    elif partial:
        lines.append("🟡 PARTIAL CHECK — NO FLAGS IN WHAT WE SCANNED ⚠️🔎")
        lines.append("")
        lines.append(
            "Nothing we scanned looked like a spam voucher or drainer link, BUT we couldn't inspect everything "
            "(see coverage notes below). Because the check is partial, this is NOT an all-clear — "
            "still check your wallet's Hidden NFT tab and never click NFT links. 🛡️"
        )
    else:
        lines.append("🟢 NO SPAM NFT LINKS FOUND ✅🖼️")
        lines.append("")
        if not assessments:
            lines.append(
                "No NFTs showed up in this check. Remember: a clean check is never a 100% promise — "
                "if a surprise 'free reward' NFT ever lands in your wallet, hide it and don't click any links. 🛡️"
            )
        else:
            lines.append(
                f"Checked {len(assessments)} NFT(s) and found no fake claim vouchers or drainer links. "
                "Even with a clean check, never click links inside NFT descriptions or connect your wallet to claim sites. 🛡️"
            )

    if flagged:
        lines.append("")
        lines.append("🚩 Flagged NFTs (links defanged so they can't be clicked):")
        for item in flagged[:MAX_FLAGGED_SHOWN]:
            badge = "🔴" if item["risk"] == "high" else "🟡"
            tag = " [cNFT]" if item.get("compressed") else ""
            lines.append(f"{badge} {item['name']}{tag} ({short_addr(item['mint'])}) — score {item['score']}/100")
            for r in item.get("reasons", [])[:2]:
                lines.append(f"   • {r}")
            for lk in item.get("links", [])[:2]:
                lines.append(f"   • Link ({lk['where']}): {lk['url']}")
        if len(flagged) > MAX_FLAGGED_SHOWN:
            lines.append(f"… and {len(flagged) - MAX_FLAGGED_SHOWN} more flagged NFT(s).")

    lines.append("")
    lines.append("🔧 Technical Details:")
    lines.append(f"• Target ({target_type}): {short_addr(target, 6)}")
    lines.append(f"• Source: {res.get('source', 'Public Solana RPC')}")
    lines.append(
        f"• Scanned: {res.get('scanned', 0)} NFT(s) | Flagged: {len(flagged)} "
        f"(High: {len(high)}, Caution: {len(med)}) | Off-chain JSON fetched: {res.get('meta_fetched', 0)}"
    )
    lines.append(f"• cNFT coverage: {'Yes (Helius DAS)' if res.get('cnfts_checked') else 'No (public RPC — SPL/Token-2022 only)'}")
    if partial_notes:
        for note in partial_notes[:4]:
            lines.append(f"• Partial note: {mask_banned_words(note)}")
    lines.append(f"• Checked: {now_pt_str()}")
    lines.append("")
    lines.append(NFA_LINE)
    return _cap_reply(mask_banned_words("\n".join(lines)))


MAX_REPLY_CHARS = 3900  # K2 [NIT-2]: stay under Telegram's 4,096-char message cap


def _cap_reply(text, limit=MAX_REPLY_CHARS):
    """K2 [NIT-2]: hard internal cap on the formatted /nftcheck reply."""
    text = "" if text is None else str(text)
    if len(text) <= limit:
        return text
    marker = "\n…(shortened)\n"
    tail = NFA_LINE if text.rstrip().endswith(NFA_LINE) else ""
    keep = max(0, limit - len(marker) - len(tail))
    return (text[:keep].rstrip() + marker + tail)[:limit]


def nftcheck_reply(arg="", client=None, url_checker=None):
    """Top-level Telegram reply helper for /nftcheck."""
    return _cap_reply(analyze_nftcheck(arg, client=client, url_checker=url_checker)["reply"])

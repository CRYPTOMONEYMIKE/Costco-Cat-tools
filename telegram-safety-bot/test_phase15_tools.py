#!/usr/bin/env python3
"""Phase 15 comprehensive test suite: /airdrop, /bridge, SSRF, secret zero-echo, oversized inputs, and bot wiring."""

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bot
import features
import phase9a_tools
import safety_tools
import watch_bot
from phase15.airdrop import check_airdrop, format_airdrop_reply
from phase15.bridge import check_bridge, format_bridge_reply
from phase15.net import HttpError, _SafeRedirectHandler, _embedded_v4, _ip_literal_kind, validate_url
from phase15.safety import MAX_TELEGRAM_CHARS, detect_secret_paste
import ipaddress

PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL: {name}" + (f" ({detail})" if detail else ""))


def run_all():
    # --- 1. SSRF & canonical IPv4/IPv6 guard ---
    check("_ip_literal_kind hex", _ip_literal_kind("0x7f000001") == "noncanonical_ipv4")
    check("_ip_literal_kind shortened", _ip_literal_kind("127.1") == "noncanonical_ipv4")
    check("_ip_literal_kind int", _ip_literal_kind("2130706433") == "noncanonical_ipv4")
    check("_ip_literal_kind octal", _ip_literal_kind("0177.0.0.1") == "noncanonical_ipv4")
    check("_ip_literal_kind mixed hex", _ip_literal_kind("0x7f.1") == "noncanonical_ipv4")
    check("_ip_literal_kind ipv6", _ip_literal_kind("::1") == "ipv6")
    check("_ip_literal_kind hostname", _ip_literal_kind("rdap.org") == "hostname")
    check("_embedded_v4 mapped", str(_embedded_v4(ipaddress.IPv6Address("::ffff:127.0.0.1"))) == "127.0.0.1")
    check("_embedded_v4 nat64", str(_embedded_v4(ipaddress.IPv6Address("64:ff9b::169.254.169.254"))) == "169.254.169.254")

    ssrf_urls = [
        "https://0x7f000001/test",
        "https://127.1/test",
        "https://2130706433/test",
        "https://0177.0.0.1/test",
        "https://[::1]/test",
        "https://[::ffff:127.0.0.1]/test",
        "https://169.254.169.254/latest/meta-data/",
        "https://localhost/admin",
        "https://user:pass@rdap.org/domain/example.com",
        "http://rdap.org/domain/example.com",
        "https://evil.example.com/data",
    ]
    for u in ssrf_urls:
        blocked = False
        try:
            validate_url(u, allowed_hosts={"rdap.org"}, resolve_dns=False)
        except HttpError as e:
            blocked = (e.code == "ssrf_blocked")
        check(f"SSRF blocked: {u}", blocked)

    # Redirect hop validation
    redir = _SafeRedirectHandler(allowed_hosts={"rdap.org"}, allow_http=False)
    req = urllib.request.Request("https://rdap.org/domain/test.xyz")
    redir_blocked = False
    try:
        redir.redirect_request(req, None, 302, "Found", {}, "https://127.0.0.1/secret")
    except HttpError as e:
        redir_blocked = (e.code == "ssrf_blocked")
    check("SSRF redirect hop to 127.0.0.1 blocked", redir_blocked)

    # --- 2. Secret-paste Stop! guard (zero echo) ---
    seed12 = "abandon ability able about above absent absorb abstract absurd abuse access accident"
    hex64 = "a" * 64
    sol_arr = "[" + ", ".join(["12"] * 64) + "]"
    wif = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"

    for label, sec in [("seed12", seed12), ("hex64", hex64), ("sol_arr", sol_arr), ("wif", wif)]:
        r_air = format_airdrop_reply(check_airdrop(sec, offline=True))
        r_br = format_bridge_reply(check_bridge(sec, offline=True))
        check(f"/airdrop secret stop ({label})", "STOP" in r_air and sec[:18] not in r_air)
        check(f"/bridge secret stop ({label})", "STOP" in r_br and sec[:18] not in r_br)

    # Secret hidden AFTER 6,000-char padding must STILL trigger STOP with zero echo!
    padded_secret = ("hello world " * 600) + " " + seed12
    r_pad_sec = format_airdrop_reply(check_airdrop(padded_secret, offline=True))
    check("/airdrop secret past 6000 chars triggers STOP zero-echo", "STOP" in r_pad_sec and "abandon ability" not in r_pad_sec)

    # --- 3. /airdrop tests ---
    r_help = format_airdrop_reply(check_airdrop("", offline=True))
    check("/airdrop help", "/airdrop" in r_help and "Not financial advice" in r_help)

    # Fake lookalikes
    for fake_url in [
        "https://claim-jupiter-s2.xyz",
        "https://airdrop-hyperliquid.top",
        "https://rewards-polymarket.click",
        "https://phantom-eligibility.xyz",
        "https://costcocat-airdrop.online",
        "http://0x7f000001/claim",
        "http://127.1/airdrop",
        "https://xn--jup-9da.ag/claim",
    ]:
        res = check_airdrop(fake_url, offline=True)
        rep = format_airdrop_reply(res)
        check(f"/airdrop fake {fake_url}", res["verdict"] in ("STOP", "DANGER") and res["score"] >= 80, f"{res['verdict']} {res['score']}")
        check(f"/airdrop reply cap {fake_url}", len(rep) <= MAX_TELEGRAM_CHARS)

    # Official domains
    for off_url in ["https://jup.ag", "https://app.hyperliquid.xyz", "https://costcocat.com"]:
        res = check_airdrop(off_url, offline=True)
        check(f"/airdrop official {off_url}", res["verdict"] == "LOOKS OFFICIAL" and res["score"] == 0, str(res))

    # RDAP brand-new domain (< 30 days)
    now_dt = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    def mock_rdap_fresh(url, **kw):
        return {"events": [{"eventAction": "registration", "eventDate": "2026-12-15T00:00:00Z"}]}
    res_fresh = check_airdrop("https://totally-new-drop.com", offline=False, fetcher=mock_rdap_fresh, now_dt=now_dt)
    check("/airdrop RDAP fresh domain flagged STOP", res_fresh["verdict"] == "STOP" and res_fresh["score"] >= 85)

    # RDAP graceful failure
    def mock_rdap_fail(url, **kw):
        raise HttpError("network", "offline")
    res_fail = check_airdrop("https://claim-jupiter-s2.xyz", offline=False, fetcher=mock_rdap_fail, now_dt=now_dt)
    check("/airdrop RDAP failure graceful fallback", res_fail["verdict"] == "STOP")

    # EIP-712 drain signatures
    eip_permit = json.dumps({
        "primaryType": "Permit",
        "domain": {"name": "USD Coin", "chainId": 1, "verifyingContract": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48"},
        "types": {"Permit": []},
        "message": {
            "owner": "0x1111111111111111111111111111111111111111",
            "spender": "0xdead00000000000000000000000000000000beef",
            "value": str((1 << 256) - 1),
            "deadline": 9999999999,
        },
    })
    res_permit = check_airdrop(eip_permit, offline=True, now_dt=now_dt)
    rep_permit = format_airdrop_reply(res_permit)
    check("/airdrop EIP-712 Permit unlimited STOP", res_permit["verdict"] == "STOP" and res_permit["score"] >= 95)
    check("/airdrop EIP-712 Permit explains unlimited", "UNLIMITED" in rep_permit and "Permit" in rep_permit)

    eip_seaport = json.dumps({
        "primaryType": "OrderComponents",
        "domain": {"name": "Seaport", "chainId": 1, "verifyingContract": "0x00000000000000ADc04C56Bf30aC9d3c0aAF14dC"},
        "types": {"OrderComponents": []},
        "message": {"offerer": "0x1111111111111111111111111111111111111111", "offer": [{"itemType": 2}], "consideration": []},
    })
    res_sea = check_airdrop(eip_seaport, offline=True)
    check("/airdrop EIP-712 Seaport 0-consideration STOP", res_sea["verdict"] == "STOP" and res_sea["score"] >= 95)

    eip_safe = json.dumps({
        "primaryType": "SafeTx",
        "domain": {"name": "Safe", "chainId": 1, "verifyingContract": "0x2222222222222222222222222222222222222222"},
        "types": {"SafeTx": []},
        "message": {"to": "0x3333333333333333333333333333333333333333", "operation": 1},
    })
    res_safe = check_airdrop(eip_safe, offline=True)
    check("/airdrop EIP-712 SafeTx delegatecall STOP", res_safe["verdict"] == "STOP" and res_safe["score"] >= 95)

    # Claim-text social engineering
    res_gas = check_airdrop("Urgent! Send 0.1 SOL gas fee to unlock your Season 2 airdrop allocation within 15 min!", offline=True)
    check("/airdrop gas-fee scam text STOP", res_gas["verdict"] == "STOP" and res_gas["score"] >= 85)

    # Oversized benign-padded input MUST NOT return false-clean 0/100
    oversized_clean = "normal text " * 700
    res_over = check_airdrop(oversized_clean, offline=True)
    check("/airdrop oversized never false-clean 0/100", res_over["truncated"] is True and res_over["score"] >= 25 and res_over["verdict"] != "LOOKS OFFICIAL")

    # Oversized input with scam hidden at the tail
    oversized_tail_scam = ("normal text " * 700) + " https://claim-jupiter-s2.xyz"
    res_tail = check_airdrop(oversized_tail_scam, offline=True)
    check("/airdrop oversized catches tail scam", res_tail["verdict"] == "STOP" and res_tail["score"] >= 90)

    # --- 4. /bridge tests ---
    r_bhelp = format_bridge_reply(check_bridge("", offline=True))
    check("/bridge help", "/bridge" in r_bhelp and "Not financial advice" in r_bhelp)

    # Official bridge domains
    for b_url in [
        "https://portalbridge.com",
        "https://across.to",
        "https://app.debridge.finance",
        "https://stargate.finance",
        "https://relay.link",
        "https://bridge.base.org",
        "https://bridge.arbitrum.io",
    ]:
        rb = check_bridge(b_url, offline=True)
        check(f"/bridge official {b_url}", rb["verdict"] == "OFFICIAL", str(rb))

    # Fake bridge lookalikes & disguised IPs
    for bad_b in [
        "https://portalbridge-claim.xyz",
        "https://wormhole-bridge.top",
        "https://stargate-swap.click",
        "https://across-bridge.online",
        "http://0x7f000001/bridge",
        "http://127.1/bridge",
        "https://xn--across-9a.to",
    ]:
        rb = check_bridge(bad_b, offline=True)
        check(f"/bridge fake {bad_b}", rb["verdict"] == "STOP", str(rb))

    # Canonical ticker lookups
    for tkr in ["USDC", "USDT", "WBTC", "WETH", "cbBTC", "JitoSOL", "$CCAT"]:
        rt = check_bridge(tkr, offline=True)
        rep = format_bridge_reply(rt)
        check(f"/bridge ticker {tkr}", rt["verdict"] == "TICKER_INFO" and len(rep) <= MAX_TELEGRAM_CHARS)

    # Canonical contract verification
    canonical_cas = [
        "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
        "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
        "0x2260FAC5E5542a773Aa44fBCfeDf7C193bc2C599",
        "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH",
    ]
    for ca in canonical_cas:
        rc = check_bridge(ca, offline=True)
        check(f"/bridge canonical CA {ca[:10]}", rc["verdict"] == "CANONICAL", str(rc))

    # Fake impersonator contract via mocked DexScreener
    def mock_dex_fake_usdc(url, **kw):
        if "dexscreener" in url:
            return {"pairs": [{"chainId": "ethereum", "baseToken": {"symbol": "USDC", "name": "Fake USD Coin"}, "liquidity": {"usd": 500}}]}
        return {}
    fake_ca = "0xdeadbeefdeadbeefdeadbeefdeadbeefdeadbeef"
    r_imp = check_bridge(fake_ca, offline=False, fetcher=mock_dex_fake_usdc)
    rep_imp = format_bridge_reply(r_imp)
    check("/bridge detects fake USDC impersonator", r_imp["verdict"] == "FAKE_IMPERSONATOR" and "STOP" in rep_imp and "FAKE USDC" in rep_imp)

    # Oversized /bridge input handled explicitly
    r_bover = check_bridge("a" * 2000, offline=True)
    check("/bridge oversized handled explicitly", r_bover["mode"] == "oversized" and r_bover["verdict"] == "CAUTION")

    # --- 5. Bot wiring tests ---
    check("safety_tools.airdrop_reply works", "STOP" in safety_tools.airdrop_reply("https://claim-jupiter-s2.xyz", offline=True))
    check("safety_tools.bridge_reply works", "CANONICAL" in safety_tools.bridge_reply("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", offline=True))
    check("features.NET_CMDS has airdrop & bridge", "airdrop" in features.NET_CMDS and "bridge" in features.NET_CMDS)
    check("features.TOOL_CMDS has airdrop & bridge", "airdrop" in features.TOOL_CMDS and "bridge" in features.TOOL_CMDS)
    check("bot.CMD_SHAPE matches /airdrop", bool(bot.CMD_SHAPE.match("/airdrop https://claim-jupiter-s2.xyz")))
    check("bot.CMD_SHAPE matches /bridge", bool(bot.CMD_SHAPE.match("/bridge USDC")))
    check("watch_bot.USAGE has /airdrop & /bridge", "/airdrop" in watch_bot.USAGE and "/bridge" in watch_bot.USAGE)

    # phase9a_tools log redaction
    red_a = phase9a_tools.redact_secrets_for_log(f"/airdrop {seed12}")
    red_b = phase9a_tools.redact_secrets_for_log(f"/bridge {hex64}")
    check("phase9a_tools redacts /airdrop secret", "redacted" in red_a.lower() and "abandon" not in red_a)
    check("phase9a_tools redacts /bridge secret", "redacted" in red_b.lower() and hex64[:12] not in red_b)

    # config.json /help
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as fh:
        cfg_txt = fh.read()
    check("config.json /help lists /airdrop & /bridge", "/airdrop" in cfg_txt and "/bridge" in cfg_txt)


    # --- K2 Bundle 1 regression tests (Dec 20 2026) ---
    import importlib
    from phase12a import admincheck as _AC, sendcheck as _SC

    def _rejected(fn, url):
        try:
            fn(url)
            return False
        except Exception:
            return True

    _validators = []
    for _modname, _fname in (("phase11bc.rpc", "check_url"), ("phase12a.rpc", "check_url"),
                             ("phase12b.net", "check_url"), ("evm_safety_scanner.net", "check_url"),
                             ("phase13a.rpc", "check_public_url"), ("market_safety_board.net", "_check_url"),
                             ("phase15.net", "validate_url"), ("phase13c.net", "validate_url"),
                             ("phase14a.net", "validate_url"), ("phase13b_meet.net", "check_url")):
        try:
            _m = importlib.import_module(_modname)
            _validators.append((_modname, getattr(_m, _fname)))
        except Exception as _e:
            check(f"[M-2] validator {_modname}.{_fname} importable", False, repr(_e))
    check("[M-2] all URL validators found", len(_validators) >= 7, len(_validators))
    for _name, _fn in _validators:
        for _u in ("https://100.64.0.1/", "https://100.127.255.254/", "https://[::ffff:100.64.0.1]/"):
            check(f"[M-2] {_name} rejects CGNAT {_u}", _rejected(_fn, _u))
        check(f"[M-2] {_name} still allows public https://8.8.8.8/", not _rejected(_fn, "https://8.8.8.8/"))

    _pad = "hello there friend, thanks for chatting today. " * 120
    _tail = "I am admin support. Please verify your wallet at http://claim-support-verify.xyz to unlock your account."
    _ra = _AC.analyze_admincheck("/admincheck " + _pad + _tail)
    check("[H-1] padded /admincheck >4,000 chars is flagged truncated", _ra.get("truncated") is True)
    check("[H-1] padded /admincheck >4,000 chars is not a clean low verdict", _ra.get("risk") != "low", _ra.get("risk"))
    check("[H-1] padded /admincheck reply stays <= 3,900 chars", len(_ra["reply"]) <= 3900, len(_ra["reply"]))
    check("[H-1] padded /admincheck reply explains the text was too long", "longer than 4,000" in _ra["reply"])
    _rp = _AC.analyze_admincheck("/admincheck " + _pad)
    check("[H-1] padded benign /admincheck >4,000 chars is not called clean", _rp.get("risk") != "low", _rp.get("risk"))
    _seed = "abandon ability able about above absent absorb abstract absurd abuse access accident"
    _rs = _AC.analyze_admincheck("/admincheck " + _pad + " my seed phrase is " + _seed)
    check("[H-1] secret hidden in padded tail of /admincheck -> Stop, zero echo",
          _rs.get("secret") is True and "abandon" not in _rs["reply"])

    for _label, _sec in (("seed phrase", "my seed phrase is " + _seed), ("hex private key", "0x" + "a1b2c3d4" * 8)):
        _r = _SC.analyze_sendcheck("/sendcheck " + "x" * 1500 + " " + _sec)
        check(f"[L-2] {_label} after >1,000 chars of padding in /sendcheck -> Stop",
              _r.get("secret") is True and _r.get("kind") != "too_long", _r)
        check(f"[L-2] /sendcheck padded {_label} not echoed", "abandon" not in _r["reply"] and "a1b2c3d4" not in _r["reply"])
    _r = _SC.analyze_sendcheck("/sendcheck " + "x" * 1500)
    check("[L-2] long non-secret /sendcheck still reported as too long", _r.get("kind") == "too_long", _r.get("kind"))

    import phase13a.nftcheck as _NC
    _long = "y" * 6000 + "\n" + _NC.NFA_LINE
    _c = _NC._cap_reply(_long)
    check("[NIT-2] /nftcheck _cap_reply caps at <= 3,900 chars", len(_c) <= 3900, len(_c))
    check("[NIT-2] /nftcheck cap keeps the NFA footer", _c.endswith(_NC.NFA_LINE))
    check("[NIT-2] /nftcheck short reply unchanged", _NC._cap_reply("short") == "short")
    # ---------------- Phase 15.1 regressions (Kepler #2 follow-up) ----------------
    from phase15 import airdrop as _AD
    from phase15 import bridge as _BR
    from phase15 import net as _NET
    from phase15.safety import defang_host as _defang

    # [M-1] RDAP redirect handling
    _boot_hosts, _boot_suffix = _AD._load_rdap_bootstrap()
    check("[M-1] IANA RDAP bootstrap loaded with registry hosts", bool(_boot_hosts) and "rdap.verisign.com" in (_boot_hosts and _AD._RDAP_BOOTSTRAP_CACHE["hosts"] or ()),
          str(len(_AD._RDAP_BOOTSTRAP_CACHE["hosts"] or ())))
    check("[M-1] bootstrap maps .com -> rdap.verisign.com", "rdap.verisign.com" in ((_boot_hosts or {}).get("com") or ""), str((_boot_hosts or {}).get("com")))
    _vh = set(_AD._RDAP_BOOTSTRAP_CACHE["hosts"] or ())

    def _redir(target, allowed={"rdap.org"}, rhosts=None, rsuf=None):
        h = _NET._SafeRedirectHandler(allowed_hosts=allowed, allow_http=False, redirect_allowed_hosts=rhosts, redirect_host_suffixes=rsuf)
        try:
            h.redirect_request(urllib.request.Request("https://rdap.org/domain/google.com"), None, 302, "Found", {}, target)
            return True
        except HttpError:
            return False
        except Exception:
            return False
    check("[M-1] default redirect policy unchanged: rdap.org -> rdap.verisign.com blocked when no redirect allowlist",
          not _redir("https://rdap.verisign.com/com/v1/domain/google.com"))
    check("[M-1] rdap.org -> rdap.verisign.com allowed when registry is in verified redirect hosts",
          _redir("https://rdap.verisign.com/com/v1/domain/google.com", rhosts=_vh))
    check("[M-1] redirect to unverified public host blocked", not _redir("https://example.com/domain/google.com", rhosts=_vh))
    check("[M-1] redirect to lookalike registry host blocked", not _redir("https://rdap.verisign.com.evil.xyz/domain/x", rhosts=_vh))
    for _bad in ("https://127.0.0.1/x", "http://rdap.verisign.com/com/v1/domain/google.com", "https://169.254.169.254/",
                 "https://10.0.0.1/", "https://100.64.0.1/", "https://[::1]/", "https://2130706433/", "https://0x7f000001/",
                 "https://localhost/", "https://user:pw@rdap.verisign.com/", "file:///etc/passwd"):
        check(f"[M-1] redirect hop still SSRF-blocked: {_bad}", not _redir(_bad, rhosts=_vh | {"127.0.0.1", "localhost", "169.254.169.254", "10.0.0.1", "100.64.0.1"}))
    check("[M-1] fallback suffix .verisign.com matches label boundary",
          _redir("https://rdap.verisign.com/com/v1/domain/google.com", rhosts={"rdap.org"}, rsuf=(".verisign.com",)))
    check("[M-1] fallback suffix does not match evil-verisign.com",
          not _redir("https://evil-verisign.com/domain/google.com", rhosts={"rdap.org"}, rsuf=(".verisign.com",)))
    _live_age = _AD._rdap_domain_age_days("google.com")
    check("[M-1] LIVE RDAP domain age for google.com now resolves (> 9000 days)", _live_age[0] is not None and _live_age[0] > 9000, str(_live_age))
    _live_fun = _AD._rdap_domain_age_days("pump.fun")
    check("[M-1] LIVE RDAP domain age for pump.fun resolves", _live_fun[0] is not None and _live_fun[0] > 365, str(_live_fun))

    # [L-2] ? and # no longer pollute hosts
    for _u in ("https://jup.ag?ref=123", "https://jup.ag#claim", "https://jup.ag/?ref=1", "jup.ag?x=1"):
        _r = check_airdrop(_u, offline=True)
        _hs = [h["host"] for h in _r.get("hosts") or []]
        check(f"[L-2] {_u} -> official jup.ag only", _hs == ["jup.ag"] and _r["verdict"] == "LOOKS OFFICIAL", f"{_hs} {_r['verdict']}")
    check("[L-2] _extract_hosts strips query/fragment", _AD._extract_hosts("https://claim-jupiter-s2.xyz?a=b#c") == ["claim-jupiter-s2.xyz"],
          str(_AD._extract_hosts("https://claim-jupiter-s2.xyz?a=b#c")))

    # [L-1] defang unofficial hosts
    check("[L-1] defang_host", _defang("claim-jupiter-s2.xyz") == "claim-jupiter-s2[.]xyz" and _defang("https://a.b") == "hxxps://a[.]b")
    _rep = format_airdrop_reply(check_airdrop("https://claim-jupiter-s2.xyz", offline=True))
    check("[L-1] /airdrop unofficial host defanged everywhere", "claim-jupiter-s2[.]xyz" in _rep and "claim-jupiter-s2.xyz" not in _rep, _rep)
    _rep = format_airdrop_reply(check_airdrop("https://jup.ag", offline=True))
    check("[L-1] /airdrop official host NOT defanged", "jup.ag" in _rep and "jup[.]ag" not in _rep)
    _rep = _BR.format_bridge_reply(_BR.check_bridge("https://fake-portal-bridge.xyz"))
    check("[L-1] /bridge fake host defanged everywhere", "fake-portal-bridge[.]xyz" in _rep and "fake-portal-bridge.xyz" not in _rep, _rep)
    _rep = _BR.format_bridge_reply(_BR.check_bridge("https://randomsite123.com"))
    check("[L-1] /bridge unverified host defanged", "randomsite123[.]com" in _rep and "randomsite123.com" not in _rep, _rep)
    _rep = _BR.format_bridge_reply(_BR.check_bridge("https://portalbridge.com"))
    check("[L-1] /bridge official host NOT defanged", "portalbridge.com" in _rep and "portalbridge[.]com" not in _rep)

    # [L-3] jupiter keyword
    check("[L-3] 'jupiter' in BRIDGE_KEYWORDS", _BR.BRIDGE_KEYWORDS.get("jupiter") == "Jupiter Bridge")
    _r = _BR.check_bridge("jupiter")
    check("[L-3] /bridge jupiter -> official Jupiter Bridge info", _r.get("mode") == "bridge_info" and "jup.ag" in (_r.get("official_domains") or []), str(_r))
    check("[L-3] /bridge jupiter reply reads well", "Jupiter Bridge Bridge" not in _BR.format_bridge_reply(_r))
    _r = _BR.check_bridge("https://jupiter-bridge.xyz")
    check("[L-3] jupiter-bridge.xyz -> STOP", _r.get("verdict") == "STOP", str(_r))

    # ---------------- Phase 15.2 regressions (Kepler #2 12:36 PM PT correction) ----------------
    # [B1-1] /bridge <name> replies must never be truncated to the header line for bridges whose
    # display name ends in "Bridge" (ternary precedence vs adjacent string-literal concatenation).
    from phase15.bridge import NFA_LINE as _NFA15
    for _kw in ("jupiter", "debridge", "superbridge", "arbitrum", "optimism"):
        _r = _BR.check_bridge(_kw, offline=True)
        _rep = _BR.format_bridge_reply(_r)
        _doms = _r.get("official_domains") or []
        check(f"[B1-1] /bridge {_kw} reply contains 'Verified Domain(s)'", "Verified Domain(s)" in _rep, _rep)
        check(f"[B1-1] /bridge {_kw} reply has Plain English + NFA footer", "Plain English:" in _rep and _NFA15 in _rep, _rep)
        check(f"[B1-1] /bridge {_kw} reply lists every official domain", bool(_doms) and all(d in _rep for d in _doms), f"{_doms} {_rep}")
        check(f"[B1-1] /bridge {_kw} reply is full output (not header-only)", len(_rep.splitlines()) >= 6 and len(_rep) > 200, f"len {len(_rep)}")
        _bn = _r.get("bridge", "")
        check(f"[B1-1] /bridge {_kw} header has no doubled 'Bridge'", f"Official {_bn} Domains" in _rep and "Bridge Bridge" not in _rep, _rep.splitlines()[0])
    for _kw in _BR.BRIDGE_KEYWORDS:
        _rep = _BR.format_bridge_reply(_BR.check_bridge(_kw, offline=True))
        check(f"[B1-1] /bridge {_kw} (every BRIDGE_KEYWORDS key) contains 'Verified Domain(s)'", "Verified Domain(s)" in _rep and _NFA15 in _rep, _rep)

    total = PASS + FAIL
    print(f"test_phase15_tools.py: {PASS}/{total} passed — FAILS: {FAIL}")
    sys.exit(0 if FAIL == 0 else 1)


if __name__ == "__main__":
    run_all()

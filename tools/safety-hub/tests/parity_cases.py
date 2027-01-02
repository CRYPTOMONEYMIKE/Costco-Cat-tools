"""Parity cases + Python outputs, compared with the Safety Hub web TypeScript reference (parity_ref.mjs)."""
import datetime
import json
import os
import shutil
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # noqa: S404  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from shub import base58 as B58, cardtext as CT, demos as DM, detect as DET, defang as DEF  # noqa: E402
from shub import ip as IP, punycode as PUNY, quickcheck as QC, urlcheck as UC, web_secrets as SEC  # noqa: E402

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
CCAT = QC.OFFICIAL_CCAT_CA
B58A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
PHRASE12 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
WIF = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"
SOLKEY = "1GMkH3brNXiNNs1tiFZHu4yZSRrzJwxi5wB9bHFtMinfCXNnR1adh8Vo8NTheK4evneedH4qmvjeqcBBNAefgS"
HEXKEY = "0x" + "4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318"
JSONKEY = "[" + ",".join(str(i * 3 % 256) for i in range(64)) + "]"
CYR_A = "\u0430"


def rnd_b58(rng, n):
    return "".join(rng.choice(B58A) for _ in range(n))


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311
    b58 = ["", "1", "111", "1" * 32, "1" * 44, USDC, JUP, CCAT, SOLKEY, WIF, "0OIl", USDC + "Z", "abc", "z" * 43,
           DM.DEMO_SOLANA_MINT, "5" + "1" * 50, "K" * 52, "L" * 51]
    for n in (31, 32, 33, 43, 44, 45, 50, 51, 52, 63, 64, 79, 80, 85, 87, 88, 90, 91, 128, 129):
        for _ in range(5):
            b58.append(rnd_b58(rng, n))
    for _ in range(30):
        b58.append(rng.choice("5KL3") + rnd_b58(rng, rng.choice((50, 51))))
    enc = [[], [0], [0, 0], [0, 0, 1], [255] * 32, [255] * 64, list(range(64))]
    for _ in range(40):
        enc.append([rng.randrange(256) for _ in range(rng.randrange(0, 70))])

    secrets = ["", "   ", PHRASE, PHRASE.upper(), "  " + PHRASE + "  ", " ".join(PHRASE.split()[:11]),
               " ".join(["abandon"] * 24), " ".join(["abandon"] * 23 + ["art"]), PHRASE12,
               "my seed is " + PHRASE12 + " ok", "please " + " ".join(["abandon"] * 24) + " thanks",
               " ".join(["word"] * 12), " ".join(["a"] * 12), ",".join(PHRASE12.split()),
               "\n".join(PHRASE12.split()), "abandon\u00a0" * 11 + "about", USDC, JUP, CCAT, SOLKEY, WIF,
               "key: " + WIF, HEXKEY, HEXKEY[2:], "hash " + HEXKEY[2:].upper(), "0x" + "a" * 40,
               DM.DEMO_EVM_WALLET, JSONKEY, "wallet " + JSONKEY, "[" + ", ".join(["1"] * 64) + "]",
               "[" + ",".join(["1"] * 63) + "]", "[" + ",".join(["256"] * 64) + "]",
               "[" + ",".join(["1.0"] * 64) + "]", "[" + ",".join(["1e0"] * 64) + "]",
               "[" + ",".join(['"1"'] * 64) + "]", "[" + ",".join(["-1"] * 64) + "]",
               "https://solscan.io/tx/" + HEXKEY[2:], "https://etherscan.io/tx/" + HEXKEY,
               "https://solscan.io/token/" + HEXKEY[2:], "https://explorer.solana.com/tx/" + SOLKEY,
               "https://solscan.io/tx/" + SOLKEY, "https://solscan.io/account/" + SOLKEY,
               "https://solscan.io/tx/" + WIF, "solscan.io/tx/" + HEXKEY[2:],
               "https://www.solscan.io/tx/" + HEXKEY[2:], "https://bscscan.com/tx/" + HEXKEY,
               "https://optimistic.etherscan.io/tx/" + HEXKEY, "https://evilsolscan.io/tx/" + HEXKEY,
               "https://solscan.io.evil.com/tx/" + HEXKEY, "https://SolScan.io/TX/" + HEXKEY[2:],
               "abandon ability able about above absent absorb abstract absurd abuse access",
               "The quick brown fox jumps over the lazy dog and runs away fast today now yes"]
    words = sorted(SEC.BIP39)
    for _ in range(120):
        n = rng.choice((11, 12, 13, 15, 18, 21, 23, 24, 25, 30))
        ws = [rng.choice(words) if rng.random() < 0.85 else rng.choice(["hello", "cat", "moon"]) for _ in range(n)]
        secrets.append(rng.choice([" ", "  ", ", ", "\n", "-", "."]).join(ws))
    for _ in range(60):
        secrets.append(rnd_b58(rng, rng.choice((43, 44, 51, 52, 64, 87, 88, 89))))
    for _ in range(40):
        secrets.append(rng.choice(["", "0x"]) + "".join(rng.choice("0123456789abcdefABCDEF") for _ in range(
            rng.choice((40, 63, 64, 65)))))
    for _ in range(30):
        secrets.append("[" + ",".join(str(rng.randrange(300)) for _ in range(rng.choice((32, 63, 64, 65)))) + "]")

    detect = ["", "   ", DM.DEMO_SOLANA_MINT, DM.DEMO_EVM_WALLET, DM.DEMO_EVM_WALLET.upper().replace("0X", "0x"),
              DM.DEMO_PHISHING_URL, "claim.moonwhisker.example/airdrop", "https://jup.ag", "$MOONPAW", "MOONPAW",
              "$CCAT", "ccat", "hello world!!", "javascript:alert(1)", "https://xn--pypal-4ve.com", "xn--pypal-4ve.com",
              "https://[::1]/", "[::1]", "1.2.3.4", "bit.ly/abc", "//example.com/x", "ftp://x.example", "USDC",
              "a", "ab", "$a", "abcdefghijklmno", "abcdefghijklmnop", "$ABCDEFGHIJKLMNO", "1abc", "abc-def",
              "phantom.app", "phantom.app:8443/claim", "  $bonk  ", "\u00a0$bonk\u00a0", "solana:abc",
              "mailto:help@example.com", "data:text/html,hi", "example.com?a=b", "example", "example.c",
              "0x" + "g" * 40, "0x" + "a" * 39, "0x" + "a" * 41, "0x" + "a" * 64, PHRASE12, WIF, SOLKEY, JSONKEY,
              HEXKEY, USDC, CCAT, "t.me/somegroup", "discord.gg/abc", "A1", "$1", "Bonk2", "\u00dfx", "\u0130abc",
              "Stra\u00dfe", "abc def.com", "abc/def", "a.b/c d", "[fe80::1]", "2001:db8::1", "::1", "localhost",
              "http://localhost:3000", "x.example#frag", "  ", "\t\n", "$", "$$CCAT", "claim now or lose it"]
    for _ in range(200):
        kind = rng.randrange(7)
        if kind == 0:
            detect.append(rnd_b58(rng, rng.choice((32, 40, 43, 44))))
        elif kind == 1:
            detect.append("0x" + "".join(rng.choice("0123456789abcdefABCDEF") for _ in range(rng.choice((39, 40, 41)))))
        elif kind == 2:
            detect.append(rng.choice(["", "$"]) + "".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789")
                                                          for _ in range(rng.randrange(1, 17))))
        elif kind == 3:
            detect.append(rng.choice(["https://", "http://", "", "www."]) + rng.choice(
                ["phantom", "jup", "claim", "xn--pypal-4ve", "ph" + CYR_A + "ntom"]) + rng.choice(
                [".app", ".com", ".example", ".io"]) + rng.choice(["", "/", "/claim", "/airdrop?x=1", ":8080"]))
        elif kind == 4:
            detect.append(" ".join(rng.choice(["hello", "claim", "your", "airdrop", "now"]) for _ in range(
                rng.randrange(1, 6))))
        elif kind == 5:
            detect.append(rng.choice(["javascript:", "data:", "vbscript:", "file:///"]) + "x" * rng.randrange(0, 5))
        else:
            detect.append(rng.choice(["", "$"]) + "".join(rng.choice("abcXYZ019-_$./") for _ in range(
                rng.randrange(0, 12))))

    defang = ["https://phish.example/claim", "http://phish.example/claim", "HTTPS://PHISH.EXAMPLE",
              "claim.moonwhisker.example", DM.DEMO_PHISHING_URL, "ftp://files.example/a", "javascript:alert(1)",
              "data:text/html,hi", "vbscript:msgbox", "//cdn.example/x", "see //cdn.example", 'go "//x.example"',
              "  bare.example/path  ", "hxxps://already.example", "not a url", "", "a.b", "xhttp://a.example",
              "http://a.example and https://b.example", "[::1]", "1.2.3.4", "mailto:a@b.c", "HTTP://A.EXAMPLE",
              "phish.example:8080/x", "phish.example?x=1", "phish.example#x", "\u00a0https://a.example"]
    for _ in range(60):
        defang.append(rng.choice(["", " ", "see ", "(", '"']) + rng.choice(
            ["https://", "http://", "ftp://", "//", "", "javascript:", "data:"]) + rng.choice(
            ["a.example", "ph" + CYR_A + "ntom.app", "bit.ly/x", "claim", "x"]) + rng.choice(["", "/claim", " "]))

    puny = ["", "-", "a", "maana-pta", "bcher-kva", "pypal-4ve", "phntom-claim-y9j", "fsqu00a", "0zwm56d", "zzzz",
            "99999999999999999999", "abc-", "-abc", "XN--", "!!", "a-b-c", "e1a", "hello-", "xn--", "\u00e9",
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"]
    for _ in range(150):
        puny.append("".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789-") for _ in range(rng.randrange(0, 14))))
    puny_labels = puny + ["xn--" + p for p in puny] + ["XN--Pypal-4ve", "phantom", "example"]

    ip = ["1.2.3.4", "127.0.0.1", "10.0.0.1", "0." + "0.0.0", "169.254.1.1", "172.16.0.1", "172.31.255.255", "172.32.0.1",
          "192.168.1.1", "198.18.0.1", "198.19.0.1", "100.64.0.1", "100.127.0.1", "100.128.0.1", "224.0.0.1",
          "255.255.255.255", "8.8.8.8", "256.1.1.1", "1.2.3", "1.2.3.4.5", "::1", "[::1]", "::",
          "::ffff:127.0.0.1", "::ffff:8.8.8.8", "fe80::1", "fc00::1", "fd12::1", "ff02::1", "2001:db8::1",
          "[2001:db8::1]", "2001:db8:0:0:0:0:0:1", "1:2:3:4:5:6:7:8", "1:2:3:4:5:6:7:8:9", "1::2::3", "::ffff:1.2.3",
          "fe80::1%eth0", "[fe80::1%25eth0]", "gggg::1", "12345::1", "1:2:3:4:5:6:7", "::ffff:c000:280",
          "0:0:0:0:0:ffff:192.168.0.1", "::192.168.0.1", "64:ff9b::1.2.3.4", "example.com", "", ":::", "1:", ":1"]
    for _ in range(80):
        ip.append(":".join(rng.choice(["", "1", "fe80", "ff", "0", "ffff", "abcd", "12345"]) for _ in range(
            rng.randrange(2, 9))))

    urls = [DM.DEMO_PHISHING_URL, "https://phantom.app", "https://phantom.app/", "http://phantom.app",
            "https://phanton.app/connect", "https://www.costcocat.com", "https://costcocat.com/claim",
            "https://jup.ag", "https://jup.ag.evil.example", "https://phantom-claim.example",
            "https://xn--pypal-4ve.com", "javascript:alert(1)", "data:text/html,<script>", "vbscript:x",
            "file:///etc/passwd", "blob:https://x.example/uuid", "about:blank", "https://[::1]/", "https://[::1",
            "https://[::ffff:127.0.0.1]/", "https://[fe80::1]/", "https://127.0.0.1/", "https://10.0.0.5/claim",
            "https://8.8.8.8/", "https://192.168.0.1", "http://169.254.169.254/", "https://100.64.0.1",
            "https://user:pw@evil.example/", "https://phantom.app@evil.example/", "https://evil.example/@phantom.app",
            "https://bit.ly/abc", "bit.ly/abc", "https://t.co/xyz", "https://sub.tinyurl.com/x",
            "https://localhost/", "https://app.localhost/", "https://printer.local/", "https://example.com:8443/",
            "https://example.com:443/", "http://example.com:80/", "http://example.com:8080/", "https://",
            "https://exa mple.com", "not a url", "", "   ", "claim.moonwhisker.example/airdrop",
            "//example.com/claim", "https://example.co.uk", "https://phantom.co.uk", "https://phantom-wallet.com",
            "https://phant0m.app", "https://ph4ntom.app", "https://metamask-login.example", "https://metam4sk.io",
            "https://uniswap.org", "https://app.uniswap.org", "https://raydium.io", "https://raydiurn.io",
            "https://solscan.io", "https://s0lscan.io", "https://solana.com", "https://explorer.solana.com",
            "https://jupiter.ag", "https://jup1ter.ag", "https://costcocat.com", "https://c0stcocat.com",
            "https://costco-cat.com", "https://wallet-connect.example", "https://verify-wallet.example",
            "https://seed.example", "https://unlock.example", "https://free-mint.example", "https://airdrop.example",
            "https://example.com/?next=claim", "https://example.com/CLAIM", "https://0x7f000001/",
            "https://2130706433/", "https://%41.example/", "https://a.b\\c", "https://EXAMPLE.com/Path",
            "https://\u4f8b\u5b50.\u6d4b\u8bd5/", "https://xn--fsqu00a.xn--0zwm56d/", "mailto:a@b.example",
            "https://a..b/", "https://xn--pypal-4ve.phantom.app", "https://phantom.app.xn--pypal-4ve.com",
            "https://jup.ag#claim", "https://example.com/a/../claim", "ftp://example.com/", "ws://example.com/",
            "https://[fe80::1%25eth0]/", "https://[v1.x]/", "https://a.com:99999/", "https://xn--/",
            "https://xn--a.com", "https://sub.phantom.com", "https://phantom.com.evil.example",
            "HTTPS://Phantom.App", "  https://phantom.app  ", "https://metamask.io", "https://rn-metamask.example"]
    brands = ["phantom", "jup", "jupiter", "uniswap", "metamask", "solscan", "solana", "raydium", "costcocat"]
    tlds = [".app", ".com", ".io", ".example", ".xyz", ".co.uk", ".ag", ".org"]
    for _ in range(700):
        b = rng.choice(brands)
        mut = rng.randrange(6)
        if mut == 0:
            name = b
        elif mut == 1:
            i = rng.randrange(len(b))
            name = b[:i] + rng.choice("01345xz-") + b[i + 1:]
        elif mut == 2:
            name = b.replace("a", CYR_A, 1) if "a" in b else b + "x"
        elif mut == 3:
            name = b + "-" + rng.choice(["claim", "airdrop", "login", "wallet", "support"])
        elif mut == 4:
            name = rng.choice(["claim-", "secure-", ""]) + b + rng.choice(["", "-verify"])
        else:
            name = "xn--" + b + "-" + rng.choice(["4ve", "y9j", "abc"])
        host = rng.choice(["", "www.", "app.", rng.choice(brands) + "."]) + name + rng.choice(tlds)
        urls.append(rng.choice(["https://", "http://", "", "https://user@", "//"]) + host + rng.choice(
            ["", "/", "/claim", "/airdrop", "?x=unlock", ":8443/", "#seed", "/verify-wallet"]))
    for _ in range(100):
        urls.append(rng.choice(["https://", "http://", ""]) + rng.choice(
            ["[", ""]) + ":".join(rng.choice(["", "1", "fe80", "ffff", "0"]) for _ in range(rng.randrange(2, 6)))
            + rng.choice(["]", ""]) + rng.choice(["", "/", "/claim"]))

    lev = [["", ""], ["a", ""], ["phantom", "phanton"], ["kitten", "sitting"], ["a" * 20, "b" * 3],
           ["costcocat", "c0stcocat"], [CYR_A, "a"]]
    for _ in range(60):
        lev.append(["".join(rng.choice("abc01") for _ in range(rng.randrange(0, 12))),
                    "".join(rng.choice("abc01") for _ in range(rng.randrange(0, 12)))])

    quick_inputs = list(detect) + list(urls[:120]) + [PHRASE12, WIF, SOLKEY, JSONKEY, HEXKEY, "", "  "]
    quick = []
    stamps = ["2026-12-23T05:31:00Z", "2026-01-01T00:00:00Z", "2026-12-31T23:59:59Z", "2026-07-04T12:05:09Z"]
    for i, s in enumerate(quick_inputs):
        quick.append([s, i % 3 == 0, stamps[i % len(stamps)]])
    for d in DM.DEMOS:
        quick.append([d["value"], True, stamps[0]])
        quick.append([d["value"], False, stamps[1]])

    card = []
    texts = ["", "short", "Costco Cat Safety Hub", QC.run_quick_check(DM.DEMO_PHISHING_URL)["kidSummary"],
             "a" * 200, "word " * 60, "  spaced   words  here ", "emoji \U0001F600\U0001F600 text " * 10,
             "https://ph" + CYR_A + "ntom-claim.example/free-airdrop", "x" * 64, "x" * 65, "abc..."]
    for t in texts:
        for m in (1, 3, 4, 10, 64, 78, 88):
            for l in (1, 2, 3):
                card.append([t, m, l])
    for _ in range(200):
        t = " ".join("".join(rng.choice("abcXYZ\U0001F600") for _ in range(rng.randrange(0, 15)))
                     for _ in range(rng.randrange(0, 20)))
        card.append([t, rng.randrange(1, 40), rng.randrange(1, 4)])

    paste = [["", "abc", None, None], ["hello", "X", 0, 0], ["hello", "X", 5, 5], ["hello", "X", 1, 3],
             ["hello", "X", 3, 1], ["hello", "", 2, 2], ["hello", "X", -1, 99], ["hello", "X", None, 2],
             ["hello", "X", 2, None], ["h\U0001F600o", "X", 1, 2]]

    time = stamps + ["2026-02-28T23:59:59Z", "2024-02-29T01:02:03Z", "2026-11-15T07:08:09.123Z"]

    return {"b58": b58, "enc": enc, "guardInputs": secrets, "detect": detect, "defang": defang, "puny": puny_labels,
            "ip": ip, "urls": urls, "lev": lev, "quick": quick, "card": card, "paste": paste, "time": time}


def _try(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        return {"thrown": type(e).__name__}


def splice_paste(current, pasted, start, end):
    from shub.jsutil import js_len, js_slice
    n = js_len(current)
    s = n if start is None else start
    e = n if end is None else end
    frm = max(0, min(s, e, n))
    to = max(0, min(max(s, e), n))
    return js_slice(current, 0, frm) + pasted + js_slice(current, to)


def python_outputs(c):
    out = {}
    out["b58"] = [_try(lambda s=s: [(lambda d: None if d is None else list(d))(B58.decode_base58(s)),
                                   B58.is_solana_pubkey(s), B58.is_solana_secret_key(s), B58.is_wif_private_key(s)])
                  for s in c["b58"]]
    out["enc"] = [_try(lambda a=a: B58.encode_base58(bytes(a))) for a in c["enc"]]
    out["guard"] = [_try(lambda s=s: SEC.detect_secret(s)) for s in c["guardInputs"]]
    out["detect"] = [_try(lambda s=s: DET.detect_input(s)) for s in c["detect"]]
    out["looksUrl"] = [_try(lambda s=s: DET.looks_like_url(s)) for s in c["detect"]]
    out["defang"] = [_try(lambda s=s: [DEF.defang_url(s), DEF.defang_for_display(s)]) for s in c["defang"]]
    out["puny"] = [_try(lambda s=s: [PUNY.decode_punycode(s), PUNY.decode_punycode_label(s)]) for s in c["puny"]]
    out["ip"] = [_try(lambda s=s: [IP.parse_ipv4(s), IP.parse_ipv6(s), IP.classify_ip_host(s)]) for s in c["ip"]]
    out["url"] = [_try(lambda s=s: UC.inspect_url(s)) for s in c["urls"]]
    out["urlParts"] = [_try(lambda s=s: [UC.original_hostname(s), UC.has_userinfo_at(s), UC.registrable(s)])
                       for s in c["urls"]]
    out["lev"] = [UC.levenshtein(a, b) for a, b in c["lev"]]

    def quick(s, demo, iso):
        when = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        r = QC.run_quick_check(s, demo, now=when)
        return None if r is None else {"r": r, "summary": QC.summarize_check(r)}

    out["quick"] = [_try(lambda s=s, d=d, i=i: quick(s, d, i)) for s, d, i in c["quick"]]
    out["card"] = [_try(lambda t=t, m=m, l=l: [CT.ellipsize(t, m), CT.wrap_card_lines(t, m, l)]) for t, m, l in c["card"]]
    out["paste"] = [_try(lambda c_=c_, p=p, a=a, b=b: splice_paste(c_, p, a, b)) for c_, p, a, b in c["paste"]]
    out["time"] = [_try(lambda iso=iso: QC.format_utc(datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))))
                   for iso in c["time"]]
    return json.loads(json.dumps(out))


def leaves(a, b, path, diffs):
    if isinstance(a, dict) and isinstance(b, dict):
        keys = set(a) | set(b)
        n = 0
        for k in sorted(keys):
            if k not in a or k not in b:
                diffs.append((path + "." + k, a.get(k, "<missing>"), b.get(k, "<missing>")))
                n += 1
            else:
                n += leaves(a[k], b[k], path + "." + k, diffs)
        return n
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            diffs.append((path + ".length", len(a), len(b)))
            return 1
        return sum(leaves(x, y, path + "[%d]" % i, diffs) for i, (x, y) in enumerate(zip(a, b, strict=True)))
    if a != b or type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
        diffs.append((path, a, b))
    return 1


def main():
    cases = build_cases()
    cpath = os.path.join(HERE, ".parity_cases.json")
    with open(cpath, "w", encoding="utf-8") as f:
        json.dump(cases, f)
    ref_dir = os.path.join(ROOT, "reference")
    proc = subprocess.run(  # noqa: S603,S607  # nosec B603 B607 - fixed local node command
        [(shutil.which("node") or "node"), "--import", os.path.join(ref_dir, "hooks", "register.mjs"), os.path.join(HERE, "parity_ref.mjs"),
         cpath],
        capture_output=True, text=True, cwd=ref_dir, timeout=600, check=False)
    if proc.returncode != 0:
        print("reference runner failed:", proc.stderr[-2000:])
        return 2
    ref = json.loads(proc.stdout)
    py = python_outputs(cases)
    groups = 0
    total = 0
    diffs = []
    for key in sorted(ref):
        r_list, p_list = ref[key], py[key]
        if len(r_list) != len(p_list):
            diffs.append((key + ".length", len(p_list), len(r_list)))
        for i, (p, r) in enumerate(zip(p_list, r_list, strict=True)):
            groups += 1
            d = []
            total += leaves(p, r, "%s[%d]" % (key, i), d)
            for item in d:
                src = cases.get({"guard": "guardInputs", "looksUrl": "detect", "urlParts": "urls"}.get(key) or key)
                diffs.append(item + (json.dumps(src[i], ensure_ascii=True)[:200] if src and i < len(src) else "",))
    os.remove(cpath)
    by_key = {}
    for d in diffs:
        k = d[0].split("[")[0]
        by_key[k] = by_key.get(k, 0) + 1
    print("PARITY: %d case groups, %d leaf values, %d mismatches" % (groups, total, len(diffs)))
    if diffs:
        print("mismatch groups:", by_key)
        for d in diffs:
            print("  ", d[0], "| py=", json.dumps(d[1], ensure_ascii=True)[:300], "| ts=",
                  json.dumps(d[2], ensure_ascii=True)[:300], "| in=", d[3] if len(d) > 3 else "")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())

"""Build parity inputs (deterministic) and compare the Python port with the Crypto First-Aid web TypeScript."""
import json
import os
import random  # noqa: S311  # nosec B311 - deterministic fixtures only
import subprocess  # nosec B404 - runs the local Node reference generator for parity
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from cfaid import report as RP  # noqa: E402
from cfaid import sanitize as Z  # noqa: E402
from cfaid import secrets as S  # noqa: E402
from cfaid import triage as T  # noqa: E402
from cfaid.base58 import encode_base58  # noqa: E402
from cfaid.bip39_english import BIP39_ENGLISH  # noqa: E402

WORDS = sorted(BIP39_ENGLISH)
SEED12 = " ".join(["abandon"] * 11 + ["about"])
FIELDS = ["address", "txHash", "url", "notes"]
CHAINS = [None, "solana", "ethereum", "base"]


def b58(rng, n):
    return encode_base58(bytes(rng.randrange(256) for _ in range(n)))


def secret_inputs():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures
    out = []

    def add(text, fields=FIELDS, chains=CHAINS):
        for f in fields:
            for c in chains:
                out.append({"text": text, "field": f, "chain": c})

    add(SEED12)
    add(" ".join(["abandon"] * 23 + ["art"]))
    add(" ".join(WORDS[i * 7 % 2048] for i in range(15)))
    add(" ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED12.split())))
    add("my seed phrase is " + SEED12 + " please help")
    add("I clicked a fake mint link and connected Phantom on Base.")
    add("abandon ability able about above absent absorb abstract absurd abuse access accident account")
    add("the wallet was drained after I signed something on a fake site and now funds keep leaving it")
    add("5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ")
    add("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi")
    add("-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " MIIEvQ " + "-" * 5 + "END PRIVATE KEY" + "-" * 5)
    add(json.dumps(list(range(64))))
    add(json.dumps({"secretKey": list(range(64))}))
    add('{"mnemonic": "%s"}' % SEED12)
    add("private key: " + SEED12)
    for _ in range(40):
        add(b58(rng, 64), fields=["txHash", "notes", "address"])
    for _ in range(20):
        add(b58(rng, 32), fields=["address", "txHash"])
    for _ in range(20):
        h = "".join(rng.choice("0123456789abcdef") for _ in range(64))
        add(h, fields=["txHash", "notes"])
        add("0x" + h, fields=["txHash", "notes", "address"])
    for _ in range(20):
        add("0x" + "".join(rng.choice("0123456789abcdef") for _ in range(40)), fields=["address"])
    for _ in range(30):
        n = rng.randrange(12, 30)
        ws = [rng.choice(WORDS) if rng.random() < 0.85 else rng.choice(["hello", "wallet", "scam", "drained"])
              for _ in range(n)]
        add(" ".join(ws), fields=["notes", "address"])
    for _ in range(10):
        add("tx " + b58(rng, 64) + " moved funds", fields=["txHash", "notes"])
    add("")
    add("   ")
    return out


def paste_inputs():
    rng = random.Random(7)  # noqa: S311  # nosec B311 - deterministic fixtures
    out = []
    for pasted in [SEED12, b58(rng, 64), "0x" + "a" * 64, "hello"]:
        for current in ["", "note: ", SEED12[:20]]:
            for f in FIELDS:
                for c in ["solana", "ethereum", "base"]:
                    out.append({"pasted": pasted, "current": current, "field": f, "chain": c})
    return out


def sanitize_inputs():
    rng = random.Random(99)  # noqa: S311  # nosec B311 - deterministic fixtures
    base = ["evil.example/path", "javascript:alert(1)", "https://evil.example/path#frag", "http://user:pw@evil.example/",
            "HTTPS://EVIL.example/A B", "https://evil.example:8443/x?y=1#z", "ftp://x.example", "https://evil.example",
            "//evil.example/x", "evil.example", "http://[bad", "https://ex ample.com", "", "   ",
            "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48\u202e", "hello\u0000world", "https://evil.example:443/a",
            "http://evil.example:80", "https://user@evil.example", "data:text/html,hi", "https:evil.example",
            "https:/evil.example/x", "https:\\\\evil.example\\x", "mailto:a@b.c", "https://evil.example/?a=b c",
            "x" * 600, "  spaced   words  ", "https://xn--fsq.example/", "http://[::1]:8080/x", "https://evil.example/%zz"]
    for _ in range(60):
        chars = "abcXYZ019:/.-_?#@% &=+\u00e9\u202e\t"
        base.append("".join(rng.choice(chars) for _ in range(rng.randrange(0, 60))))
    return base


def report_inputs():
    out = []
    logs = [
        {"chain": "ethereum", "incident": "signed", "address": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
         "txHash": "0x" + "b" * 64, "scammerUrl": "https://example-phish.test/claim",
         "notes": "Signed a permit after a Discord DM."},
        {"chain": "solana", "incident": "seed", "address": "", "txHash": "", "scammerUrl": "", "notes": SEED12},
        {"chain": "base", "incident": "clicked", "address": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48\u202e",
         "txHash": "", "scammerUrl": "javascript:alert(1)", "notes": "hello\u0000world"},
        {"chain": "solana", "incident": "draining", "address": "BF89zRfake", "txHash": encode_base58(bytes([5] * 64)),
         "scammerUrl": "claim.example", "notes": ""},
        {"chain": "ethereum", "incident": "draining", "address": "", "txHash": "c" * 64, "scammerUrl": "",
         "notes": "x"},
    ]
    for lg in logs:
        for checked in ([], ["s1", "s2"], ["c1", "k3", "d2"]):
            out.append({"log": lg, "checked": checked})
    return out


def build_inputs():
    return {"secret": secret_inputs(), "paste": paste_inputs(),
            "progress": [{"done": d, "total": t} for t in range(0, 9) for d in range(0, 11)],
            "sanitize": sanitize_inputs(), "report": report_inputs()}


def reference(inputs):
    fd, path = tempfile.mkstemp(prefix="cfa_parity_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(inputs, f)
        cmd = ["node", "--experimental-strip-types", "--no-warnings", "--import",
               os.path.join(ROOT, "reference", "hooks", "register.mjs"),
               os.path.join(HERE, "parity_ref.mjs"), path]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)  # nosec B603 B607 - fixed local command  # noqa: S603
        if res.returncode != 0:
            raise RuntimeError("reference failed: " + res.stderr[-2000:])
        return json.loads(res.stdout)
    finally:
        os.remove(path)


def compare():
    inputs = build_inputs()
    ref = reference(inputs)
    mism = []
    total = 0
    for c, want in zip(inputs["secret"], ref["secret"], strict=True):
        total += 1
        got = (S.detect_secret(c["text"], c["field"], c["chain"]) or {}).get("kind")
        if got != want:
            mism.append(("secret", c, want, got))
    for c, want in zip(inputs["paste"], ref["paste"], strict=True):
        total += 1
        got = S.paste_contains_secret(c["pasted"], c["current"], c["field"], c["chain"])
        if got != want:
            mism.append(("paste", c, want, got))
    total += 1
    if T.all_triage_plans() != ref["plans"]:
        mism.append(("plans", None, ref["plans"], T.all_triage_plans()))
    for c, want in zip(inputs["progress"], ref["progress"], strict=True):
        total += 1
        got = [T.progress_label(c["done"], c["total"]), T.progress_percent(c["done"], c["total"])]
        if got != want:
            mism.append(("progress", c, want, got))
    for c, want in zip(inputs["sanitize"], ref["sanitize"], strict=True):
        total += 1
        got = {"address": Z.sanitize_address(c), "txHash": Z.sanitize_tx_hash(c), "url": Z.sanitize_url(c),
               "notes": Z.sanitize_notes(c), "plain": Z.strip_unsafe_chars(c)}
        if got != want:
            mism.append(("sanitize", c, want, got))
    import datetime
    fixed = datetime.datetime(2026, 12, 25, 12, 0, 0, tzinfo=datetime.timezone.utc)
    for c, want, wl in zip(inputs["report"], ref["report"], ref["logsecret"], strict=True):
        total += 1
        try:
            got = {"ok": True, "text": RP.format_incident_report(c["log"], c["checked"], now=fixed)}
        except ValueError as e:
            got = {"ok": False, "error": str(e)}
        if got["ok"] and want["ok"]:
            # The timestamp is "now" in both; compare everything else.
            import re
            strip = lambda s: re.sub(r"Recorded at: \S+", "Recorded at: X", s)  # noqa: E731
            same = strip(got["text"]) == strip(want["text"])
        else:
            same = got == want
        if not same:
            mism.append(("report", c, want, got))
        total += 1
        gl = [RP.log_contains_secret(c["log"]), RP.sanitize_log(c["log"])]
        if gl != wl:
            mism.append(("logsecret", c, wl, gl))
    return total, mism


if __name__ == "__main__":
    n, m = compare()
    print("parity comparisons:", n, "mismatches:", len(m))
    for x in m[:15]:
        print(json.dumps(x, ensure_ascii=False, default=str)[:600])

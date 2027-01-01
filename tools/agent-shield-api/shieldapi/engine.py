"""Agent Shield engine: one thin layer over the existing Costco Cat safety modules.

No safety logic is re-implemented here. Each function calls the module that already powers the
Telegram command, then returns a JSON-safe dict:
  Receipts Ledger   /workspace/tools/receipts-ledger   (rledger.query, read-only DB connection)
  Ask Costco Cat    /workspace/tools/ask-costco-cat    (askcc.engine)
  Fake Bot Detector /workspace/tools/fake-bot-detector (fbd.analyze)
  .SOL Name Check   /workspace/tools/sol-name-check    (snc.check)
  Stablecoin Peg    /workspace/tools/stable-peg        (speg.check)
  Lend Health       /workspace/tools/lend-health       (lh.check + lh.guard, refuses secrets before any network call)

Every entry point runs the secret-input guard first, so seed phrases, private keys and keypair
files are refused before any lookup or network call and are never echoed back or logged.
"""
import datetime
import os
import re
import sys

TOOLS = os.environ.get("COSTCO_CAT_TOOLS_DIR") or "/workspace/tools"
MODULE_DIRS = {
    "receipts_ledger": os.path.join(TOOLS, "receipts-ledger"),
    "ask_costco_cat": os.path.join(TOOLS, "ask-costco-cat"),
    "fake_bot_detector": os.path.join(TOOLS, "fake-bot-detector"),
    "sol_name_check": os.path.join(TOOLS, "sol-name-check"),
    "stable_peg": os.path.join(TOOLS, "stable-peg"),
    "lend_health": os.path.join(TOOLS, "lend-health"),
}
for _d in MODULE_DIRS.values():
    if _d not in sys.path:
        sys.path.insert(0, _d)

from rledger import db as RD  # noqa: E402
from rledger import query as RQ  # noqa: E402
from askcc import engine as ASK  # noqa: E402
from fbd import analyze as FBD  # noqa: E402
from snc.check import check as snc_check  # noqa: E402
from speg import check as SPEG  # noqa: E402
from lh import check as LH  # noqa: E402
from lh import guard as LHG  # noqa: E402

VERSION = "1.0.0"
DB_PATH = os.environ.get("RECEIPTS_LEDGER_DB") or os.path.join(MODULE_DIRS["receipts_ledger"], "data", "receipts_ledger.db")
NFA = "Paper research from saved public data, not financial advice. NFA. DYOR."

MAX_HANDLE = 64
MAX_TOKEN_QUERY = 64
MAX_QUESTION = 500
MAX_BOTCHECK = 4000
MAX_SOLNAME = 200
MAX_PEG = 80
MAX_WALLET = 2000

REFUSAL_TEXT = ("That looks like a seed phrase or private key. It was refused before any lookup, and it was not "
                  "saved, repeated, or sent anywhere. Never share recovery words or private keys with anyone, "
                  "including bots and APIs.")

# Extra secret shapes on top of the guards the tools already ship.
_KEYPAIR_JSON_RE = re.compile(r"(?i)\"?(secret_?key|private_?key|keypair)\"?\s*[:=]")
_MNEMONIC_LABEL_RE = re.compile(r"(?i)\b(seed phrase|recovery phrase|mnemonic)\b\s*[:=]")


class ShieldError(Exception):
    """An error that is safe to show to the caller. status is the HTTP status."""

    def __init__(self, status, code, message):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message


def looks_secret(text):
    """True when text looks like a seed phrase, private key or keypair. Reuses the Ask and Lend Health guards."""
    raw = str(text or "")
    if not raw.strip():
        return False
    if ASK.refused_secret(raw):
        return True
    if (LHG.looks_like_json_keypair(raw) or LHG.looks_like_hex_secret(raw) or LHG.looks_like_base58_secret(raw)
            or LHG.looks_like_seed_phrase(raw)):
        return True
    if _KEYPAIR_JSON_RE.search(raw) or _MNEMONIC_LABEL_RE.search(raw):
        return True
    # A seed phrase hidden inside a longer sentence: any run of 12+ short words.
    words = re.findall(r"[A-Za-z]+", raw)
    run = 0
    for w in words:
        run = run + 1 if 3 <= len(w) <= 8 else 0
        if run >= 12:
            return True
    return False


def refuse_if_secret(text):
    if looks_secret(text):
        raise ShieldError(400, "secret_input_refused", REFUSAL_TEXT)


def _clean(value, limit):
    s = str(value or "").strip()
    refuse_if_secret(s)   # check secrets before the length cap so a long key is still reported as refused
    if len(s) > limit:
        raise ShieldError(400, "input_too_long", "Input is longer than %d characters." % limit)
    if any(ord(c) < 0x20 and c not in "\n\t\r" for c in s):
        raise ShieldError(400, "bad_input", "Input contains control characters.")
    return s


def jsonable(obj):
    """Make module results JSON-safe (sets, tuples, bytes, datetimes, unknown objects)."""
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, bytes):
        return obj.hex()
    if isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    if isinstance(obj, float) and (obj != obj or obj in (float("inf"), float("-inf"))):
        return None
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


def _ledger():
    try:
        return RD.connect(DB_PATH, readonly=True)
    except Exception:
        raise ShieldError(503, "ledger_unavailable", "The Receipts Ledger is not available right now.") from None


def loaded_modules():
    out = {}
    for name, path in MODULE_DIRS.items():
        out[name] = os.path.isdir(path)
    out["ledger_db"] = os.path.exists(DB_PATH)
    return out


def health():
    mods = loaded_modules()
    stats = None
    status = "ok"
    if mods["ledger_db"]:
        try:
            conn = _ledger()
            try:
                stats = RQ.stats(conn)
            finally:
                conn.close()
        except ShieldError:
            status = "degraded"
    else:
        status = "degraded"
    if not all(mods.values()):
        status = "degraded"
    return {"ok": status == "ok", "status": status, "service": "costco-cat-agent-shield", "version": VERSION,
            "read_only": True, "modules": mods, "ledger": stats,
            "endpoints": [e["path"] for e in ENDPOINTS], "nfa": NFA}


def caller(handle):
    h = _clean(handle, MAX_HANDLE)
    refuse_if_secret(h)
    if not h:
        raise ShieldError(400, "missing_input", "Give an X handle, for example /v1/caller/belemradio.")
    norm = RQ.norm_handle(h)
    if not norm:
        raise ShieldError(400, "bad_handle", "That is not a valid X handle.")
    conn = _ledger()
    try:
        d = RQ.get_caller_summary(conn, norm)
    finally:
        conn.close()
    found = bool(d and d.get("found"))
    return {"ok": True, "tool": "receipts_ledger", "query": norm, "found": found,
            "caller": jsonable(d) if d else None,
            "note": None if found else "No record in the ledger. No record does not mean safe or unsafe.", "nfa": NFA}


def token(query):
    q = _clean(query, MAX_TOKEN_QUERY)
    refuse_if_secret(q)
    if not q:
        raise ShieldError(400, "missing_input", "Give a $TICKER or a contract address.")
    conn = _ledger()
    try:
        d = RQ.get_token_receipts(conn, q)
        matches = RQ.resolve_token(conn, q)
    finally:
        conn.close()
    found = bool(d and d.get("found"))
    return {"ok": True, "tool": "receipts_ledger", "query": q.lstrip("$"), "found": found,
            "matching_mints": matches[:10], "receipts": jsonable(d) if d else None,
            "note": None if found else "No record in the ledger. No record does not mean safe or unsafe.", "nfa": NFA}


def ask(question):
    q = _clean(question, MAX_QUESTION)
    refuse_if_secret(q)
    if not q:
        raise ShieldError(400, "missing_input", "Give a question in ?q=, for example ?q=is belemradio reliable?")
    conn = _ledger()
    try:
        intent = ASK.parse(q, conn)
        kind = intent.get("intent")
        data = {"intent": kind}
        if kind == "secret":
            raise ShieldError(400, "secret_input_refused", REFUSAL_TEXT)
        if kind == "caller":
            data["caller"] = RQ.get_caller_summary(conn, intent["query"])
        elif kind == "token":
            data["token"] = RQ.get_token_receipts(conn, intent["query"])
        elif kind == "both":
            data["caller"] = RQ.get_caller_summary(conn, intent["caller"])
            data["token"] = RQ.get_token_receipts(conn, intent["token"])
        elif kind == "day":
            data["receipts_of_day"] = RQ.receipts_of_day(conn)
        elif kind == "board":
            bkind = intent.get("kind") or "risk"
            data["board"] = bkind
            data["rows"] = (RQ.get_top_risk_callers(conn, 10, 2) if bkind == "risk"
                            else RQ.leaderboard(conn, bkind, 10, 2))
        elif kind == "stats":
            data["stats"] = RQ.stats(conn)
    finally:
        conn.close()
    text = ASK.answer(q, DB_PATH)
    return {"ok": True, "tool": "ask_costco_cat", "question": q, "answer": text, "data": jsonable(data), "nfa": NFA}


def botcheck(text, fetch=True):
    if not isinstance(text, str):
        raise ShieldError(400, "bad_input", 'Send JSON like {"input": "..."}.')
    s = _clean(text, MAX_BOTCHECK)
    refuse_if_secret(s)
    if not s:
        raise ShieldError(400, "missing_input", 'Send JSON like {"input": "guaranteed 10% daily AI trading bot"}.')
    res = FBD.check(s, fetch=bool(fetch), log=False)
    if not res.get("ok"):
        raise ShieldError(400, "bad_input", "Nothing to check.")
    return {"ok": True, "tool": "fake_bot_detector", "result": jsonable(res), "nfa": NFA}


def solname(value, lookalikes=True):
    s = _clean(value, MAX_SOLNAME)
    refuse_if_secret(s)
    if not s:
        raise ShieldError(400, "missing_input", "Give a .sol name or a public wallet address.")
    res = snc_check(s, lookalikes=bool(lookalikes))
    if not res.get("ok") and res.get("kind") == "invalid":
        raise ShieldError(400, "bad_input", "That is not a valid .sol name or wallet address.")
    return {"ok": bool(res.get("ok")), "tool": "sol_name_check", "result": jsonable(res), "nfa": NFA}


def peg(value="", copies=True):
    s = _clean(value, MAX_PEG)
    refuse_if_secret(s)
    if s.lower() in SPEG.OVERVIEW_WORDS:
        res = SPEG.overview()
        return {"ok": bool(res.get("ok")), "tool": "stable_peg", "kind": "overview", "result": jsonable(res), "nfa": NFA}
    res = SPEG.check(s, copies=bool(copies))
    if res.get("kind") == "invalid":
        raise ShieldError(400, "bad_input", "That is not a stablecoin ticker or mint address.")
    return {"ok": bool(res.get("ok")), "tool": "stable_peg", "kind": res.get("kind"), "result": jsonable(res), "nfa": NFA}


def lendhealth(wallet):
    s = _clean(wallet, MAX_WALLET)
    inspected = LHG.inspect_wallet_input(s)   # refuses seeds / private keys / keypairs before any network call
    if not inspected["ok"]:
        code = "secret_input_refused" if inspected.get("refused_private") else ("missing_input" if not s else "bad_wallet")
        msg = REFUSAL_TEXT if inspected.get("refused_private") else inspected["reason"]
        raise ShieldError(400, code, msg)
    res = LH.check(inspected["wallet"])
    if res.get("status") == "bad_input":
        raise ShieldError(400, "bad_wallet", res.get("reason") or "Bad wallet input.")
    return {"ok": res.get("status") in ("ok", "no_borrows"), "tool": "lend_health", "result": jsonable(res), "nfa": NFA}


# ---------------------------------------------------------------- combined check (Telegram /shield <input>)
_URL_RE = re.compile(r"(?i)(https?://|www\.|t\.me/|github\.com/)")
_PITCH_RE = re.compile(r"(?i)\b(bot|trading|profit|daily|returns?|ai|arbitrage|signals?|guaranteed|passive)\b")


def classify(text):
    s = str(text or "").strip()
    if not s:
        return "status"
    if looks_secret(s):
        return "secret"
    if _URL_RE.search(s) or len(s.split()) >= 4 or _PITCH_RE.search(s):
        return "botcheck"
    low = s.lower().lstrip("$")
    if low.endswith(".sol") or low.endswith(".sns"):
        return "solname"
    if s.startswith("@") or s.startswith("$"):
        return "ledger"
    if LHG.is_solana_public_key(s):
        return "wallet"
    if low.upper() in SPEG.C.BY_SYMBOL or low.upper() in getattr(SPEG.C, "ALIASES", {}):
        return "peg"
    if s.endswith("?"):
        return "ask"
    return "ledger"


def combined(text, fetch=True):
    """Route one input to the right safety check. Returns (kind, payload dict)."""
    kind = classify(text)
    s = str(text or "").strip()
    if kind == "status":
        return kind, health()
    if kind == "secret":
        raise ShieldError(400, "secret_input_refused", REFUSAL_TEXT)
    if kind == "botcheck":
        return kind, botcheck(s, fetch=fetch)
    if kind == "solname":
        return kind, solname(s)
    if kind == "wallet":
        out = {"solname": solname(s, lookalikes=False), "lendhealth": lendhealth(s)}
        return kind, out
    if kind == "peg":
        return kind, peg(s)
    if kind == "ask":
        return kind, ask(s)
    # ledger: try caller first, then token
    if s.startswith("$"):
        return "token", token(s)
    h = s.lstrip("@")
    try:
        c = caller(h)
    except ShieldError:
        c = None
    if c and c["found"]:
        return "caller", c
    t = token(s)
    if t["found"]:
        return "token", t
    if c:
        return "caller", c
    return "token", t


ENDPOINTS = [
    {"method": "GET", "path": "/health"},
    {"method": "GET", "path": "/v1/caller/{handle}"},
    {"method": "GET", "path": "/v1/token/{query}"},
    {"method": "GET", "path": "/v1/ask?q={question}"},
    {"method": "POST", "path": "/v1/botcheck"},
    {"method": "GET", "path": "/v1/solname/{name_or_wallet}"},
    {"method": "GET", "path": "/v1/peg"},
    {"method": "GET", "path": "/v1/peg/{ticker_or_mint}"},
    {"method": "GET", "path": "/v1/lendhealth/{public_wallet}"},
    {"method": "GET", "path": "/openapi.json"},
]

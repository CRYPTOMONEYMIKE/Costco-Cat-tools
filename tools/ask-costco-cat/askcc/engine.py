"""Ask Costco Cat: plain-language questions answered only from the Receipts Ledger.

Read-only. No network calls. No language model. If the ledger has no record, the answer says so
instead of guessing.
"""
import os
import re
import sys

LEDGER_DIR = os.environ.get("RECEIPTS_LEDGER_DIR") or "/workspace/tools/receipts-ledger"
if LEDGER_DIR not in sys.path:
    sys.path.insert(0, LEDGER_DIR)

from rledger import db as RD  # noqa: E402
from rledger import fmt as RF  # noqa: E402
from rledger import query as RQ  # noqa: E402

DB_PATH = os.environ.get("RECEIPTS_LEDGER_DB") or os.path.join(LEDGER_DIR, "data", "receipts_ledger.db")

NFA = RF.NFA
MINT_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
AT_RE = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z0-9_]{2,15})")
XURL_RE = re.compile(r"(?i)(?:https?://)?(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{2,15})")
DOLLAR_RE = re.compile(r"\$([A-Za-z][A-Za-z0-9]{0,15})")
WORD_RE = re.compile(r"[A-Za-z0-9_]{2,32}")
HEXKEY_RE = re.compile(r"(?i)\b(?:0x)?[0-9a-f]{64}\b")
B58_SECRET_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{80,90}(?![1-9A-HJ-NP-Za-km-z])")

STOP = {
    "the", "a", "an", "is", "are", "was", "were", "did", "do", "does", "who", "what", "which",
    "how", "many", "of", "to", "for", "on", "in", "at", "and", "or", "my", "me", "this", "that",
    "token", "coin", "caller", "callers", "account", "handle", "about", "tell", "show", "please",
    "reliable", "legit", "safe", "rug", "rugged", "history", "record", "track", "scorecard",
    "receipts", "receipt", "called", "pushed", "shilled", "happened", "crash", "crashed",
    "today", "daily", "stats", "ledger", "risk", "riskiest", "worst", "highest", "leaderboard",
    "ask", "costco", "cat", "can", "you", "i", "it", "its", "their", "they", "them", "with",
    "from", "after", "before", "any", "all", "top", "list", "give", "know", "check",
}

DAY_RE = re.compile(r"(?i)\b(receipts of the day|today'?s receipts|daily receipts|what happened today)\b")
STATS_RE = re.compile(r"(?i)\b(how many (calls|callers|tokens)|ledger stats|stats|how big is the ledger)\b")
CRASH_BOARD_RE = re.compile(r"(?i)\b(worst crash|crash rates?|most crashes)\b")
RISK_BOARD_RE = re.compile(r"(?i)\b(riskiest|highest[- ]risk|worst callers|most dangerous|leaderboard|top risk)\b")
TOKEN_INTENT_RE = re.compile(r"(?i)\b(who called|who pushed|who shilled|what happened to|receipts for|receipts on)\b")
CALLER_INTENT_RE = re.compile(r"(?i)\b(track record|reliable|legit|scorecard|history of|caller)\b")
HELP_RE = re.compile(r"(?i)^(help|usage|\?)$")


def usage():
    return (
        "\U0001F431 ASK COSTCO CAT\n\n"
        "Ask a plain question about a saved caller or token. Answers come only from the Receipts Ledger.\n\n"
        "\u2022 /ask is belemradio reliable?\n"
        "\u2022 /ask what happened to $PQC\n"
        "\u2022 /ask who called $PQC\n"
        "\u2022 /ask who are the riskiest callers?\n"
        "\u2022 /ask receipts of the day\n"
        "\u2022 /ask how many calls are logged?\n\n"
        "You can paste an X handle, a $TICKER, or a contract address. "
        "No record does not mean safe or unsafe. Never paste a seed phrase.\n\n"
        + NFA
    )


def _seed_like(text):
    words = re.findall(r"[A-Za-z]+", text or "")
    if len(words) in (12, 15, 18, 21, 24) and all(3 <= len(w) <= 8 for w in words):
        return True
    return False


def refused_secret(text):
    raw = text or ""
    if _seed_like(raw):
        return True
    if HEXKEY_RE.search(raw) or B58_SECRET_RE.search(raw):
        return True
    if re.search(r'(?i)"?(secretKey|privateKey|keypair)"?\s*:', raw):
        return True
    return False


def _known_handles(conn):
    return {r[0].lower(): r[0] for r in conn.execute("SELECT handle FROM callers")}


def _known_tickers(conn):
    found = set()
    for sql in ("SELECT DISTINCT ticker FROM calls WHERE ticker IS NOT NULL AND ticker != ''",
                "SELECT DISTINCT ticker FROM tokens WHERE ticker IS NOT NULL AND ticker != ''"):
        for (t,) in conn.execute(sql):
            if t:
                found.add(str(t).lstrip("$").lower())
    return found


def parse(question, conn):
    """Return an intent dict. Does not include the raw question when a secret was refused."""
    q = (question or "").strip()
    if not q or HELP_RE.match(q):
        return {"intent": "help"}
    if refused_secret(q):
        return {"intent": "secret"}

    mints = MINT_RE.findall(q)
    handles = []
    for h in AT_RE.findall(q) + XURL_RE.findall(q):
        if h.lower() not in {x.lower() for x in handles}:
            handles.append(h)
    dollars = DOLLAR_RE.findall(q)

    known_h = _known_handles(conn)
    known_t = _known_tickers(conn)
    words = WORD_RE.findall(q)

    if not handles:
        for w in words:
            if w.lower() in known_h and w.lower() not in STOP:
                handles.append(known_h[w.lower()])
                break

    tickers = list(dollars)
    token_cue = bool(TOKEN_INTENT_RE.search(q) or re.search(r"(?i)\b(token|coin|ticker|contract|happened|receipts)\b", q))
    content = [w for w in words if w.lower() not in STOP]
    if not tickers and not mints:
        for w in words:
            wl = w.lower()
            if wl in STOP or wl in known_h:
                continue
            if wl not in known_t:
                continue
            # A bare word is a ticker only when it is written in caps, the question is about a token,
            # or it is the only content word. Otherwise ordinary words like "vague" get mistaken for tickers.
            if w.isupper() or token_cue or len(content) == 1:
                tickers.append(w)
                break

    token_q = mints[0] if mints else (tickers[0] if tickers else None)
    caller_q = handles[0] if handles else None

    if caller_q and token_q:
        if TOKEN_INTENT_RE.search(q) and not CALLER_INTENT_RE.search(q):
            return {"intent": "token", "query": token_q}
        if CALLER_INTENT_RE.search(q) and not TOKEN_INTENT_RE.search(q):
            return {"intent": "caller", "query": caller_q}
        return {"intent": "both", "caller": caller_q, "token": token_q}
    if token_q:
        return {"intent": "token", "query": token_q}
    if caller_q:
        return {"intent": "caller", "query": caller_q}
    if DAY_RE.search(q):
        return {"intent": "day"}
    if CRASH_BOARD_RE.search(q):
        return {"intent": "board", "kind": "crashes"}
    if RISK_BOARD_RE.search(q):
        return {"intent": "board", "kind": "risk"}
    if STATS_RE.search(q):
        return {"intent": "stats"}

    leftovers = [w for w in words if w.lower() not in STOP]
    if len(leftovers) == 1:
        w = leftovers[0]
        if w.lower() in known_h:
            return {"intent": "caller", "query": known_h[w.lower()]}
        if w.lower() in known_t:
            return {"intent": "token", "query": w}
    return {"intent": "unknown"}


def _header(kind):
    return "\U0001F431 ASK COSTCO CAT \u00B7 " + kind


def answer(question, db_path=None):
    """Answer a question from the ledger. Returns label-safe plain text."""
    conn = RD.connect(db_path or DB_PATH, readonly=True)
    try:
        intent = parse(question, conn)
        kind = intent["intent"]
        if kind == "help":
            return RF.safe(usage())
        if kind == "secret":
            return RF.safe(
                "\U0001F431 ASK COSTCO CAT\n\n"
                "That looks like a seed phrase or private key. It was not saved, repeated, or looked up. "
                "Never share recovery words or private keys with anyone, including bots.\n\n" + NFA
            )
        if kind == "caller":
            body = RF.caller_card(RQ.get_caller_summary(conn, intent["query"]))
            return RF.safe(_header("caller") + "\n\n" + body)
        if kind == "token":
            body = RF.receipts_card(RQ.get_token_receipts(conn, intent["query"]))
            return RF.safe(_header("token") + "\n\n" + body)
        if kind == "both":
            c = RF.caller_card(RQ.get_caller_summary(conn, intent["caller"]))
            t = RF.receipts_card(RQ.get_token_receipts(conn, intent["token"]))
            return RF.safe(_header("caller and token") + "\n\n" + c + "\n\n" + t)
        if kind == "day":
            return RF.safe(_header("receipts of the day") + "\n\n" + RF.receipts_of_day_text(RQ.receipts_of_day(conn)))
        if kind == "board":
            bkind = intent.get("kind") or "risk"
            title = "Worst crash rates in the ledger" if bkind == "crashes" else "Highest-risk callers in the ledger"
            rows = RQ.get_top_risk_callers(conn, 10, 2) if bkind == "risk" else RQ.leaderboard(conn, bkind, 10, 2)
            return RF.safe(_header("leaderboard") + "\n\n" + RF.leaderboard_text(rows, title=title))
        if kind == "stats":
            s = RQ.stats(conn)
            text = (
                _header("ledger size") + "\n\n"
                "Logged calls: %s\nCallers: %s\nTokens: %s\nCoordinated-push clusters: %s\n"
                "Post-crash gain claims: %s\nRed Flag tokens: %s\n\n%s"
                % (s.get("calls"), s.get("callers"), s.get("tokens"), s.get("clusters"),
                   s.get("post_crash_claims"), s.get("redflag_tokens"), NFA)
            )
            return RF.safe(text)
        return RF.safe(
            _header("not sure") + "\n\n"
            "I can only answer from saved receipts, and I couldn't tell which caller or token you meant.\n\n"
            + usage()
        )
    finally:
        conn.close()

#!/usr/bin/env python3
"""/shield [input] (alias /agentshield) for the Costco Cat group (Dec 25 2026).

Agent Shield API, Phase 3 of the Crypto Safety & Reputation Engine. Read-only.
  /shield            -> Agent Shield status (local API up or down) and the safety checks it offers
  /shield <input>    -> quick combined safety check: the input is routed to the right Costco Cat tool
                        (.sol name -> .SOL Name Check, wallet -> .SOL reverse + Lend Health,
                         stablecoin ticker -> Stablecoin Peg, link/pitch -> Bot Detector,
                         @caller / $TICKER -> Receipts Ledger, question -> Ask Costco Cat)

Uses /workspace/tools/agent-shield-api/shieldapi/engine.py, which calls the existing tool modules.
Label-safe: callers named without @, CAs truncated, no links, NFA footer.
Seed phrases and private keys are refused before any lookup and never echoed or logged.
Config: config.json -> "agent_shield": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Edit live, no restart.
"""
import json
import os
import sys
import threading
import time
import http.client

HERE = os.path.dirname(os.path.abspath(__file__))
SHIELD_DIR = os.environ.get("AGENT_SHIELD_DIR") or "/workspace/tools/agent-shield-api"
if SHIELD_DIR not in sys.path:
    sys.path.insert(0, SHIELD_DIR)
from shieldapi import engine as E  # noqa: E402

TOOLS = E.TOOLS
for _d in (os.path.join(TOOLS, "receipts-ledger"), os.path.join(TOOLS, "sol-name-check"),
           os.path.join(TOOLS, "stable-peg"), os.path.join(TOOLS, "lend-health"),
           os.path.join(TOOLS, "fake-bot-detector")):
    if _d not in sys.path:
        sys.path.insert(0, _d)
from rledger import fmt as RF  # noqa: E402
from snc import fmt as SF  # noqa: E402
from speg import fmt as PF  # noqa: E402
from lh import fmt as LF  # noqa: E402
from fbd import fmt as BF  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20}
COMMANDS = ("shield", "agentshield")
MENU_BUTTON = {"text": "\U0001F6E1\uFE0F Agent Shield (/shield)", "callback_data": "shield:how"}
SYNC = False
NFA = "Paper research from saved public data, not financial advice. NFA. DYOR."
API_PORT = int(os.environ.get("AGENT_SHIELD_PORT") or 8795)
_cool = {}
_lock = threading.Lock()


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("agent_shield") or {})
    except Exception as e:
        sys.stderr.write("agent_shield config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS


def _cooldown(key, seconds):
    now = time.time()
    with _lock:
        if now - _cool.get(key, 0) < seconds:
            return True
        _cool[key] = now
        if len(_cool) > 5000:
            for k in sorted(_cool, key=_cool.get)[:2500]:
                _cool.pop(k, None)
    return False


def api_status():
    """'running' if the local Agent Shield API answers /health, else 'not running'. Local only."""
    try:
        conn = http.client.HTTPConnection("127.0.0.1", API_PORT, timeout=2)
        try:
            conn.request("GET", "/health")
            r = conn.getresponse()
            d = json.loads(r.read(20000).decode("utf-8"))
        finally:
            conn.close()
        return "running" if d.get("service") == "costco-cat-agent-shield" else "not running"
    except Exception:
        return "not running"


def usage_text(check_api=True):
    h = E.health()
    led = h.get("ledger") or {}
    api = api_status() if check_api else "local only"
    lines = [
        "\U0001F6E1\uFE0F AGENT SHIELD \u00B7 Costco Cat safety engine (Phase 3)",
        "",
        "Status: engine %s \u00B7 local API %s \u00B7 version %s \u00B7 read-only" % (h.get("status"), api, E.VERSION),
        "Receipts Ledger: %s calls \u00B7 %s callers \u00B7 %s tokens" % (led.get("calls", "?"), led.get("callers", "?"),
                                                                     led.get("tokens", "?")),
        "",
        "Quick combined safety check: type /shield then what you want checked.",
        "\u2022 /shield @caller \u2014 caller track record",
        "\u2022 /shield $TICKER \u2014 who pushed a token and how it ended",
        "\u2022 /shield name.sol \u2014 which wallet a .sol name pays + lookalikes",
        "\u2022 /shield <public wallet> \u2014 its .sol name + Jupiter Lend loan health",
        "\u2022 /shield USDC \u2014 stablecoin peg check (USDC, USDT, PYUSD...)",
        "\u2022 /shield <link or bot pitch> \u2014 trading-bot scam risk score",
        "\u2022 /shield is belemradio reliable? \u2014 plain question to Ask Costco Cat",
        "",
        "For apps, bots and AI agents (local JSON API):",
        "/health \u00B7 /v1/caller/{handle} \u00B7 /v1/token/{query} \u00B7 /v1/ask?q=",
        "/v1/botcheck (POST) \u00B7 /v1/solname/{name} \u00B7 /v1/peg[/{ticker}] \u00B7 /v1/lendhealth/{wallet} \u00B7 /openapi.json",
        "",
        "Never paste a seed phrase or private key. Public addresses only.",
        "",
        NFA,
    ]
    return RF.safe("\n".join(lines))


def _secret_text():
    return RF.safe("\U0001F6E1\uFE0F AGENT SHIELD\n\n" + E.REFUSAL_TEXT + "\n\n" + NFA)


def build(rest):
    rest = (rest or "").strip()[:2000]
    if not rest:
        return usage_text()
    try:
        kind, out = E.combined(rest, fetch=bool(cfg().get("fetch", True)))
    except E.ShieldError as e:
        if e.code == "secret_input_refused":
            return _secret_text()
        return RF.safe("\U0001F6E1\uFE0F AGENT SHIELD\n\n" + e.message + "\n\nType /shield to see what it can check.\n\n" + NFA)
    head = "\U0001F6E1\uFE0F AGENT SHIELD \u00B7 "
    if kind == "botcheck":
        text = head + "bot check\n\n" + BF.render(out["result"])
    elif kind == "solname":
        text = head + ".sol name check\n\n" + SF.render(out["result"])
    elif kind == "peg":
        r = out["result"]
        text = head + "stablecoin peg\n\n" + (PF.render_overview(r) if r.get("kind") == "overview" else PF.render(r))
    elif kind == "wallet":
        text = (head + "wallet check\n\n" + SF.render(out["solname"]["result"]) + "\n\n"
                + LF.render(out["lendhealth"]["result"]))
    elif kind == "ask":
        text = head + "question\n\n" + out["answer"]
    elif kind == "caller":
        c = out.get("caller") or {}
        body = RF.caller_card(c) if out.get("found") else (
            "No record for %s in the Receipts Ledger. No record does not mean safe or unsafe." % out.get("query"))
        text = head + "caller\n\n" + body
    elif kind == "token":
        t = out.get("receipts") or {}
        body = RF.receipts_card(t) if out.get("found") else (
            "No record for %s in the Receipts Ledger. No record does not mean safe or unsafe." % out.get("query"))
        text = head + "token\n\n" + body
    else:
        text = usage_text()
    text = RF.safe(text)
    return text[:4000] + "\n\n" + NFA if len(text) > 4096 else text


def _work(B, msg, cmd, rest, tid):
    try:
        text = build(rest)
    except Exception as e:
        # Log only the error type: the pasted text may be sensitive and is never logged.
        B.log("agent_shield_error", error=B.redact(type(e).__name__))
        text = "\U0001F6E1\uFE0F Couldn't run the Agent Shield check right now. Please try again shortly. " + NFA
    B.send(text, "command:/%s" % cmd, reply_to=msg.get("message_id"), thread=tid)


def on_command(B, st, msg, cmd, rest):
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged(msg)):
        return False
    uid = (msg.get("from") or {}).get("id") or 0
    if _cooldown("user:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        B.log("command_cooldown", cmd=cmd, key="agent_shield")
        return True
    tid = B.msg_thread(msg)
    if SYNC:
        _work(B, msg, cmd, rest, tid)
    else:
        threading.Thread(target=_work, args=(B, msg, cmd, rest, tid), daemon=True).start()
    return True


def on_menu_callback(B, cb):
    try:
        B.act("answerCallbackQuery", "shield_menu_ack", callback_query_id=cb.get("id"),
              text="Type /shield, or /shield then what you want checked")
    except Exception:
        sys.stderr.write("agent_shield: could not answer menu tap\n")
    m = mode()
    if m == "off" or (m == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    msg = cb.get("message") or {}
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /shield ", "copy_text": {"text": "/shield "}}]]}
    B.send(usage_text(), "command:/shield:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


if __name__ == "__main__":
    print(build(" ".join(sys.argv[1:])) if len(sys.argv) >= 2 else usage_text())

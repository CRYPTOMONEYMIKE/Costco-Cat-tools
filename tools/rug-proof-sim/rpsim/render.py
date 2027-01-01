"""Telegram text rendering for Rug-Proof Simulator. Plain text only (bot.send has no parse mode).
Label-safe: no @ mentions and no clickable links in answers."""
from .data import MISSIONS, MISSION_COUNT
from .engine import current_mission, selected_choice, summary
from .scoring import progress_label, score_from_answers
from .share import format_share_text

ICON = "\U0001F3AE"
NFA = "NFA \u00b7 Research aid only."
LETTERS = "ABCD"
TONE = {"warn": "\u26A0\uFE0F", "danger": "\U0001F6A8", "ok": "\u2705"}
RANK_ICON = {"Rug-Proof Legend": "\U0001F3C6", "Sharp Scout": "\U0001F50E", "Needs More Drills": "\U0001F4DA"}


def label_safe(text):
    """Break @ mentions and bare domains so Telegram does not turn fictional text into mentions or links."""
    s = str(text)
    s = s.replace("@", "@\u2060")
    for tld in (".example", ".com", ".app", ".io", ".xyz", ".net", ".org"):
        s = s.replace(tld, ".\u2060" + tld[1:])
    return s


def usage():
    lines = [
        ICON + " Rug-Proof Simulator: a 10-mission crypto-safety practice game.",
        "",
        "Every mission is a FICTIONAL SIMULATION (fake popup, approval, token, chat or link). Pick the safest move",
        "with the A / B / C / D buttons and get a plain-English reason plus a Pro Rule after each choice.",
        "",
        "How to play:",
        "1. Type /rugsim and tap \u25B6\uFE0F Start Mission 1",
        "2. Tap A, B, C or D (or type /rugsim a, /rugsim b ...)",
        "3. Tap Next mission, and at the end see your first-try Safety Score, rank and certificate badge",
        "",
        "Ranks: 9-10 Rug-Proof Legend \u00b7 6-8 Sharp Scout \u00b7 0-5 Needs More Drills",
        "Other commands: /rugsim start \u00b7 /rugsim next \u00b7 /rugsim retry \u00b7 /rugsim restart \u00b7 /rugsim share",
        "\u00b7 /rugsim cert \u00b7 /rugsim name <display name> (sets the name on your badge, max 24 characters)",
        "Alias: /rugproof",
        "",
        "No wallet, no live tokens, no network calls. Never type a seed phrase or private key anywhere.",
        NFA + " Not affiliated with Costco Wholesale.",
    ]
    return "\n".join(lines)


def welcome():
    lines = [ICON + " Rug-Proof Simulator: Start the 10-mission bootcamp", "FICTIONAL SIMULATION \u00b7 " + NFA, "",
             "Each card is a labeled fictional simulation: a fake popup, approval prompt, token snapshot, chat, or URL.",
             "Pick the safest move. You will get a plain-English reason and a one-line Pro Rule.", ""]
    for m in MISSIONS:
        lines.append("%d. %s" % (m["id"], m["title"]))
    lines += ["", "Tap \u25B6\uFE0F Start Mission 1 below."]
    return "\n".join(lines)


def _bar(done, total):
    filled = int(round(10 * done / max(1, total)))
    return "\u25B0" * filled + "\u25B1" * (10 - filled)


def hud(state):
    mission = current_mission(state)
    score = score_from_answers(state["answers"])
    if state["drillMode"]:
        progress = "Drill %d of %d" % (state["queueIndex"] + 1, len(state["queue"]))
        done = state["queueIndex"] + 1
        total = len(state["queue"])
    else:
        progress = progress_label(mission["id"] if mission else 1)
        done = mission["id"] if mission else 1
        total = MISSION_COUNT
    tag = " \u00b7 RETRY DRILL" if state["drillMode"] else ""
    return "%s %s\nSafety Score %d/%d \u00b7 Streak %s \u00b7 FICTIONAL SIMULATION%s" % (
        _bar(done, total), progress, score, MISSION_COUNT, state["streak"], tag)


def mission_text(state):
    m = current_mission(state)
    card = m["card"]
    lines = [hud(state), "", "Mission %d: %s" % (m["id"], m["title"]), label_safe(m["scenario"]), "",
             "\u2014 " + label_safe(card["eyebrow"]) + " \u2014", label_safe(card["title"]), label_safe(card["body"])]
    for f in card["facts"]:
        icon = TONE.get(f.get("tone") or "neutral", "\u2022")
        lines.append("%s %s: %s" % (icon, label_safe(f["label"]), label_safe(f["value"])))
    if card.get("footnote"):
        lines.append("\U0001F4A1 " + label_safe(card["footnote"]))
    lines += ["", "\u2753 " + label_safe(m["prompt"]), ""]
    for i, c in enumerate(m["choices"]):
        lines.append("%s) %s" % (LETTERS[i], label_safe(c["label"])))
    lines += ["", "Tap your answer below."]
    return "\n".join(lines)


def feedback_text(state):
    m = current_mission(state)
    c = selected_choice(state)
    safe = bool(c and c.get("correct"))
    last = state["queueIndex"] >= len(state["queue"]) - 1
    lines = [hud(state), "",
             ("\u2705 Safe choice" if safe else "\u274C Dangerous choice"),
             "That move holds." if safe else "That move gets wallets drained.",
             "",
             label_safe(c["feedback"]) if c else "",
             "",
             "\U0001F4CC Pro Rule: " + label_safe(m["proRule"]),
             "",
             "Tap " + ("See results" if last else "Next mission") + " below."]
    return "\n".join(lines)


def results_text(state, handle):
    s = summary(state)
    lines = [ICON + " Bootcamp complete \u00b7 FICTIONAL SIMULATION", "",
             "First-try Safety Score: %d/%d" % (s["score"], s["total"]),
             "Rank: %s %s" % (RANK_ICON.get(s["rank"], ""), s["rank"])]
    if s["recovered"] > 0:
        lines.append("Drill recoveries: %d. Rank stays tied to the first-try score." % s["recovered"])
    if s["firstMisses"]:
        titles = {m["id"]: m["title"] for m in MISSIONS}
        lines.append("First-try misses: " + ", ".join("%d (%s)" % (i, titles.get(i, "")) for i in s["firstMisses"]))
    lines.append("")
    if s["missed"]:
        lines.append("Still missed: " + ", ".join(str(i) for i in s["missed"]) + ". Tap Retry missed missions to drill them.")
    elif s["firstMisses"]:
        lines.append("Every miss was recovered in drills.")
    else:
        lines.append("Perfect run. Every mission was safe on the first try.")
    lines += ["", "Badge name: " + label_safe(handle) + "  (change it with /rugsim name <display name>)",
              "", NFA + " Educational simulation with fictional tokens and sites."]
    return "\n".join(lines)


def share_text(state, handle):
    s = summary(state)
    return format_share_text(handle, s["score"], s["total"], s["rank"])


def blocked():
    return ("\U0001F6D1 That looks like a seed phrase or private key, so I did not use it. Never share those with "
            "anyone, anywhere. If you pasted a real one, move funds to a new wallet. Rug-Proof Simulator never needs "
            "a wallet, seed phrase or key. Type /rugsim to play. " + NFA)


def no_game():
    return ICON + " You have no game running. Type /rugsim to start the 10-mission bootcamp."

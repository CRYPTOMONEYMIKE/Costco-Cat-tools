#!/usr/bin/env python3
"""Full-audit tool pause switch (Jan 1 2027). A tool named in fullaudit_paused.json {"paused": [...]} answers
with a short 'paused for a safety fix' message instead of running. Missing / unreadable file = nothing paused."""
import json
import os

_P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fullaudit_paused.json")
MSG = "This check is paused for a safety fix and will be back soon."


def paused(name):
    try:
        with open(_P, encoding="utf-8") as f:
            return name in (json.load(f).get("paused") or [])
    except Exception:  # noqa: BLE001 - a broken switch file must never stop a tool
        return False

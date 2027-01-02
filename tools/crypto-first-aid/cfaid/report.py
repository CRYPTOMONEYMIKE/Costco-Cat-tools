"""Incident report (port of crypto-first-aid web src/report.ts)."""
import datetime

from .copy import (AFFILIATION_LINE, ANTI_RECOVERY_BANNER, APP_NAME, CHAIN_LABEL, INCIDENT_LABEL, NFA_LINE,
                   SITE_LINE)
from .sanitize import sanitize_address, sanitize_notes, sanitize_tx_hash, sanitize_url
from .secrets import is_secret_paste
from .triage import get_triage_plan


def utc_timestamp(date=None):
    d = date or datetime.datetime.now(datetime.timezone.utc)
    d = d.astimezone(datetime.timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S") + "Z"


def empty_log(chain, incident):
    return {"chain": chain, "incident": incident, "address": "", "txHash": "", "scammerUrl": "", "notes": ""}


def sanitize_log(log):
    return {
        "chain": log["chain"],
        "incident": log["incident"],
        "address": sanitize_address(log.get("address") or ""),
        "txHash": sanitize_tx_hash(log.get("txHash") or ""),
        "scammerUrl": sanitize_url(log.get("scammerUrl") or ""),
        "notes": sanitize_notes(log.get("notes") or ""),
    }


def log_contains_secret(log):
    return (is_secret_paste(log.get("address") or "", "address", log["chain"])
            or is_secret_paste(log.get("txHash") or "", "txHash", log["chain"])
            or is_secret_paste(log.get("scammerUrl") or "", "url", log["chain"])
            or is_secret_paste(log.get("notes") or "", "notes", log["chain"]))


def format_incident_report(log, checked_ids, now=None):
    clean = sanitize_log(log)
    if log_contains_secret(clean) or log_contains_secret(log):
        raise ValueError("Refusing to format a report that still contains a secret.")
    plan = get_triage_plan(clean["chain"], clean["incident"])
    checked = set(checked_ids)
    lines = [
        APP_NAME,
        NFA_LINE,
        AFFILIATION_LINE,
        "",
        "Chain: " + CHAIN_LABEL[clean["chain"]],
        "Incident: " + INCIDENT_LABEL[clean["incident"]],
        "Compromised public address: " + (clean["address"] or "(not provided)"),
        "Transaction hash: " + (clean["txHash"] or "(not provided)"),
        "Scammer URL: " + (clean["scammerUrl"] or "(not provided)"),
        "Notes: " + (clean["notes"] or "(none)"),
        "Recorded at: " + utc_timestamp(now),
        "",
        "Action checklist:",
    ]
    for index, step in enumerate(plan["steps"]):
        mark = "[x]" if step["id"] in checked else "[ ]"
        lines.append("%s %d. %s" % (mark, index + 1, step["title"]))
    lines += [
        "",
        ANTI_RECOVERY_BANNER,
        "This report is for an exchange support ticket, IC3/Chainabuse, or personal records.",
        SITE_LINE,
    ]
    return "\n".join(lines)

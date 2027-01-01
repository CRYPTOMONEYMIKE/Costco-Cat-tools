"""Port of src/lib/quickcheck.ts (Safety Hub web app)."""
import datetime

from .defang import defang_for_display
from .detect import detect_input
from .urlcheck import inspect_url

OFFICIAL_CCAT_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def format_utc(when=None):
    """Port of src/lib/time.ts formatUtc. when: aware/naive datetime (UTC) or None for now."""
    d = when if when is not None else datetime.datetime.now(datetime.timezone.utc)
    if d.tzinfo is not None:
        d = d.astimezone(datetime.timezone.utc)
    return "%d %s %d, %02d:%02d:%02d UTC" % (d.day, MONTHS[d.month - 1], d.year, d.hour, d.minute, d.second)


def run_quick_check(raw, fictional_demo=False, now=None):
    detected = detect_input(raw)
    if detected["kind"] in ("empty", "secret"):
        return None
    checked_at = format_utc(now)

    if detected["kind"] == "url":
        url = inspect_url(detected["normalized"])
        return {
            "detected": detected, "fictionalDemo": bool(fictional_demo), "checkedAt": checked_at,
            "verdict": url["verdict"] if url["verdict"] != "LOOKS_LOCAL_OK" else "INFO",
            "kidSummary": url["kidSummary"], "routeLabel": "Phishing Link & Fake Airdrop X-Ray", "tool": "xray",
            "displayValue": url["defanged"],
            "bullets": [f["title"] + ": " + f["detail"] for f in url["findings"]],
            "technical": url["technical"], "url": url,
        }

    if detected["kind"] == "solana":
        official = detected["normalized"] == OFFICIAL_CCAT_CA
        return {
            "detected": detected, "fictionalDemo": bool(fictional_demo), "checkedAt": checked_at, "verdict": "INFO",
            "kidSummary": ("This matches the official Costco Cat contract listed on costcocat.com. Still open a full "
                           "scorecard before you trade.") if official else
                          ("This is a Solana address shape. It might be a token mint or a wallet. The hub did not look "
                           "it up on the internet."),
            "routeLabel": "Copycat check + Rug-Check Scorecard" if official else "15-Second Rug-Check Scorecard",
            "tool": "copycat" if official else "rug-check",
            "displayValue": detected["normalized"],
            "bullets": [
                "Format: valid Solana base58 public key (32 bytes).",
                "This hub stays local, so mint authority, freeze authority, and holders are not fetched here.",
                "Open the live Rug-Check Scorecard for a full Solana token read.",
                "If this is a wallet, use Wallet Radar next. Never paste a secret key.",
            ],
            "technical": ["Decoded length: 32 bytes", "Routed as: " + detected["label"], "Network: none"],
        }

    if detected["kind"] == "evm":
        return {
            "detected": detected, "fictionalDemo": bool(fictional_demo), "checkedAt": checked_at, "verdict": "INFO",
            "kidSummary": "This is a public 0x wallet shape. You can share a public address. You must never share the "
                          "private key that controls it.",
            "routeLabel": "Wallet Radar (Solana + EVM)", "tool": "wallet", "displayValue": detected["normalized"],
            "bullets": [
                "Format: 0x plus 40 hex characters.",
                "Wallet Radar is read-only: look at leftover delegates and unlimited approvals.",
                "This hub does not connect to MetaMask or any other wallet.",
                "If a site asks you to \u201cverify\u201d this wallet by signing, stop.",
            ],
            "technical": ["EVM address length: 20 bytes", "Network: none"],
        }

    if detected["kind"] == "ticker":
        ticker = detected["normalized"]
        return {
            "detected": detected, "fictionalDemo": bool(fictional_demo), "checkedAt": checked_at, "verdict": "CAUTION",
            "kidSummary": "$" + ticker + " is only a nickname. Many coins can use the same ticker. Find the contract "
                          "address on the official website.",
            "routeLabel": "Copycat & Serial-Rugger Radar", "tool": "copycat", "displayValue": "$" + ticker,
            "bullets": [
                "Tickers are not unique on Solana or EVM chains.",
                "Ask for the full contract address, then compare it with the official site.",
                ("Official Costco Cat contract: " + OFFICIAL_CCAT_CA) if ticker == "CCAT" else
                "If two coins share a ticker, the contract address is the only ID that matters.",
                "Copycat Radar looks for clone names and reused creator patterns.",
            ],
            "technical": ["Normalized ticker: " + ticker, "Network: none"],
        }

    return {
        "detected": detected, "fictionalDemo": bool(fictional_demo), "checkedAt": checked_at, "verdict": "CAUTION",
        "kidSummary": "The hub could not tell what this is. Try a Solana CA, a 0x wallet, a $TICKER, or a URL.",
        "routeLabel": "Pick a tool below", "tool": None, "displayValue": detected["normalized"],
        "bullets": ["Unknown shapes are not sent anywhere.", "Check the 30-second checklist if you feel rushed."],
        "technical": ["Detector: unknown"],
    }


def summarize_check(result):
    demo = "FICTIONAL DEMO\n" if result["fictionalDemo"] else ""
    dv = result["displayValue"]
    lines = [
        "Costco Cat Safety Hub",
        demo + "Checked: " + result["checkedAt"],
        "Input: " + (defang_for_display(dv) if dv.startswith("http") else dv),
        "Detected: " + result["detected"]["label"],
        "Verdict: " + result["verdict"],
        result["kidSummary"],
    ] + ["\u2022 " + b for b in result["bullets"]] + [
        "NFA \u00b7 Research aid only",
        "Not affiliated with Costco Wholesale.",
    ]
    return "\n".join(line for line in lines if line)

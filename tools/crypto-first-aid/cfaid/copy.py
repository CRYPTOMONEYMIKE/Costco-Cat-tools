"""User-facing copy (port of crypto-first-aid web src/copy.ts)."""

APP_NAME = "Costco Cat Crypto First-Aid Emergency Kit"
APP_SHORT = "Crypto First-Aid"
NFA_LINE = "NFA \u00b7 Research aid only"
AFFILIATION_LINE = "Not affiliated with Costco Wholesale."
SITE_LINE = "costcocat.com"

ANTI_RECOVERY_BANNER = ("Nobody in DMs can reverse a blockchain transaction \u2014 anyone offering paid recovery "
                        "is a second scam.")

STOP_WARNING = ("That looked like a seed phrase or private key. The field was cleared immediately. Never paste a seed "
                "phrase, private key, WIF, or JSON keypair into this incident log or any website, chat, or form.")

SOLANA_TX_NOTE = "Paste a Solana transaction signature only. Never paste an exported Phantom or Solflare private key."

URL_INVALID_NOTE = "That URL was cleared. Use a plain http or https scammer site URL, with no login details."

PRIVACY_LINE = ("Read-only and local-only. This page never connects a wallet, never sends a transaction, and never "
                "makes a network call. Incident notes stay in this browser tab.")

CHAIN_LABEL = {"solana": "Solana", "ethereum": "Ethereum", "base": "Base"}

INCIDENT_LABEL = {
    "clicked": "I clicked a suspicious link / connected my wallet",
    "signed": "I signed an unknown approval or transaction",
    "draining": "Funds are actively leaving my wallet right now",
    "seed": "I accidentally typed or pasted my seed phrase / private key",
}

FOOTER_LINKS = [
    {"label": "costcocat.com", "href": "https://costcocat.com"},
    {"label": "Safety Hub", "href": "https://safety-hub.apps.grok.bot"},
    {"label": "Rug-Check", "href": "https://rug-check.apps.grok.bot"},
    {"label": "Launch Radar", "href": "https://launch-radar.apps.grok.bot"},
]

REPORT_DESTINATIONS = [
    {"label": "Chainabuse", "href": "https://www.chainabuse.com"},
    {"label": "IC3", "href": "https://www.ic3.gov"},
    {"label": "revoke.cash", "href": "https://revoke.cash"},
]

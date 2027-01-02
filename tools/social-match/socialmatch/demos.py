"""Offline demo reports for Social Links Match Check (made-up data, no network lookup)."""
from . import scan

DEMO_ORDER = ["match", "mismatch", "community", "no-socials", "post-link", "metadata-unreachable"]
DEMO_BLURB = {
    "match": "the coin, Jupiter and DexScreener all point to the same X account and website",
    "mismatch": "different places show different X accounts (CLAUDIA-style)",
    "community": "one place lists an X community while another lists a profile",
    "no-socials": "no X account or website is listed anywhere",
    "post-link": "the on-chain link is a post, but it is from the same X account",
    "metadata-unreachable": "the coin's metadata file could not be read, so no green verdict",
}
MINT = "DemoCoinMint1111111111111111111111111111111"


def _src(x=(), web=(), tg=()):
    raw = [("twitter", v) for v in x] + [("website", v) for v in web] + [("telegram", v) for v in tg]
    return scan.source_links(raw)


def demo_report(demo_id):
    read = {"onchain": True, "jupiter": True, "dexscreener": True, "geckoterminal": True}
    status = "ok"
    links = {}
    name, sym = "Demo Coin", "DEMO"
    if demo_id == "match":
        links = {"onchain": _src(["https://x.com/democoin"], ["https://democoin.fun"]),
                 "jupiter": _src(["https://twitter.com/DemoCoin"], ["https://www.democoin.fun/"]),
                 "dexscreener": _src(["https://x.com/democoin"], ["https://democoin.fun"], ["https://t.me/democoin"]),
                 "geckoterminal": _src(["democoin"], ["https://democoin.fun"])}
    elif demo_id == "mismatch":
        name, sym = "Demo Claudia", "DCLAUDIA"
        links = {"onchain": _src(["https://x.com/i/status/2107646349873463492"], ["https://github.com/demo-maker"]),
                 "jupiter": _src(["https://x.com/demo_popstar"], ["https://demo.gallery"]),
                 "dexscreener": _src(["https://x.com/demo_popstar", "https://x.com/soldemo_"], ["https://demo.gallery"]),
                 "geckoterminal": _src(["https://x.com/soldemo_"], ["https://demo.gallery"])}
    elif demo_id == "community":
        links = {"onchain": _src(["https://x.com/i/communities/2038854012578173030"]),
                 "jupiter": _src(["https://x.com/i/communities/2038854012578173030"]),
                 "dexscreener": _src(["https://x.com/demodev"], ["https://demo-trader.app"]),
                 "geckoterminal": _src()}
    elif demo_id == "no-socials":
        links = {k: _src() for k in scan.SRC_ORDER}
    elif demo_id == "post-link":
        links = {"onchain": _src(["https://x.com/demogoat/status/1870000000000000001?s=20"], ["https://demogoat.fun"]),
                 "jupiter": _src(["https://twitter.com/demogoat/status/1870000000000000001"], ["https://demogoat.fun"]),
                 "dexscreener": _src(["https://x.com/demogoat"], ["https://demogoat.fun"]),
                 "geckoterminal": _src([], ["https://demogoat.fun"])}
    elif demo_id == "metadata-unreachable":
        read["onchain"] = False
        status = "failed"
        links = {"onchain": _src(),
                 "jupiter": _src(["https://x.com/demojeesus"], ["https://demojeesus.org"]),
                 "dexscreener": _src(["https://x.com/demojeesus"], ["https://demojeesus.org"]),
                 "geckoterminal": _src(["https://x.com/demojeesus"], ["https://demojeesus.org"])}
    else:
        raise KeyError(demo_id)
    rep = {"mint": MINT, "input": MINT, "pasted_pair": None, "ticker": None, "program": "spl",
           "metadata_found": True, "metadata_standard": "Metaplex", "name": name, "symbol": sym,
           "uri": "https://example.invalid/demo.json", "uri_storage": "web", "json_status": status,
           "links_by_source": links, "source_read": read, "stock": False, "cached": False, "notes": [],
           "main_pair": "DemoPoolAddr1111111111111111111111111111111", "main_dex": "pumpswap"}
    if not read["onchain"]:
        rep["onchain_problem"] = "metadata"
    return scan.decide(rep)

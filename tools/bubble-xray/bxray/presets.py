"""Faithful port of the bubble-xray web app src/lib/presets.ts (samples + offline simulated bundled cluster)."""
import datetime

from .clusters import analyze_holders
from .dexscreener import summarize_dex_market

LIVE_JUP_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
LIVE_USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
DEMO_BUNDLE_MINT = "DemoBundle1111111111111111111111111111111"

PRESETS = [
    {"id": "live-jup", "label": "Live JUP", "hint": "Scan Jupiter from live free APIs", "mint": LIVE_JUP_MINT, "live": True},
    {"id": "live-usdc", "label": "Live USDC", "hint": "Scan USD Coin from live free APIs", "mint": LIVE_USDC_MINT, "live": True},
    {"id": "demo-bundle", "label": "Simulated bundled cluster", "hint": "Offline lesson: many wallets, one linked group",
     "mint": DEMO_BUNDLE_MINT, "live": False},
]


def _h(address, owner, pct, ui, insider):
    return {"address": address, "owner": owner, "pct": pct, "uiAmount": ui, "insider": insider}


DEMO_HOLDERS = [
    _h("PoolTokn111111111111111111111111111111111", "RaydiumPool111111111111111111111111111111", 11.4, 114_000_000, False),
    _h("BundA11111111111111111111111111111111111", "BundOwnA11111111111111111111111111111111", 16.8, 168_000_000, True),
    _h("BundB11111111111111111111111111111111111", "BundOwnB11111111111111111111111111111111", 9.6, 96_000_000, True),
    _h("LockTokn11111111111111111111111111111111", "StreamLock1111111111111111111111111111111", 6.2, 62_000_000, False),
    _h("BundC11111111111111111111111111111111111", "BundOwnC11111111111111111111111111111111", 7.1, 71_000_000, True),
    _h("ReguA11111111111111111111111111111111111", "RegOwnA111111111111111111111111111111111", 4.8, 48_000_000, False),
    _h("BundD11111111111111111111111111111111111", "BundOwnD11111111111111111111111111111111", 4.4, 44_000_000, True),
    _h("SideA11111111111111111111111111111111111", "SideOwnA11111111111111111111111111111111", 3.9, 39_000_000, True),
    _h("ReguB11111111111111111111111111111111111", "RegOwnB111111111111111111111111111111111", 3.3, 33_000_000, False),
    _h("SideB11111111111111111111111111111111111", "SideOwnB11111111111111111111111111111111", 2.7, 27_000_000, True),
    _h("ReguC11111111111111111111111111111111111", "RegOwnC111111111111111111111111111111111", 2.4, 24_000_000, False),
    _h("ExchTokn11111111111111111111111111111111", "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM", 2.2, 22_000_000, False),
    _h("ReguD11111111111111111111111111111111111", "RegOwnD111111111111111111111111111111111", 1.9, 19_000_000, False),
    _h("ReguE11111111111111111111111111111111111", "RegOwnE111111111111111111111111111111111", 1.6, 16_000_000, False),
    _h("ReguF11111111111111111111111111111111111", "RegOwnF111111111111111111111111111111111", 1.4, 14_000_000, False),
    _h("ReguG11111111111111111111111111111111111", "RegOwnG111111111111111111111111111111111", 1.2, 12_000_000, False),
    _h("ReguH11111111111111111111111111111111111", "RegOwnH111111111111111111111111111111111", 1.1, 11_000_000, False),
    _h("ReguI11111111111111111111111111111111111", "RegOwnI111111111111111111111111111111111", 0.9, 9_000_000, False),
    _h("ReguJ11111111111111111111111111111111111", "RegOwnJ111111111111111111111111111111111", 0.8, 8_000_000, False),
    _h("BurnTokn11111111111111111111111111111111", "1nc1nerator11111111111111111111111111111111", 0.7, 7_000_000, False),
]

DEMO_REPORT = {
    "mint": DEMO_BUNDLE_MINT,
    "token": {"supply": 1_000_000_000_000_000, "decimals": 6},
    "tokenMeta": {"name": "Sample Bundle Token", "symbol": "BUNDLE"},
    "fileMeta": {"name": "Sample Bundle Token", "symbol": "BUNDLE"},
    "topHolders": DEMO_HOLDERS,
    "knownAccounts": {
        "RaydiumPool111111111111111111111111111111": {"name": "Raydium Pool", "type": "AMM"},
        "StreamLock1111111111111111111111111111111": {"name": "Streamflow Vault", "type": "LOCKER"},
    },
    "risks": [
        {"name": "High holder concentration", "level": "warn",
         "description": "A few wallets hold a large share of supply.", "score": 2500},
        {"name": "Linked holder cluster", "level": "danger",
         "description": "Several top wallets transferred tokens to each other.", "score": 4000},
    ],
    "score": 8200,
    "score_normalised": 61,
    "totalHolders": 1284,
    "price": 0.0042,
    "totalMarketLiquidity": 186000,
    "markets": [],
    "lockers": {},
}


def _n(i, holdings):
    return {"id": i, "participant": True, "holdings": holdings}


def _l(a, b):
    return {"source": a, "target": b}


A = "BundOwnA11111111111111111111111111111111"
B = "BundOwnB11111111111111111111111111111111"
C = "BundOwnC11111111111111111111111111111111"
D = "BundOwnD11111111111111111111111111111111"
SA = "SideOwnA11111111111111111111111111111111"
SB = "SideOwnB11111111111111111111111111111111"

DEMO_GRAPH = [
    {"net_id": "demo-main-bundle", "network_type": "transfer",
     "nodes": [_n(A, 168_000_000_000_000), _n(B, 96_000_000_000_000), _n(C, 71_000_000_000_000), _n(D, 44_000_000_000_000)],
     "links": [_l(A, B), _l(B, C), _l(C, D), _l(A, D)]},
    {"net_id": "demo-side-bundle", "network_type": "transfer",
     "nodes": [_n(SA, 39_000_000_000_000), _n(SB, 27_000_000_000_000)],
     "links": [_l(SA, SB)]},
]

DEMO_DEX = {
    "pairs": [
        {"chainId": "solana", "dexId": "raydium", "pairAddress": "DemoPair111111111111111111111111111111111",
         "baseToken": {"address": DEMO_BUNDLE_MINT, "name": "Sample Bundle Token", "symbol": "BUNDLE"},
         "quoteToken": {"address": LIVE_USDC_MINT, "name": "USD Coin", "symbol": "USDC"},
         "priceUsd": "0.0042", "liquidity": {"usd": 186000}, "marketCap": 4_200_000, "fdv": 4_200_000,
         "volume": {"h24": 91000}},
        {"chainId": "solana", "dexId": "orca", "pairAddress": "UnrelatedPair1111111111111111111111111111",
         "baseToken": {"address": LIVE_JUP_MINT, "name": "Jupiter", "symbol": "JUP"},
         "quoteToken": {"address": DEMO_BUNDLE_MINT, "name": "Sample Bundle Token", "symbol": "BUNDLE"},
         "priceUsd": "0.19", "liquidity": {"usd": 999999}, "marketCap": 1, "volume": {"h24": 1}},
    ],
}


def now_iso():
    d = datetime.datetime.now(datetime.timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (d.microsecond // 1000)


def build_demo_scan(scanned_at=None):
    import copy
    if scanned_at is None:
        scanned_at = now_iso()
    report = copy.deepcopy(DEMO_REPORT)
    graph = copy.deepcopy(DEMO_GRAPH)
    analysis = analyze_holders(report, graph)
    return {
        "mint": DEMO_BUNDLE_MINT,
        "source": "demo",
        "scannedAt": scanned_at,
        "name": "Sample Bundle Token",
        "symbol": "BUNDLE",
        "report": report,
        "graph": graph,
        "market": summarize_dex_market(DEMO_DEX, DEMO_BUNDLE_MINT),
        "analysis": analysis,
        "warnings": [
            "This is an offline educational preset. The wallets and links are simulated so you can see how a bundled cluster looks.",
        ],
        "graphEmpty": False,
        "graphFailed": False,
        "holdersMissing": False,
    }


def get_demo_report():
    import copy
    return copy.deepcopy(DEMO_REPORT)


def get_demo_graph():
    import copy
    return copy.deepcopy(DEMO_GRAPH)


def get_demo_dex():
    import copy
    return copy.deepcopy(DEMO_DEX)

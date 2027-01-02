"""Offline demo reports for Name & Logo Change Check (made-up data, no network lookup)."""
DEMO_ORDER = ["immutable", "mutable-dev", "mutable-other", "token2022-null", "changed"]
DEMO_BLURB = {
    "immutable": "a classic coin whose metadata was made permanent (locked)",
    "mutable-dev": "the creator can still rename the coin or change its logo and links",
    "mutable-other": "a different wallet (not the creator) controls the metadata",
    "token2022-null": "a Token-2022 coin whose metadata update authority was given up",
    "changed": "the name or links were changed after launch",
}
T0 = 1797900000
MINT = "DemoCoinMint1111111111111111111111111111111"
CREATOR = "DemoCreatorWallet1111111111111111111111111"
OTHER = "OtherTeamWallet99999999999999999999999999"


def _hist(changes=None, checked=12, reached=True):
    return {"checked": checked, "listed": checked, "reached_oldest": reached, "changes": changes or [],
            "failed": False, "unread": 0, "oldest_checked_time": T0 - 86400 * 3, "created_time": None}


def demo_report(demo_id):
    base = {"mint": MINT, "input": MINT, "symbol": "DEMO", "name": "Demo Coin", "program": "spl",
            "mint_authority": None, "freeze_authority": None, "metadata_found": True,
            "metadata_standard": "Metaplex", "uri": "ipfs://bafkreidemo1111111111111111111111111111111111111111",
            "uri_storage": "ipfs", "json_status": "ok", "image": "ipfs://bafkreilogo1111111111111111111111111111111111111",
            "image_storage": "ipfs", "creator": CREATOR, "creators": [("RugCheck", CREATOR), ("Jupiter", CREATOR)],
            "sources": {"rugcheck": True, "jupiter": True, "geckoterminal": True, "dexscreener": True},
            "links": [{"label": "website", "shown": "hxxps://democoin[.]example", "host": "democoin.example",
                       "blocklisted": False},
                      {"label": "twitter", "shown": "hxxps://x[.]com/democoin", "host": "x.com", "blocklisted": False}],
            "blocklist_loaded": True, "notes": [], "history": _hist(), "launchpad": None, "demo": True}
    if demo_id == "immutable":
        base.update({"update_authority": CREATOR, "is_mutable": False, "locked": True, "lock_reason": "metaplex",
                     "controller_relation": "creator", "controllers": [CREATOR]})
    elif demo_id == "mutable-dev":
        base.update({"update_authority": CREATOR, "is_mutable": True, "locked": False, "lock_reason": "metaplex",
                     "controller_relation": "creator", "controllers": [CREATOR],
                     "uri": "https://democoin.example/meta.json", "uri_storage": "web"})
    elif demo_id == "mutable-other":
        base.update({"update_authority": OTHER, "is_mutable": True, "locked": False, "lock_reason": "metaplex",
                     "controller_relation": "other", "controllers": [OTHER]})
    elif demo_id == "token2022-null":
        base.update({"program": "token2022", "metadata_standard": "Token-2022 metadata", "update_authority": None,
                     "pointer_authority": None, "is_mutable": None, "locked": True, "lock_reason": "token2022",
                     "controller_relation": "none", "controllers": []})
    elif demo_id == "changed":
        base.update({"update_authority": CREATOR, "is_mutable": True, "locked": False, "lock_reason": "metaplex",
                     "controller_relation": "creator", "controllers": [CREATOR],
                     "history": _hist([{"label": "UpdateMetadataAccountV2", "time": T0 - 3600 * 5,
                                        "signature": "demo"}])})
    from . import scan
    scan.decide(base)
    return base

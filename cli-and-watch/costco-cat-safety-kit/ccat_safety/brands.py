"""Brand + lure rule data for the Safety Kit, loaded from bundled JSON (stdlib only)."""
import json
import os

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _load(name):
    with open(os.path.join(_DATA, name), encoding="utf-8") as f:
        return json.load(f)


MEETING = _load("meeting_brands.json")
CRYPTO = _load("crypto_brands.json")

MEETING_BRANDS = MEETING["brands"]
CRYPTO_BRANDS = CRYPTO["brands"]
ALL_BRANDS = MEETING_BRANDS + CRYPTO_BRANDS
MEETING_BRAND_NAMES = {b["brand"] for b in MEETING_BRANDS}

MEETING_WORDS = MEETING["meeting_words"]
UPDATE_BAIT_WORDS = MEETING["update_bait_words"]
STRONG_UPDATE_BAIT = MEETING["strong_update_bait"]
EXECUTABLE_EXTENSIONS = MEETING["executable_extensions"]
PATH_EXEC_EXTENSIONS = [e for e in EXECUTABLE_EXTENSIONS if e != "com"]
SHORTENERS = MEETING["shorteners"]
OPEN_REDIRECTORS = MEETING["open_redirectors"]
REDIRECT_PARAMS = MEETING["redirect_params"]
SHARED_HOSTING_ROOTS = MEETING["shared_hosting_roots"]
RISKY_TLDS = MEETING["risky_tlds"]
MULTI_SUFFIXES = MEETING["multi_suffixes"]
BENIGN_DOMAINS = MEETING["benign_domains"]
BRANDS_VERSION = MEETING.get("version", "?")

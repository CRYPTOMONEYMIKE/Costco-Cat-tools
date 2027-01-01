"""Synthetic Red Flags folders for tests (no live data touched)."""
import datetime
import json
import os

MINT_A = "AAAAbbbbCCCCddddEEEEffffGGGGhhhhJJJJpump"   # 40 base58 chars
MINT_B = "BBBBccccDDDDeeeeFFFFggggHHHHiiiiKKKKpump"
MINT_C = "CCCCddddEEEEffffGGGGhhhhJJJJkkkkLLLLpump"
T0 = 1798000000          # launch minute (epoch s)


def post_id_at(ts):
    """Make an X-style snowflake id for epoch seconds ts."""
    return str((int(ts * 1000) - 1288834974657) << 22)


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def dump(obj, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f)


def build(root):
    rf = os.path.join(root, "redflags")
    rw = os.path.join(root, "research_work")
    tok = os.path.join(rf, "candidates_2026-12-24_night", "tokena")
    os.makedirs(tok)
    os.makedirs(rw)
    # price 1.0 for 10 min, peak 3.0 at +10m, crash to 0.02 at +20m, flat after (2 hours of candles)
    rows = []
    for m in range(0, 130):
        ts = T0 + 60 * m
        p = 1.0 if m < 10 else (3.0 if m < 20 else 0.02)
        rows.append([ts, p, p, p * (0.01 if m == 20 else 1), p, 100.0])
    dump(rows, os.path.join(tok, "ohlcv_1m.json"))
    dump({"mint": MINT_A, "symbol": "TOKA", "supply": 1e9, "launched_utc": "2026-12-24T00:00:00Z",
               "peak_mc_est": 3e9, "crash_minute_utc": None}, os.path.join(tok, "onchain_verify.json"))
    posts = []
    for h, dt, text in ([
            ("caller_one", 60, "$TOKA sending CA " + MINT_A),
            ("caller_two", 120, "aping $TOKA now"),
            ("caller_three", 300, "$TOKA 3x incoming"),
            ("caller_four", 1800, "10x up on my call $TOKA " + MINT_A),       # after the crash -> post_crash_claim
            ("not a handle!", 400, "$TOKA"),                                  # invalid handle skipped
            ("caller_five", 500, "unrelated post about $OTHER")]):           # not about this token -> skipped
        ts = T0 + dt
        posts.append({"id": post_id_at(ts), "username": h, "created_at": iso(ts),
                      "text": text})
    dump(posts, os.path.join(tok, "x_posts.json"))
    # second token folder with the same caller_one, crash verified via onchain_verify
    tokb = os.path.join(rf, "candidates_2026-12-24_night", "tokenb")
    os.makedirs(tokb)
    dump({"mint": MINT_B, "symbol": "TOKB", "crash_minute_utc": "2026-12-30T00:00:00Z", "drop_1m_pct": -97.0},
              os.path.join(tokb, "onchain_verify.json"))
    dump([{"id": post_id_at(T0 + 9000), "username": "caller_one", "created_at": None, "text": "$TOKB " + MINT_B}],
              os.path.join(tokb, "x_caller_posts.json"))
    # research_work files
    dump({"caller_six": [{"acct": "caller_six", "sym": "TOKC", "mint": MINT_C, "claim_quote": "22x pump from my call on $TOKC",
                               "claim_url": "https://x.com/caller_six/status/%s" % post_id_at(T0 + 100), "claim_created_at_utc": iso(T0 + 100),
                               "claim_multiples": [22.0], "fdv_at_post": 400000, "fdv_now": 8000, "pct_since_post": -98.0,
                               "checked_at": "2026-12-25 08:48 MST", "pct_change_24h": -97.5}],
               "caller_one": [{"acct": "caller_one", "sym": "TOKC", "mint": MINT_C, "claim_quote": "5x on $TOKC",
                               "claim_url": "https://x.com/caller_one/status/%s" % post_id_at(T0 + 200), "claim_created_at_utc": iso(T0 + 200),
                               "pct_below_pool_high_at_post": -95.0}]},
              os.path.join(rw, "repeat_callers.json"))
    dump({"accounts": {"caller_seven": {"count": 1, "claims": [{"url": "https://x.com/caller_seven/status/%s" % post_id_at(T0 + 4000),
                                                                      "mint": MINT_A, "text": "25x up on my call (TOKA)"}]}}},
              os.path.join(rw, "after_crash_claim_counts.json"))
    dump({MINT_A: {"ts": T0 + 3600, "symbol": "TOKA", "batch": "r_test"}}, os.path.join(rw, "redflags_posted.json"))
    return rf, rw

"""Math, exit labels and summary for honest-bags (port of approved web v2 math.ts + buckets.ts)."""
from .net import SOL_MINT

USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
CASH_MINTS = {SOL_MINT, USDC_MINT, USDT_MINT}
JUNK_USD_THRESHOLD = 0.5
MAX_QUOTED_HOLDINGS = 40


def raw_to_ui(raw, decimals):
    raw = str(raw)
    if not raw.isdigit():
        return 0.0
    value = int(raw)
    base = 10 ** int(decimals)
    return value / base


def is_cash_mint(mint, program="spl-token"):
    if program == "native":
        return True
    return mint in CASH_MINTS


def derived_impact_pct(paper_usd, exit_usd):
    if paper_usd is None or exit_usd is None or paper_usd <= 0:
        return None
    return ((paper_usd - exit_usd) / paper_usd) * 100


def label_for_holding(is_cash, paper_usd, quote_state, price_impact_pct, exit_usd):
    """Exit label. v1 must-fix #3: use the WORST of Jupiter's price impact and the paper-vs-exit drop, so a
    priceImpactPct of 0 cannot hide a heavy-loss bag as 'Easy Exit'."""
    if is_cash:
        return "Cash"
    if paper_usd is None:
        return "Unpriced"
    if quote_state == "failed":
        return "Quote failed"
    if quote_state == "no_route":
        return "Trapped"
    if quote_state == "skipped":
        return "Unpriced" if paper_usd < JUNK_USD_THRESHOLD else "Quote failed"
    derived = derived_impact_pct(paper_usd, exit_usd)
    impact = max(price_impact_pct or 0, derived or 0)
    dead_pool = impact >= 99 or (paper_usd >= JUNK_USD_THRESHOLD and exit_usd is not None
                                 and exit_usd <= paper_usd * 0.01)
    if dead_pool or impact > 15:
        return "Trapped"
    if impact >= 3:
        return "Costly Exit"
    return "Easy Exit"


def gap_pct(paper_usd, exit_usd):
    if paper_usd is None or paper_usd == 0:
        return None
    return ((paper_usd - exit_usd) / paper_usd) * 100


def is_junk(h):
    if is_cash_mint(h["mint"], h["tokenProgram"]):
        return False
    if h["paperUsd"] is None:
        return True
    return h["paperUsd"] < JUNK_USD_THRESHOLD


def split_junk(holdings):
    main, junk = [], []
    for h in holdings:
        if is_junk(h):
            junk.append(dict(h, isJunk=True))
        else:
            main.append(dict(h, isJunk=False))
    main.sort(key=lambda h: -(h["paperUsd"] or 0))
    junk.sort(key=lambda h: -(h["paperUsd"] or 0))
    return main, junk


def select_quote_targets(main, cap=MAX_QUOTED_HOLDINGS):
    eligible = [h for h in main if not is_cash_mint(h["mint"], h["tokenProgram"]) and h["paperUsd"] is not None
                and h["paperUsd"] >= JUNK_USD_THRESHOLD]
    eligible.sort(key=lambda h: -(h["paperUsd"] or 0))
    return eligible[:cap], len(eligible) > cap


def plain_takeaway(paper_usd, exit_usd, incomplete, trapped_count):
    if incomplete:
        return ("Some sell quotes did not come back. A failed quote is not the same as $0, so the real exit total "
                "is not final yet. Try again in a minute.")
    if paper_usd <= 0:
        return ("No priced bags showed up in the main list. Tiny or unpriced coins sit in the junk bucket so they "
                "do not confuse the totals.")
    if exit_usd is None:
        return "Paper value is ready, but the walk-away number is still waiting on sell quotes."
    pct = gap_pct(paper_usd, exit_usd) or 0
    if trapped_count > 0 and pct >= 15:
        return ("Some bags look big on paper, but buyers are scarce. The pool is thin, so selling a big bag pushes "
                "the price down, and a few coins may not sell at all.")
    if pct < 3:
        return "Your paper number and your walk-away number are close. Selling these bags should not move the price much."
    if pct < 15:
        return "You would walk away with less than the paper number. The pool is thin, so selling a big bag pushes the price down."
    return ("The pool is thin, so selling a big bag pushes the price down. Paper value is the sticker price. "
            "Real exit is what buyers will pay you right now.")


def summarize(main, top40_capped):
    paper = sum((h["paperUsd"] or 0) for h in main)
    failed = sum(1 for h in main if h["quoteState"] == "failed")
    no_route = sum(1 for h in main if h["quoteState"] == "no_route")
    unfinished = [h for h in main if h["label"] != "Cash" and h["paperUsd"] is not None
                  and h["paperUsd"] >= JUNK_USD_THRESHOLD and h["quoteState"] not in ("ok", "no_route")]
    incomplete = failed > 0 or bool(unfinished) or top40_capped
    known_exit = 0.0
    for h in main:
        if h["label"] == "Cash" and h["paperUsd"] is not None:
            known_exit += h["paperUsd"]
        elif h["quoteState"] == "ok" and h["exitUsd"] is not None:
            known_exit += h["exitUsd"]
    trapped = sum(1 for h in main if h["label"] == "Trapped")
    return {
        "paperUsd": paper,
        "exitUsd": known_exit,
        "gapUsd": None if incomplete else paper - known_exit,
        "gapPct": None if incomplete else gap_pct(paper, known_exit),
        "incomplete": incomplete,
        "quotedCount": sum(1 for h in main if h["quoteState"] == "ok"),
        "failedQuoteCount": failed,
        "noRouteCount": no_route,
        "top40Capped": top40_capped,
        "trappedCount": trapped,
        "takeaway": plain_takeaway(paper, known_exit, incomplete, trapped),
    }

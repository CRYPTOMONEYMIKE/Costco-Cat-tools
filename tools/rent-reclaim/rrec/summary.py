"""Top summary (faithful port of rent-reclaim web lib/summary.ts)."""
from .jsnum import format_usd
from .rent import format_sol


def _plural(n):
    return "" if n == 1 else "s"


def build_summary(report, demo_name=None):
    empty_count = len(report["emptyCloseable"])
    frozen_empty = len(report["frozenEmpty"])
    sol = format_sol(report["recoverableLamports"], 4)
    usd = format_usd(report["recoverableUsd"])
    prefix = "%s: " % demo_name if demo_name else ""

    if empty_count == 0 and frozen_empty == 0 and report["dustCount"] == 0:
        return {
            "headline": "%sThis wallet has 0 empty token accounts. Nothing to reclaim right now." % prefix,
            "detail": ("No empty SPL Token or Token-2022 accounts are locking rent that can be closed. Keep any "
                       "account that still holds tokens you want."),
        }

    if empty_count == 0 and frozen_empty > 0:
        return {
            "headline": ("%sYou have %d empty token accounts, but they are frozen, so that rent cannot be closed "
                         "from here." % (prefix, frozen_empty)),
            "detail": ("A frozen token account cannot be closed until the mint's freeze authority thaws it. Ignore "
                       "anyone who asks you to connect a wallet or paste a seed phrase to \u201cunfreeze\u201d an account."),
        }

    frozen_bit = ""
    if report["frozenCount"] > 0:
        frozen_bit = " %d frozen account%s cannot be closed." % (report["frozenCount"], _plural(report["frozenCount"]))
    dust_bit = ""
    if report["dustCount"] > 0:
        dust_bit = (" %d dust account%s still hold a tiny balance and need a burn before they can be closed."
                    % (report["dustCount"], _plural(report["dustCount"])))

    return {
        "headline": ("%sYou have %d empty token account%s locking up %s SOL (~%s) in rent \u2014 here's how to reclaim "
                     "it safely without getting drained by a fake SOL Incinerator site."
                     % (prefix, empty_count, _plural(empty_count), sol, usd)),
        "detail": ("Closeable empty accounts: %d SPL Token and %d Token-2022. Recoverable rent uses each account's "
                   "exact lamports.%s%s This page never connects a wallet and never asks you to sign."
                   % (report["splEmptyCloseable"], report["token2022EmptyCloseable"], frozen_bit, dust_bit)),
    }

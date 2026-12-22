"""Kepler #1 Phase 10B: Weekly High-Risk Traps & Safety Recap generator (drafts only, never posts).

Pure Python standard library.
"""
from .metrics import compute_metrics, find_default_files, resolve_window
from .drafts import check_drafts, format_telegram_draft, format_x_draft
from .redact import count_emojis, find_banned_words, redact_secrets, x_weighted_length

__version__ = "1.0.0"
__all__ = ["compute_metrics", "find_default_files", "resolve_window", "check_drafts", "format_telegram_draft",
           "format_x_draft", "count_emojis", "find_banned_words", "redact_secrets", "x_weighted_length",
           "build_weekly_recap"]


def build_weekly_recap(log_dir=None, actions=None, recent=None, redflags=None, extra=None, days=7, since=None,
                       until=None, now_ts=None, include_dry_run=False):
    """Build metrics + both drafts. Returns dict with metrics, telegram, x (main/reply)."""
    files = {"extra": list(extra or [])}
    if log_dir:
        files.update(find_default_files(log_dir))
    for k, v in (("actions", actions), ("recent", recent), ("redflags", redflags)):
        if v:
            files[k] = v
    m = compute_metrics(files, days=days, since=since, until=until, now_ts=now_ts, include_dry_run=include_dry_run)
    tg = format_telegram_draft(m)
    x = format_x_draft(m)
    return {"metrics": m, "telegram": tg, "x": x, "problems": check_drafts(tg, x)}

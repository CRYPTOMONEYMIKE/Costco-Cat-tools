#!/usr/bin/env python3
"""Costco Cat Receipts Ledger CLI.

  python3 cli.py ingest [--redflags-root DIR] [--research-work DIR]   backfill / re-ingest saved Red Flags receipts (idempotent)
  python3 cli.py ingest-posts FILE [--mint M] [--ticker T] [--batch B] feed one saved X search JSON (future scans, copycat watch)
  python3 cli.py score-due [--max-mints N] [--offline]                 fill due 1h/24h/7d outcomes (GeckoTerminal + DexScreener)
  python3 cli.py recompute                                             rebuild clusters + caller scorecards
  python3 cli.py caller HANDLE [--json]                                caller scorecard (same text as Telegram /ledger)
  python3 cli.py receipts MINT_OR_TICKER [--json]                      token receipts (same text as Telegram /receipts)
  python3 cli.py leaderboard [--kind risk|crashes|postcrash|active] [--limit N] [--min-calls N] [--json]
  python3 cli.py export-json [--out FILE]                              full public-safe export for Phase 2 / Phase 3
  python3 cli.py ingest-tg [--research-work DIR] [--redflags-root DIR]  Phase 1.5 Telegram lead-log calls (idempotent)
  python3 cli.py receipts-of-day [--json] [--out FILE]                  daily label-safe summary
  python3 cli.py export-seo [--out DIR]                                 Phase 2 SEO JSON/HTML/Markdown bundles
  python3 cli.py stats
Global: --db PATH (default data/receipts_ledger.db or $RECEIPTS_LEDGER_DB)
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rledger import db as D  # noqa: E402
from rledger import fmt as F  # noqa: E402
from rledger import ingest as I  # noqa: E402
from rledger import query as Q  # noqa: E402
from rledger import scoring as S  # noqa: E402
from rledger import seo as SEO  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Costco Cat Receipts Ledger")
    ap.add_argument("--db", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest")
    p.add_argument("--redflags-root")
    p.add_argument("--research-work")
    p = sub.add_parser("ingest-posts")
    p.add_argument("file")
    p.add_argument("--mint")
    p.add_argument("--ticker")
    p.add_argument("--batch")
    p = sub.add_parser("score-due")
    p.add_argument("--max-mints", type=int, default=40)
    p.add_argument("--offline", action="store_true")
    sub.add_parser("recompute")
    p = sub.add_parser("caller")
    p.add_argument("handle")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("receipts")
    p.add_argument("query")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("leaderboard")
    p.add_argument("--kind", default="risk", choices=["risk", "crashes", "postcrash", "active"])
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--min-calls", type=int, default=2)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("export-json")
    p.add_argument("--out")
    p.add_argument("--seo-dir", default=None, help="also write SEO page bundles here")
    p = sub.add_parser("ingest-tg")
    p.add_argument("--research-work")
    p.add_argument("--redflags-root")
    p = sub.add_parser("receipts-of-day")
    p.add_argument("--json", action="store_true")
    p.add_argument("--out")
    p = sub.add_parser("export-seo")
    p.add_argument("--out", default=None)
    p.add_argument("--caller-limit", type=int, default=25)
    p.add_argument("--token-limit", type=int, default=40)
    sub.add_parser("stats")
    a = ap.parse_args(argv)

    ro = a.cmd in ("caller", "receipts", "leaderboard", "export-json", "export-seo", "receipts-of-day", "stats")
    conn = D.connect(a.db, readonly=ro and os.path.exists(a.db or D.DEFAULT_DB))
    if a.cmd == "ingest":
        out = I.ingest_all(conn, a.redflags_root, a.research_work)
        out["recompute"] = S.recompute(conn)
        out["stats"] = Q.stats(conn)
        print(json.dumps(out, indent=2))
    elif a.cmd == "ingest-posts":
        out = I.ingest_posts_file(conn, a.file, a.mint, a.ticker, a.batch)
        out["recompute"] = S.recompute(conn)
        print(json.dumps(out, indent=2))
    elif a.cmd == "score-due":
        from rledger import prices as P
        out = P.score_due(conn, max_mints=a.max_mints, fetch=not a.offline)
        out["recompute"] = S.recompute(conn)
        print(json.dumps(out, indent=2))
    elif a.cmd == "recompute":
        print(json.dumps(S.recompute(conn), indent=2))
    elif a.cmd == "caller":
        d = Q.caller(conn, a.handle)
        print(json.dumps(d, indent=2, default=str) if a.json else F.caller_card(d))
    elif a.cmd == "receipts":
        d = Q.receipts(conn, a.query)
        print(json.dumps(d, indent=2, default=str) if a.json else F.receipts_card(d))
    elif a.cmd == "leaderboard":
        rows = Q.leaderboard(conn, a.kind, a.limit, a.min_calls)
        print(json.dumps(rows, indent=2) if a.json else F.leaderboard_text(rows))
    elif a.cmd == "ingest-tg":
        out = I.ingest_tg_leads(conn, a.research_work, a.redflags_root)
        out["recompute"] = S.recompute(conn)
        out["stats"] = Q.stats(conn)
        print(json.dumps(out, indent=2))
    elif a.cmd == "receipts-of-day":
        d = Q.receipts_of_day(conn)
        text = json.dumps(d, indent=2, default=str) if a.json else F.receipts_of_day_text(d)
        if a.out:
            tmp = a.out + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text if text.endswith("\n") else text + "\n")
            os.replace(tmp, a.out)
            print(json.dumps({"written": a.out, "window": d["window"]}))
        else:
            print(text)
    elif a.cmd == "export-seo":
        out_dir = a.out or os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports", "seo")
        print(json.dumps(SEO.export_seo(conn, out_dir, a.caller_limit, a.token_limit), indent=2))
    elif a.cmd == "export-json":
        out = Q.export_json(conn)
        out["seo"] = {
            "callers": Q.seo_callers(conn),
            "redflag_tokens": [
                {k: r[k] for k in r if k != "mint"} | {"ca": F.short_ca(r["mint"])}
                for r in Q.seo_redflag_tokens(conn)
            ],
        }
        if a.seo_dir:
            out["seo_export"] = SEO.export_seo(conn, a.seo_dir)
        if a.out:
            tmp = a.out + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False)
            os.replace(tmp, a.out)
            print(json.dumps({"written": a.out, "stats": out["stats"]}, indent=2))
        else:
            print(json.dumps(out, ensure_ascii=False))
    elif a.cmd == "stats":
        print(json.dumps(Q.stats(conn), indent=2))
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

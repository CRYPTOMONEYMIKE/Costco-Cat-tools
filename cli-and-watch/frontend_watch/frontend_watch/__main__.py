"""CLI:  python3 -m frontend_watch --init-baseline | --check | --dry-run   [--json]

Writes anomalies ONLY to a private review queue JSONL. Never posts to Telegram, X or anywhere else.
Exit codes: 0 ok / no alerts, 1 alerts found (or partial coverage on --init-baseline), 3 usage/data error.
"""
import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

from . import __version__
from .collect import Collector
from .diff import compare
from .queue import append_dedup

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCHEMA = "costco_cat.frontend_watch.baselines.v1"


def _now():
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def load_watchlist(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    items = data["domains"] if isinstance(data, dict) else data
    out = []
    for it in items:
        out.append({"domain": it} if isinstance(it, str) else dict(it))
    return out


def _write_json_atomic(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        raise SystemExit(3)


def build_parser():
    p = Parser(prog="frontend_watch", description="Hijacked Front-End Watch (private review queue only).")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--init-baseline", action="store_true", help="snapshot every watchlist domain into the baseline file")
    g.add_argument("--check", action="store_true", help="snapshot, compare with baseline, append alerts to the private queue")
    g.add_argument("--dry-run", action="store_true", help="like --check but write nothing")
    p.add_argument("--watchlist", default=os.path.join(ROOT, "watchlist.json"))
    p.add_argument("--baseline", default=os.path.join(ROOT, "baselines.json"))
    p.add_argument("--queue", default=os.path.join(ROOT, "private_review_queue.jsonl"))
    p.add_argument("--state-dir", help="folder holding baselines.json and private_review_queue.jsonl")
    p.add_argument("--only", action="append", help="limit to this domain (repeatable)")
    p.add_argument("--no-tls", action="store_true", help="skip TLS certificate checks")
    p.add_argument("--accept-changes", action="store_true",
                   help="with --check: after queueing alerts, update the baseline to the current snapshot")
    p.add_argument("--json", action="store_true", help="print JSON")
    p.add_argument("--version", action="version", version="frontend_watch " + __version__)
    return p


def run(args, collector=None):
    baseline_path, queue_path = args.baseline, args.queue
    if args.state_dir:
        baseline_path = os.path.join(args.state_dir, "baselines.json")
        queue_path = os.path.join(args.state_dir, "private_review_queue.jsonl")
    try:
        watch = load_watchlist(args.watchlist)
    except (OSError, ValueError, KeyError) as e:
        return 3, {"status": "error", "message": "cannot read watchlist (%s)" % e.__class__.__name__}
    if args.only:
        want = {d.lower() for d in args.only}
        watch = [w for w in watch if w["domain"].lower() in want]
        if not watch:
            return 3, {"status": "error", "message": "--only matched no watchlist domain"}
    col = collector or Collector(tls_enabled=not args.no_tls)
    snaps, errors = {}, []
    for w in watch:
        try:
            snaps[w["domain"].lower()] = col.snapshot(w)
        except ValueError as e:
            errors.append({"domain": w.get("domain"), "error": str(e)})
    partial = sorted(d for d, s in snaps.items() if s["partial"])

    if args.init_baseline:
        existing = {}
        if os.path.exists(baseline_path):
            try:
                with open(baseline_path, encoding="utf-8") as f:
                    existing = json.load(f).get("domains", {})
            except (OSError, ValueError):
                existing = {}
        merged = dict(existing)
        merged.update(snaps)
        doc = {"schema": SCHEMA, "version": __version__, "created_at": _now(), "domains": merged}
        if args.state_dir:
            os.makedirs(args.state_dir, exist_ok=True)
        _write_json_atomic(baseline_path, doc)
        res = {"status": "baseline_written", "baseline": baseline_path, "domains": len(snaps),
               "partial_coverage": partial, "errors": errors,
               "coverage": {d: s["coverage"] for d, s in snaps.items()}}
        return (1 if partial or errors else 0), res

    if not os.path.exists(baseline_path):
        return 3, {"status": "error", "message": "no baseline yet; run --init-baseline first"}
    try:
        with open(baseline_path, encoding="utf-8") as f:
            base = json.load(f).get("domains", {})
    except (OSError, ValueError):
        return 3, {"status": "error", "message": "baseline file unreadable"}

    alerts, missing_base = [], []
    for d, s in snaps.items():
        if d not in base:
            missing_base.append(d)
            continue
        for a in compare(base[d], s):
            a["detected_at"] = _now()
            a["review_status"] = "pending"
            a["coverage"] = s["coverage"]
            a["partial_coverage"] = s["partial"]
            alerts.append(a)
    # coverage problems are recorded honestly as info records (deduped per domain + day)
    day = _now()[:10]
    for d in partial:
        cov_alerts = {"domain": d, "kind": "partial_coverage", "severity": "info", "before": None,
                      "after": snaps[d]["coverage"],
                      "message": "Some sources could not be checked; results for this domain are partial.",
                      "dedupe_key": "cov-" + hashlib.sha256((d + "|" + day + "|" + json.dumps(snaps[d]["coverage"], sort_keys=True)).encode()).hexdigest()[:24],
                      "detected_at": _now(), "review_status": "pending", "partial_coverage": True}
        alerts.append(cov_alerts)
    written, dup = [], 0
    if args.check and alerts:
        written, dup = append_dedup(queue_path, alerts)
    if args.check and args.accept_changes:
        merged = dict(base)
        for d, s in snaps.items():
            old = base.get(d, {})
            # never overwrite a good baseline field with a failed reading
            merged_s = dict(s)
            for part in ("rdap", "tls"):
                if s[part].get("status") not in ("ok",) and (old.get(part) or {}).get("status") == "ok":
                    merged_s[part] = old[part]
            merged[d] = merged_s
        _write_json_atomic(baseline_path, {"schema": SCHEMA, "version": __version__, "created_at": _now(), "domains": merged})
    real = [a for a in alerts if a["kind"] != "partial_coverage"]
    res = {"status": "dry_run" if args.dry_run else "checked", "domains_checked": len(snaps),
           "alerts": alerts, "alert_count": len(real), "queued": len([w for w in written if w["kind"] != "partial_coverage"]),
           "queued_total": len(written), "duplicates_skipped": dup, "queue": None if args.dry_run else queue_path,
           "partial_coverage": partial, "no_baseline_for": missing_base, "errors": errors,
           "note": "Private review queue only. Nothing is posted to Telegram or X."}
    return (1 if real else 0), res


def main(argv=None):
    p = build_parser()
    try:
        args = p.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 3
    code, res = run(args)
    if args.json:
        print(json.dumps(res, indent=2, sort_keys=True, default=str))
    else:
        if res.get("status") == "error":
            print("Error: " + res["message"], file=sys.stderr)
        elif res["status"] == "baseline_written":
            print("Baseline written: %s (%d domains)" % (res["baseline"], res["domains"]))
            if res["partial_coverage"]:
                print("Partial coverage for: " + ", ".join(res["partial_coverage"]))
        else:
            print("%s: %d domain(s), %d alert(s)%s" % (res["status"], res["domains_checked"], res["alert_count"],
                                                     "" if args.dry_run else ", %d new queued, %d duplicate(s) skipped"
                                                     % (res["queued"], res["duplicates_skipped"])))
            for a in res["alerts"]:
                print("  [%s] %s: %s - %s" % (a["severity"], a["domain"], a["kind"], a["message"]))
            if res["partial_coverage"]:
                print("Partial coverage for: " + ", ".join(res["partial_coverage"]))
            if res["no_baseline_for"]:
                print("No baseline yet for: " + ", ".join(res["no_baseline_for"]))
            print(res["note"])
    return code


if __name__ == "__main__":
    raise SystemExit(main())

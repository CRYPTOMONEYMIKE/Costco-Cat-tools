#!/usr/bin/env python3
"""Red Flags X research scan helper (read-only).

The X searches themselves are MCP tool calls the routine makes (x / search_posts_all,
x / get_posts_counts_recent). This helper plans those calls, enforces the per-run
budget and rate limits, keeps the raw results immutable in the run dir, and turns them
into normalized posts + per-mint summaries.

Loop (each run):
  python3 x_scan.py plan   --run-dir <run dir> [--end now|ISO] [--hours 6]
  python3 x_scan.py next   --run-dir <run dir>        # JSON list of calls to make now (or DONE / WAIT)
  ... make each call with CallDynamicTool(namespace "x", write_to_file=true) ...
  python3 x_scan.py record --run-dir <run dir> --call <call_id> <result_file> [--call <id> <file> ...]
  If a result file is a truncated preview, record automatically reads the Full text saved file.
  (repeat next/record until next prints {"status": "DONE"})
  python3 x_scan.py summary --run-dir <run dir>       # writes x_scan/posts.json + summary.json, prints digest

Never posts, never names/tags accounts publicly. Pacific time in all labels.
"""
import argparse, datetime as dt, hashlib, json, os, re, shutil, sys
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Vancouver")
UTC = dt.timezone.utc
HERE = os.path.dirname(os.path.abspath(__file__))
QUERY_SETS = os.path.join(HERE, "x_query_sets.json")
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"

POST_FIELDS = ["created_at", "public_metrics", "lang", "conversation_id", "entities", "text"]
USER_FIELDS = ["username", "created_at", "public_metrics"]
EXPANSIONS = ["author_id", "referenced_posts"]
# Values the x connector's search_posts_all accepts for post.fields (author_id is NOT one: it comes back
# automatically on every post; the author is expanded via EXPANSIONS). Guard so a bad field fails offline,
# not on the first live call of every run.
VALID_POST_FIELDS = {"article", "article_title", "attachments", "card_uri", "community_id", "context_annotations",
    "conversation_id", "created_at", "display_text_range", "edit_controls", "entities", "geo", "id", "lang",
    "matched_media_notes", "media_metadata", "non_public_metrics", "note_post", "note_request_suggestions",
    "organic_metrics", "paid_partnership", "possibly_sensitive", "promoted_metrics", "public_metrics",
    "reply_settings", "rest_id", "scopes", "source", "suggested_source_links", "suggested_source_links_with_counts",
    "text", "withheld"}
assert set(POST_FIELDS) <= VALID_POST_FIELDS, set(POST_FIELDS) - VALID_POST_FIELDS

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
MINT_RE = re.compile(r"(?<![A-Za-z0-9/._-])([1-9A-HJ-NP-Za-km-z]{32,44})(?![A-Za-z0-9])")
CLAIM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[xX]\b(?:[^\n]{0,40}?)(?:call|printing|pump|up)", re.I)
CALL_PHRASE_RE = re.compile(r"(on|from) my call|tg printing|printing on my call|up on my call", re.I)
TICKER_RE = re.compile(r"\$([A-Za-z][A-Za-z0-9]{1,14})\b")


# ---------- small utils ----------
def now_utc():
    return dt.datetime.now(UTC)

def iso_z(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

def parse_time(s):
    if s in (None, "", "now"):
        return now_utc()
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        t = t.replace(tzinfo=PT)
    return t.astimezone(UTC)

def pt_label(t):
    if isinstance(t, str):
        t = parse_time(t)
    p = t.astimezone(PT)
    return p.strftime("%b %-d %-I:%M %p PT")

def b58decode_len(s):
    n = 0
    for ch in s:
        i = B58.find(ch)
        if i < 0:
            return -1
        n = n * 58 + i
    full = (n.bit_length() + 7) // 8
    lead = len(s) - len(s.lstrip("1"))
    return full + lead

def is_solana_address(s):
    return 32 <= len(s) <= 44 and b58decode_len(s) == 32

def strip_urls(text):
    return re.sub(r"https?://\S+", " ", text or "")

def find_mints(text):
    out = []
    for m in MINT_RE.findall(strip_urls(text)):
        if is_solana_address(m) and m not in out:
            out.append(m)
    return out

def claim_multiples(text):
    """Extract claimed Nx figures that sit near a call/pump phrase.

    Hashtags, cashtags, @handles, and URLs are blanked first so tokens
    like #memecoin1000x, #100xgem, #1000xCalls, or $1000x are not claims.
    """
    try:
        from impossible_multiple import mask_non_claim_tokens
    except ImportError:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        from impossible_multiple import mask_non_claim_tokens
    vals = []
    for m in CLAIM_RE.finditer(mask_non_claim_tokens(text)):
        try:
            v = float(m.group(1))
        except ValueError:
            continue
        if 1 < v <= 100000:
            vals.append(v)
    return vals

def normalize_text(text):
    t = strip_urls(text).lower()
    t = MINT_RE.sub(" ", t)
    t = re.sub(r"#\w+|\$\w+|@\w+", " ", t)
    t = re.sub(r"\d+(\.\d+)?", "#", t)
    t = re.sub(r"[^a-z# ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()

def load_json(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except FileNotFoundError:
        return default

def write_json(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)
    os.replace(tmp, p)

def scan_dir(run_dir):
    d = os.path.join(run_dir, "x_scan")
    os.makedirs(os.path.join(d, "raw"), exist_ok=True)
    return d


# ---------- raw MCP result parsing ----------
RATE_RE = re.compile(r"X reads left for this user:\s*(\d+) of (\d+) this minute \(resets at ([^)]+)\),\s*(\d+) of (\d+) today")

def parse_raw(text):
    """Return (payload_dict_or_None, rate_dict_or_None, notes) from a saved MCP result file."""
    payload, notes = None, []
    for line in text.splitlines():
        s = line.strip()
        if payload is None and s.startswith("{") and ('"data"' in s or '"meta"' in s or '"errors"' in s or '"title"' in s):
            try:
                payload = json.loads(s)
                continue
            except json.JSONDecodeError:
                pass
        if s and not s.startswith("<") and not s.startswith("{"):
            notes.append(s)
    if payload is None:  # maybe the whole file is JSON
        try:
            payload = json.loads(text)
        except Exception:
            pass
    rate = None
    m = RATE_RE.search(text)
    if m:
        rate = {"minute_left": int(m.group(1)), "minute_limit": int(m.group(2)),
                "minute_resets_at": m.group(3), "day_left": int(m.group(4)), "day_limit": int(m.group(5))}
    return payload, rate, notes


FULL_TEXT_RE = re.compile(r"Full text:\s+(/[^\s<>]+?\.txt)\.")
OMISSION_RE = re.compile(r"\[\.\.\. \d+ bytes from the middle of line")


def truncated_full_path(text):
    """Path to the unsliced saved file, if this text is a truncated preview."""
    m = FULL_TEXT_RE.search(text or "")
    return m.group(1) if m else None


def is_truncated_preview(text):
    if not text:
        return False
    if truncated_full_path(text):
        return True
    return bool(OMISSION_RE.search(text) and "omitted" in text)


def read_saved_result(path):
    """Read a record input. If it is a truncated preview, automatically read the Full text file.

    Returns (text, used_path, resolved, extra_notes). Copies and later parse_raw
    should use used_path / text so a truncated MCP preview still records as ok
    when the tool already saved the full response.
    """
    with open(path, errors="replace") as f:
        text = f.read()
    full = truncated_full_path(text)
    if not full:
        return text, path, False, []
    if os.path.isfile(full) and os.path.abspath(full) != os.path.abspath(path):
        with open(full, errors="replace") as f:
            text = f.read()
        return text, full, True, ["truncated preview; automatically read full saved file"]
    return text, path, False, ["truncated preview; full saved file not found"]


# ---------- plan ----------
def cmd_plan(a):
    cfg = load_json(QUERY_SETS)
    d = scan_dir(a.run_dir)
    pp = os.path.join(d, "plan.json")
    if os.path.exists(pp) and not a.force:
        print(json.dumps({"status": "exists", "plan": pp}))
        return 0
    end = parse_time(a.end)
    if end > now_utc() - dt.timedelta(seconds=60):  # X rejects end_time within ~10s of now
        end = now_utc() - dt.timedelta(seconds=60)
    end = end.replace(microsecond=0)
    hours = a.hours or cfg["window_hours"]
    start = end - dt.timedelta(hours=hours)
    n = cfg["slices"]
    step = (end - start) / n
    slices = [{"i": i + 1, "start": iso_z(start + step * i), "end": iso_z(start + step * (i + 1)),
               "label_pt": f"{pt_label(start + step * i)} - {pt_label(start + step * (i + 1))}"} for i in range(n)]
    plan = {"created_pt": pt_label(now_utc()), "window_start": iso_z(start), "window_end": iso_z(end),
            "window_pt": f"{pt_label(start)} - {pt_label(end)}", "hours": hours, "slices": slices,
            "query_sets": cfg["sets"], "budget": cfg["budget"], "results_per_call": cfg["results_per_call"],
            "config_sha1": hashlib.sha1(open(QUERY_SETS, "rb").read()).hexdigest()[:12]}
    write_json(pp, plan)
    print(json.dumps({"status": "planned", "plan": pp, "window_pt": plan["window_pt"],
                      "budget_cap": cfg["budget"]["per_run_hard_cap"]}))
    return 0


def load_ledger(d):
    p = os.path.join(d, "ledger.jsonl")
    rows = []
    if os.path.exists(p):
        with open(p) as f:
            rows = [json.loads(l) for l in f if l.strip()]
    return rows


def search_args(query, start, end, token=None, n=25):
    args = {"query": query, "start_time": start, "end_time": end, "max_results": n, "sort_order": "recency",
            "expansions": EXPANSIONS, "post.fields": POST_FIELDS, "user.fields": USER_FIELDS}
    if token:
        args["pagination_token"] = token
    return args


def count_args(query, start, end):
    return {"query": query, "start_time": start, "end_time": end, "granularity": "hour"}


def busiest_slice(plan, ledger_by_id, d):
    """Slice index with most A+B1 posts according to the recorded hourly counts."""
    totals = {s["i"]: 0 for s in plan["slices"]}
    for cid in ("cnt_A", "cnt_B1"):
        row = ledger_by_id.get(cid)
        if not row:
            continue
        payload, _, _ = parse_raw(open(row["raw"]).read())
        for b in (payload or {}).get("data", []) or []:
            bs, be = parse_time(b["start"]), parse_time(b["end"])
            mid = bs + (be - bs) / 2
            for s in plan["slices"]:
                if parse_time(s["start"]) <= mid < parse_time(s["end"]):
                    totals[s["i"]] += b.get("tweet_count", 0)
    best = max(totals, key=lambda k: (totals[k], -k))
    return best, totals


def compute_calls(plan, ledger, d):
    """Deterministic call list given what is recorded so far. Returns (ready, pending_dependencies)."""
    done = {r["call_id"]: r for r in ledger}
    sets = plan["query_sets"]
    b = plan["budget"]
    W0, W1 = plan["window_start"], plan["window_end"]
    n = plan["results_per_call"]
    ready, waiting = [], False

    def add(cid, tool, args):
        if cid not in done:
            ready.append({"call_id": cid, "namespace": "x", "tool": tool, "arguments": args, "write_to_file": True})

    # phase 1: counts
    for k in ("A", "B1", "B2"):
        add(f"cnt_{k}", "get_posts_counts_recent", count_args(sets[k]["query"], W0, W1))
    # phase 2: first page per slice (A, B1) + B2 page 1
    for s in plan["slices"]:
        for k in ("A", "B1"):
            add(f"s_{k}_{s['i']}_p1", "search_posts_all", search_args(sets[k]["query"], s["start"], s["end"], n=n))
    add("s_B2_all_p1", "search_posts_all", search_args(sets["B2"]["query"], W0, W1, n=n))
    # phase 2b: paging (needs page tokens)
    if all(c in done for c in ("cnt_A", "cnt_B1")):
        bi, _ = busiest_slice(plan, done, d)
        s = next(x for x in plan["slices"] if x["i"] == bi)
        prev = f"s_B1_{bi}_p1"
        for p in range(2, 2 + b["busiest_slice_extra_pages"]):
            cid = f"s_B1_{bi}_p{p}"
            if cid in done:
                prev = cid
                continue
            pr = done.get(prev)
            if pr is None:
                waiting = True
                break
            if pr.get("next_token") and (pr.get("result_count") or 0) > 0:
                add(cid, "search_posts_all", search_args(sets["B1"]["query"], s["start"], s["end"], pr["next_token"], n))
            break
    else:
        waiting = True
    prev = "s_B2_all_p1"
    for p in range(2, 1 + b["set_B2_pages"]):
        cid = f"s_B2_all_p{p}"
        if cid in done:
            prev = cid
            continue
        pr = done.get(prev)
        if pr is None:
            waiting = True
        elif pr.get("next_token") and (pr.get("result_count") or 0) > 0:
            add(cid, "search_posts_all", search_args(sets["B2"]["query"], W0, W1, pr["next_token"], n))
        break
    # phase 3: mint follow-ups once all phase-2 searches are recorded and nothing else is pending
    phase2_ready = [c for c in ready if c["call_id"].startswith(("cnt_", "s_"))]
    if not phase2_ready and not waiting:
        fp = os.path.join(d, "followup_mints.json")
        top = load_json(fp)
        if top is None:  # freeze the follow-up choice once, from phase-2 posts only
            p2 = {k: v for k, v in done.items() if not k.startswith("m_")}
            top = rank_mints(build_posts(d, p2))[: b["mint_followups"]]
            write_json(fp, top)
        start24 = iso_z(parse_time(W1) - dt.timedelta(hours=24))
        for m in top:
            mk = m["mint"][:8]
            add(f"m_{mk}_cnt", "get_posts_counts_recent", count_args(m["mint"], start24, W1))
            add(f"m_{mk}_s", "search_posts_all", search_args(m["mint"], W0, W1, n=n))
    return ready, waiting


def cmd_next(a):
    d = scan_dir(a.run_dir)
    plan = load_json(os.path.join(d, "plan.json"))
    if not plan:
        print(json.dumps({"status": "ERROR", "why": "run plan first"}))
        return 2
    ledger = load_ledger(d)
    b = plan["budget"]
    used = len(ledger)
    cap = b["per_run_hard_cap"]
    last_rate = next((r["rate"] for r in reversed(ledger) if r.get("rate")), None)
    if last_rate and last_rate["day_left"] < b["stop_when_day_remaining_below"]:
        print(json.dumps({"status": "DONE", "why": f"daily X reads low ({last_rate['day_left']} left); stopping to protect other routines", "used": used}))
        return 0
    ready, waiting = compute_calls(plan, ledger, d)
    room = cap - used
    if not ready:
        print(json.dumps({"status": "WAIT_FOR_RECORD" if waiting else "DONE", "used": used, "cap": cap}))
        return 0
    if room <= 0:
        print(json.dumps({"status": "DONE", "why": "per-run budget reached", "used": used, "cap": cap,
                          "skipped": [c["call_id"] for c in ready]}))
        return 0
    limit = min(room, b["max_parallel_calls"])
    if last_rate:
        if last_rate["minute_left"] < b["wait_when_minute_remaining_below"]:
            print(json.dumps({"status": "WAIT", "until_utc": last_rate["minute_resets_at"],
                              "why": "X per-minute reads nearly used; wait until the minute resets, then call next again"}))
            return 0
        limit = min(limit, max(1, last_rate["minute_left"] - 2))
    out = {"status": "CALL", "used": used, "cap": cap, "calls": ready[:limit]}
    print(json.dumps(out, indent=1))
    return 0


def cmd_record(a):
    d = scan_dir(a.run_dir)
    plan = load_json(os.path.join(d, "plan.json"))
    ledger = load_ledger(d)
    have = {r["call_id"] for r in ledger}
    expected = {c["call_id"]: c for c in compute_calls(plan, ledger, d)[0]}
    lp = os.path.join(d, "ledger.jsonl")
    res = []
    for cid, path in a.call:
        if cid in have:
            res.append({"call_id": cid, "status": "already_recorded"})
            continue
        text, used_path, resolved, resolve_notes = read_saved_result(path)
        payload, rate, notes = parse_raw(text)
        notes = resolve_notes + list(notes)
        seq = len(ledger) + 1
        dst = os.path.join(d, "raw", f"{seq:03d}_{cid}.txt")
        shutil.copyfile(used_path, dst)
        os.chmod(dst, 0o444)
        meta = (payload or {}).get("meta", {}) if isinstance(payload, dict) else {}
        errs = (payload or {}).get("errors") if isinstance(payload, dict) else None
        row = {"seq": seq, "call_id": cid, "recorded_pt": pt_label(now_utc()), "raw": dst, "source_file": path,
               "tool": expected.get(cid, {}).get("tool"), "arguments": expected.get(cid, {}).get("arguments"),
               "result_count": meta.get("result_count", meta.get("total_tweet_count")),
               "next_token": meta.get("next_token"), "rate": rate, "notes": notes[:8],
               "ok": payload is not None and not (errs and not payload.get("data")), "errors": errs}
        if resolved:
            row["source_was_truncated"] = True
            row["resolved_full_file"] = used_path
        if cid not in expected:
            row["unplanned"] = True
        with open(lp, "a") as f:
            f.write(json.dumps(row) + "\n")
        ledger.append(row)
        have.add(cid)
        rec = {"call_id": cid, "seq": seq, "ok": row["ok"], "result_count": row["result_count"],
               "has_next": bool(row["next_token"])}
        if resolved:
            rec["resolved_full_file"] = used_path
        res.append(rec)
    print(json.dumps(res, indent=1))
    return 0


# ---------- normalize ----------
def post_kind(tw):
    refs = {r.get("type") for r in tw.get("referenced_tweets", []) or []}
    if "retweeted" in refs:
        return "retweet"
    if "quoted" in refs:
        return "quote"
    if "replied_to" in refs:
        return "reply"
    return "original"


def build_posts(d, ledger_by_id):
    posts, users, ref_tweets = {}, {}, {}
    for cid, row in sorted(ledger_by_id.items(), key=lambda kv: kv[1]["seq"]):
        if row.get("tool") == "get_posts_counts_recent" or cid.startswith(("cnt_",)) or cid.endswith("_cnt"):
            continue
        payload, _, _ = parse_raw(open(row["raw"]).read())
        if not isinstance(payload, dict):
            continue
        inc = payload.get("includes", {}) or {}
        for u in inc.get("users", []) or []:
            users[u["id"]] = u
        for t in inc.get("tweets", []) or []:
            ref_tweets[t["id"]] = t
        qs = cid.split("_")[1] if cid.startswith("s_") else ("M" if cid.startswith("m_") else "?")
        for tw in payload.get("data", []) or []:
            p = posts.get(tw["id"])
            if p:
                if qs not in p["query_sets"]:
                    p["query_sets"].append(qs)
                continue
            posts[tw["id"]] = {"id": tw["id"], "raw": tw, "query_sets": [qs], "first_call": cid}
    out = []
    for pid, p in posts.items():
        tw = p["raw"]
        u = users.get(tw.get("author_id"), {})
        uname = u.get("username")
        if not uname:
            m = re.search(r"x\.com/([A-Za-z0-9_]{1,15})/status/", tw.get("url", ""))
            uname = m.group(1) if m else None
        kind = post_kind(tw)
        ref_texts = []
        for r in tw.get("referenced_tweets", []) or []:
            rt = ref_tweets.get(r["id"])
            if rt:
                ref_texts.append(rt.get("text", ""))
        text = tw.get("text", "")
        own_mints = find_mints(text)
        ref_mints = [m for t in ref_texts for m in find_mints(t) if m not in own_mints]
        tickers = [c["tag"] for c in (tw.get("entities", {}) or {}).get("cashtags", []) or []] or TICKER_RE.findall(text)
        created = tw.get("created_at")
        out.append({
            "id": pid, "url": tw.get("url") or (f"https://x.com/{uname}/status/{pid}" if uname else None),
            "author_id": tw.get("author_id"), "username": uname,
            "author_created_at": u.get("created_at"), "author_followers": (u.get("public_metrics") or {}).get("followers_count"),
            "kind": kind, "created_at_utc": created, "created_pt": pt_label(created) if created else None,
            "text": text, "mints": own_mints, "mints_via_referenced": ref_mints,
            "tickers": list(dict.fromkeys(tickers)), "claim_multiples": claim_multiples(text),
            "call_phrase": bool(CALL_PHRASE_RE.search(text)), "norm_text": normalize_text(text),
            "query_sets": p["query_sets"], "metrics": tw.get("public_metrics"),
            "referenced": [r.get("id") for r in tw.get("referenced_tweets", []) or []],
        })
    out.sort(key=lambda x: x["created_at_utc"] or "")
    return out


def mint_table(posts):
    table = {}
    for p in posts:
        for m in p["mints"] + p["mints_via_referenced"]:
            if m == CCAT_MINT:
                continue
            t = table.setdefault(m, {"mint": m, "posts": 0, "original_accounts": set(), "quote_accounts": set(),
                                     "retweet_accounts": set(), "reply_accounts": set(), "tickers": set(),
                                     "claim_posts": 0, "first_utc": None, "last_utc": None, "urls": [],
                                     "query_sets": set(), "texts": {}})
            t["posts"] += 1
            if p["username"]:
                t[f"{p['kind']}_accounts"].add(p["username"])
            t["tickers"].update(p["tickers"])
            t["query_sets"].update(p["query_sets"])
            if p["claim_multiples"] or p["call_phrase"]:
                t["claim_posts"] += 1
            c = p["created_at_utc"]
            if c:
                t["first_utc"] = min(filter(None, [t["first_utc"], c]))
                t["last_utc"] = max(filter(None, [t["last_utc"], c]))
            if p["url"] and len(t["urls"]) < 40:
                t["urls"].append(p["url"])
            if p["kind"] in ("original", "quote") and p["username"] and len(p["norm_text"]) >= 20:
                t["texts"].setdefault(p["norm_text"], set()).add(p["username"])
    return table


def rank_mints(posts):
    rows = []
    for m, t in mint_table(posts).items():
        rows.append({"mint": m, "n_original": len(t["original_accounts"]),
                     "n_promoters": len(t["original_accounts"] | t["quote_accounts"]), "n_any": len(set().union(
            t["original_accounts"], t["quote_accounts"], t["retweet_accounts"], t["reply_accounts"])), "posts": t["posts"],
            "claim_posts": t["claim_posts"]})
    rows.sort(key=lambda r: (-r["n_promoters"], -r["n_original"], -r["claim_posts"], -r["posts"], r["mint"]))
    return rows


def cmd_summary(a):
    d = scan_dir(a.run_dir)
    plan = load_json(os.path.join(d, "plan.json"))
    ledger = load_ledger(d)
    by_id = {r["call_id"]: r for r in ledger}
    posts = build_posts(d, by_id)
    table = mint_table(posts)
    mints = []
    for m, t in table.items():
        copied = [{"text": k[:120], "accounts": len(v)} for k, v in t["texts"].items() if len(v) >= 2]
        copied.sort(key=lambda x: -x["accounts"])
        mints.append({
            "mint": m, "tickers": sorted({x.upper() for x in t["tickers"]}), "posts": t["posts"], "claim_posts": t["claim_posts"],
            "distinct_original_accounts": len(t["original_accounts"]),
            "distinct_promoting_accounts": len(t["original_accounts"] | t["quote_accounts"]),
            "distinct_quote_accounts": len(t["quote_accounts"]),
            "distinct_retweet_accounts": len(t["retweet_accounts"]),
            "distinct_reply_accounts": len(t["reply_accounts"]),
            "first_pt": pt_label(t["first_utc"]) if t["first_utc"] else None,
            "last_pt": pt_label(t["last_utc"]) if t["last_utc"] else None,
            "copied_text_clusters": copied[:5],
            "triage_3plus_original_same_text": any(c["accounts"] >= 3 for c in copied),
            "query_sets": sorted(t["query_sets"]), "urls": t["urls"],
            "_private_accounts": {k: sorted(t[f"{k}_accounts"]) for k in ("original", "quote", "retweet", "reply")},
        })
    mints.sort(key=lambda r: (-r["distinct_promoting_accounts"], -r["distinct_original_accounts"], -r["posts"]))
    # coverage
    unread = [r["call_id"] for r in ledger if r.get("next_token") and (r.get("result_count") or 0) > 0 and r["call_id"].startswith("s_")
              and not any(x["call_id"].startswith(r["call_id"].rsplit("_p", 1)[0] + "_p") and x["seq"] > r["seq"] for x in ledger)]
    counts = {}
    for k in ("A", "B1", "B2"):
        r = by_id.get(f"cnt_{k}")
        if r:
            pl, _, _ = parse_raw(open(r["raw"]).read())
            counts[k] = ((pl or {}).get("meta") or {}).get("total_tweet_count")
    kinds = {}
    for p in posts:
        kinds[p["kind"]] = kinds.get(p["kind"], 0) + 1
    last_rate = next((r["rate"] for r in reversed(ledger) if r.get("rate")), None)
    summary = {
        "generated_pt": pt_label(now_utc()), "window_pt": (plan or {}).get("window_pt"),
        "calls_used": len(ledger), "calls_cap": (plan or {}).get("budget", {}).get("per_run_hard_cap"),
        "failed_calls": [r["call_id"] for r in ledger if not r.get("ok")],
        "x_reads_left_after": last_rate,
        "matching_post_counts_6h": counts, "posts_collected": len(posts), "posts_by_kind": kinds,
        "distinct_authors": len({p["username"] for p in posts if p["username"]}),
        "distinct_original_authors": len({p["username"] for p in posts if p["username"] and p["kind"] == "original"}),
        "unread_pages_after": unread,
        "sample_note": "Bounded sample: recency-ordered, 25/call; slices not paged except the busiest; counts show full matching volume. Shared text alone does not prove payment, common ownership or coordination.",
        "mints": mints,
    }
    write_json(os.path.join(d, "posts.json"), posts)
    try:   # Dec 24 2026: archive CA posts into the X CA Receipt Vault; a failure here never breaks the scan
        sys.path.insert(0, "/workspace/tools/x-ca-vault")
        import feed_scanners as _vault_feed
        _vault_feed.feed_file(os.path.join(d, "posts.json"), "redflags", _vault_feed.vault.connect())
    except Exception as e:
        print(f"receipt vault feed skipped: {type(e).__name__}: {e}", file=sys.stderr)
    write_json(os.path.join(d, "summary.json"), summary)
    digest = {k: summary[k] for k in ("window_pt", "calls_used", "calls_cap", "failed_calls", "matching_post_counts_6h",
                                       "posts_collected", "posts_by_kind", "distinct_authors", "distinct_original_authors", "unread_pages_after")}
    digest["top_mints"] = [{k: m[k] for k in ("mint", "tickers", "posts", "distinct_promoting_accounts", "distinct_original_accounts", "distinct_quote_accounts",
                                              "distinct_retweet_accounts", "triage_3plus_original_same_text", "first_pt", "last_pt")}
                           for m in mints[:12]]
    print(json.dumps(digest, indent=1))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("plan"); p.add_argument("--run-dir", required=True); p.add_argument("--end", default="now")
    p.add_argument("--hours", type=float); p.add_argument("--force", action="store_true")
    p = sp.add_parser("next"); p.add_argument("--run-dir", required=True)
    p = sp.add_parser("record"); p.add_argument("--run-dir", required=True)
    p.add_argument("--call", nargs=2, action="append", metavar=("CALL_ID", "FILE"), required=True)
    p = sp.add_parser("summary"); p.add_argument("--run-dir", required=True)
    a = ap.parse_args(argv)
    return {"plan": cmd_plan, "next": cmd_next, "record": cmd_record, "summary": cmd_summary}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

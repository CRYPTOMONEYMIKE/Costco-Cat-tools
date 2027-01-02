"""Deeper, bounded scan for busy callers. Public read-only RPC and a local per-wallet cache."""
import copy
import fcntl
import json
import os
import tempfile
import threading
import time
from pathlib import Path

from . import analyze, labels
from .addresses import is_solana_address
from .net import RPC_HOSTS, READ_METHODS, BudgetExceeded, RpcReadError, _check_url, http_json

DEADLINE = 30.0
MAX_FETCH = 300
MAX_CALLS = 700
WORKERS = 8
SIG_PAGE = 1000
MAX_PAGES = 3
CACHE_VERSION = 1
# Covers the newest 3,000 signatures plus up to 3,000 remembered pending signatures.
MAX_CACHED = 2 * MAX_PAGES * SIG_PAGE
MAX_CACHE_FILES = 400
DEFAULT_CACHE = Path(__file__).resolve().parent.parent / "history_cache"
TX_OPTS = {"encoding": "jsonParsed", "commitment": "confirmed", "maxSupportedTransactionVersion": 1}


class DeepRPC:
    """Thread-safe public RPC client with a shared budget and cancellable daemon workers."""

    def __init__(self, transport=None, hosts=None, deadline=DEADLINE, max_calls=MAX_CALLS,
                 timeout=5.0, workers=WORKERS):
        self.transport = transport or http_json
        self.hosts = list(hosts or RPC_HOSTS)
        self.started = time.monotonic()
        self.deadline = float(deadline)
        self.max_calls = max_calls
        self.timeout = timeout
        self.workers = workers
        self.calls = 0
        self.retries = 0
        self.lock = threading.RLock()
        self.cancelled = threading.Event()
        self.cooldown = {}
        self.strikes = {}
        self.pruned = set()
        self.history_notes = set()

    def time_left(self):
        if self.cancelled.is_set():
            return 0.0
        return self.deadline - (time.monotonic() - self.started)

    def order(self):
        with self.lock:
            return [h for h in self.hosts if h not in self.pruned] + [h for h in self.hosts if h in self.pruned]

    def _penalize(self, host, limited):
        with self.lock:
            n = self.strikes.get(host, 0)
            self.strikes[host] = n + 1
            delay = min(4.0, 0.5 * (2 ** min(n, 3))) if limited else 2.0
            self.cooldown[host] = max(self.cooldown.get(host, 0), time.monotonic() + delay)
            if limited:
                self.retries += 1

    def on(self, host, method, params, reserve=0.0, account=False):
        if method not in READ_METHODS:
            raise RpcReadError("method not allowed")
        url = "https://%s/" % host
        _check_url(url)
        left = self.time_left() - reserve
        with self.lock:
            wait = self.cooldown.get(host, 0) - time.monotonic()
        if wait > 0:
            if wait >= left - 0.3:
                raise BudgetExceeded("time limit reached during RPC backoff")
            self.cancelled.wait(wait)
        with self.lock:
            left = self.time_left() - reserve
            cap = self.max_calls if account else max(0, self.max_calls - min(10, self.max_calls // 5))
            if left <= 0.3 or self.calls >= cap:
                raise BudgetExceeded("time or call limit reached")
            self.calls += 1
            call_id = self.calls
        try:
            payload = self.transport(url, {"jsonrpc": "2.0", "id": call_id, "method": method, "params": params},
                                     max(0.1, min(self.timeout, left)))
            if not isinstance(payload, dict):
                raise RpcReadError("RPC returned an unreadable response")
            if payload.get("error"):
                err = payload["error"]
                e = RpcReadError(str(err.get("message") if isinstance(err, dict) else err)[:120])
                if isinstance(err, dict) and err.get("code") in (429, -32429):
                    e.status = 429
                raise e
            if "result" not in payload:
                raise RpcReadError("RPC response missing result")
        except RpcReadError as e:
            status = getattr(e, "status", None)
            if status == 429 or (isinstance(status, int) and status >= 500):
                self._penalize(host, True)
            elif str(e).startswith("request failed"):
                self._penalize(host, False)
            raise
        except (OSError, ValueError) as e:
            self._penalize(host, False)
            raise RpcReadError("request failed (%s)" % type(e).__name__) from e
        with self.lock:
            if payload["result"] is not None:
                self.strikes[host] = 0
        return payload["result"]

    def call(self, method, params, reserve=0.0, missing=False, account=False, mark_pruned=True):
        """Return (result, host). With missing=True, try other hosts when the answer is null."""
        last = None
        saw_null = False
        null_host = None
        hosts = self.order()
        # Prefer hosts that are not cooling down, preserving the normal order otherwise.
        now = time.monotonic()
        with self.lock:
            hosts.sort(key=lambda h: self.cooldown.get(h, 0) > now)
        for attempt in range(len(hosts) + 1):
            host = hosts[attempt % len(hosts)]
            if saw_null and attempt >= len(hosts):
                break
            try:
                res = self.on(host, method, params, reserve=reserve, account=account)
            except BudgetExceeded:
                if saw_null:
                    return None, null_host
                raise
            except RpcReadError as e:
                last = e
                continue
            if res is None and missing:
                saw_null = True
                null_host = host
                continue
            if mark_pruned and saw_null and null_host:
                with self.lock:
                    self.pruned.add(null_host)
            return res, host
        if saw_null:
            return None, null_host
        raise last or RpcReadError("RPC failed")

    def parallel(self, jobs, fn, reserve=0.0, max_wait=None, on_result=None, enough=None):
        """Run bounded daemon workers and return completed results by index before the cutoff."""
        jobs = list(jobs)
        if not jobs:
            return {}
        cond = threading.Condition()
        state = {"next": 0, "done": 0, "stop": False}
        results = {}
        count = min(len(jobs), self.workers)

        def worker():
            try:
                while True:
                    with cond:
                        if state["stop"] or self.cancelled.is_set() or self.time_left() <= reserve:
                            return
                        i = state["next"]
                        if i >= len(jobs):
                            return
                        state["next"] += 1
                    try:
                        value = fn(jobs[i])
                    except BudgetExceeded:
                        # Remaining jobs were not attempted; don't count them as unavailable transactions.
                        with cond:
                            state["stop"] = True
                            cond.notify_all()
                        return
                    except RpcReadError as e:
                        value = e
                    with cond:
                        if not state["stop"] and not self.cancelled.is_set():
                            results[i] = value
                            if on_result:
                                on_result(jobs[i], value)
                            if enough and enough(value):
                                state["stop"] = True
                        cond.notify_all()
            finally:
                with cond:
                    state["done"] += 1
                    cond.notify_all()

        for _ in range(count):
            threading.Thread(target=worker, daemon=True).start()
        end = time.monotonic() + max(0.0, self.time_left() - reserve)
        if max_wait is not None:
            end = min(end, time.monotonic() + max_wait)
        with cond:
            while state["done"] < count and not state["stop"]:
                left = end - time.monotonic()
                if left <= 0 or self.cancelled.is_set():
                    break
                cond.wait(min(left, 0.2))
            state["stop"] = True
            return dict(results)


class Cache:
    def __init__(self, directory=None, enabled=True):
        configured = directory or os.environ.get("KOL_SIDE_WALLETS_CACHE") or DEFAULT_CACHE
        self.directory = Path(configured)
        self.enabled = enabled

    def _path(self, wallet):
        if not is_solana_address(wallet):
            raise ValueError("invalid wallet for cache")
        return self.directory / (wallet + ".json")

    def load(self, wallet):
        if not self.enabled:
            return {}
        try:
            p = self._path(wallet)
            if p.stat().st_size > 20_000_000:
                return {}
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("version") != CACHE_VERSION or d.get("wallet") != wallet:
                return {}
            entries = d.get("entries")
            if not isinstance(entries, dict):
                return {}
            out = {}
            for sig, raw in entries.items():
                e = _unpack(raw)
                if (isinstance(sig, str) and isinstance(e, dict) and isinstance(e.get("transfers"), list)
                        and e.get("skip") in (None, "swap", "other program", "failed")
                        and all(_valid_transfer(t) for t in e["transfers"])
                        and not _needs_sol_recheck(d, e)):
                    out[sig] = e
            return out
        except (OSError, ValueError, AttributeError, TypeError):
            return {}

    def load_pending(self, wallet):
        if not self.enabled:
            return []
        try:
            p = self._path(wallet)
            if p.stat().st_size > 20_000_000:
                return []
            d = json.loads(p.read_text(encoding="utf-8"))
            if d.get("version") != CACHE_VERSION or d.get("wallet") != wallet:
                return []
            pending = d.get("pending") or []
            out = [x for x in pending[:MAX_PAGES * SIG_PAGE]
                   if isinstance(x, dict) and isinstance(x.get("signature"), str)] if isinstance(pending, list) else []
            if d.get("sol_mass_filter") != 1 and isinstance(d.get("entries"), dict):
                known = {x["signature"] for x in out}
                for sig, raw in d["entries"].items():
                    e = _unpack(raw)
                    if (isinstance(sig, str) and sig not in known and isinstance(e, dict)
                            and isinstance(e.get("transfers"), list)
                            and all(isinstance(t, dict) for t in e["transfers"])
                            and _needs_sol_recheck(d, e)):
                        out.append({"signature": sig, "slot": e.get("slot"), "blockTime": e.get("block_time"), "err": None})
            return out
        except (OSError, ValueError, AttributeError, TypeError):
            return []

    def save(self, wallet, entries, pending=None, window=None):
        if not self.enabled or (not entries and not pending):
            return True
        tmp = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            p = self._path(wallet)
            with open(self.directory / ".lock", "a", encoding="utf-8") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                try:
                    merged = self.load(wallet)
                    merged.update(entries)
                    previous_pending = self.load_pending(wallet)
                    pending_map = {}
                    for source in ((pending,) if pending is not None else (previous_pending,)):
                        for x in source:
                            if x["signature"] not in merged:
                                pending_map[x["signature"]] = {
                                    "signature": x["signature"], "slot": x.get("slot"),
                                    "blockTime": x.get("blockTime"), "err": None}
                    if pending is not None:
                        for x in previous_pending:
                            if x["signature"] not in merged:
                                pending_map.setdefault(x["signature"], x)
                    saved_pending = sorted(pending_map.values(), key=_sort_key, reverse=True)[:MAX_PAGES * SIG_PAGE]
                    if len(merged) > MAX_CACHED:
                        current = set(window or ())
                        ranked = sorted(merged.items(),
                                        key=lambda kv: (kv[0] in current, _sort_key(kv[1])), reverse=True)
                        merged = dict(ranked[:MAX_CACHED])
                    fd, tmp = tempfile.mkstemp(prefix=".cache-", suffix=".tmp", dir=self.directory)
                    with os.fdopen(fd, "w", encoding="utf-8") as f:
                        json.dump({"version": CACHE_VERSION, "sol_mass_filter": 1, "wallet": wallet,
                                   "entries": {s: _pack(e) for s, e in merged.items()},
                                   "pending": saved_pending}, f,
                                  separators=(",", ":"))
                    os.replace(tmp, p)
                    tmp = None
                    files = sorted(self.directory.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
                    for old in files[MAX_CACHE_FILES:]:
                        old.unlink(missing_ok=True)
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)
            return True
        except (OSError, ValueError, TypeError):
            return False
        finally:
            if tmp:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass


def _pack(e):
    """Store transactions without usable transfers in a compact list."""
    ts = e["transfers"]
    if any(not t.get("skip") for t in ts):
        return e
    return [e.get("slot"), e.get("block_time"), e.get("skip"),
            sum(1 for t in ts if t.get("skip") == "mass distribution"),
            sum(1 for t in ts if t.get("skip") == "dust")]


def _unpack(e):
    if not isinstance(e, list):
        return e
    if (len(e) != 5 or not isinstance(e[3], int) or not isinstance(e[4], int)
            or not 0 <= e[3] <= 10000 or not 0 <= e[4] <= 10000):
        return None
    return {"slot": e[0], "block_time": e[1], "skip": e[2],
            "transfers": [{"skip": "mass distribution"} for _ in range(e[3])]
            + [{"skip": "dust"} for _ in range(e[4])]}


def _needs_sol_recheck(d, e):
    # v2 cached SOL transfers before SOL mass payouts were filtered.
    return d.get("sol_mass_filter") != 1 and any(t.get("kind") == "SOL" for t in e["transfers"])


def _valid_transfer(t):
    return isinstance(t, dict) and (
        t.get("skip") in ("mass distribution", "dust")
        or (t.get("direction") in ("in", "out") and isinstance(t.get("counterparty"), str)
            and t.get("kind") in ("SOL", "TOKEN") and isinstance(t.get("amount"), (int, float))
            and isinstance(t.get("asset"), str)))


def _sort_key(e):
    slot, bt = e.get("slot"), e.get("blockTime", e.get("block_time"))
    return (slot if isinstance(slot, (int, float)) else 0,
            bt if isinstance(bt, (int, float)) else 0)


def summarize(tx, wallet, s):
    e = {"slot": tx.get("slot") or s.get("slot"), "block_time": tx.get("blockTime") or s.get("blockTime"),
         "skip": None, "transfers": []}
    if (tx.get("meta") or {}).get("err"):
        e["skip"] = "failed"
        return e
    why = analyze.classify_swap(tx)
    if why:
        e["skip"] = "other program" if why.startswith("non-transfer") else "swap"
    else:
        e["transfers"] = analyze.extract_transfers(tx, wallet)
    return e


def select_transactions(pending, limit=MAX_FETCH):
    """Fetch mostly the newest unread transactions, plus a spread of older ones to look further back."""
    if len(pending) <= limit:
        return list(pending)
    if limit <= 0:
        return []
    recent_n = max(1, (limit * 2) // 3)
    recent = pending[:recent_n]
    older = pending[recent_n:]
    sample_n = limit - recent_n
    sampled = [older[min(len(older) - 1, int((i + 0.5) * len(older) / sample_n))]
               for i in range(sample_n)] if sample_n else []
    out = []
    # Start with a recent block, then interleave older samples so a time cutoff still covers both.
    out.extend(recent[:20])
    ri, si = 20, 0
    while ri < len(recent) or si < len(sampled):
        out.extend(recent[ri:ri + 2])
        ri += 2
        if si < len(sampled):
            out.append(sampled[si])
            si += 1
    return out


def _merge_signatures(responses):
    merged = {}
    for _, page in responses:
        for x in page:
            if isinstance(x, dict) and isinstance(x.get("signature"), str):
                merged.setdefault(x["signature"], x)
    return sorted(merged.values(), key=_sort_key, reverse=True)


def signature_page(client, wallet, before, reserve):
    opts = {"limit": SIG_PAGE, "commitment": "confirmed"}
    if before:
        opts["before"] = before
    first, host = client.call("getSignaturesForAddress", [wallet, opts], reserve=reserve)
    first = first if isinstance(first, list) else []
    responses = [(host, first)]
    incomplete = False
    if len(first) < SIG_PAGE:
        # A short page may mean the node pruned older history. Check the other public nodes.
        others = [h for h in client.order() if h != host]
        got = client.parallel(
            others, lambda h: client.on(h, "getSignaturesForAddress", [wallet, opts], reserve=reserve),
            reserve=reserve, max_wait=4.0,
            enough=lambda value: isinstance(value, list) and len(value) >= SIG_PAGE)
        for i, h in enumerate(others):
            alt = got.get(i)
            if isinstance(alt, list):
                responses.append((h, alt))
                first_slots = [_sort_key(x)[0] for x in first if isinstance(x, dict)]
                alt_slots = [_sort_key(x)[0] for x in alt if isinstance(x, dict)]
                if alt and (not first or min(alt_slots) < min(first_slots)):
                    with client.lock:
                        client.pruned.add(host)
            else:
                incomplete = True
    merged = _merge_signatures(responses)
    if len(first) < SIG_PAGE and merged:
        if any(len(page) >= SIG_PAGE for _, page in responses):
            # A full page continues with pagination; it does not mark the end of history.
            incomplete = False
        else:
            pages = {}
            for h, page in responses:
                pages.setdefault(h, set()).update(
                    x["signature"] for x in page
                    if isinstance(x, dict) and isinstance(x.get("signature"), str))
            all_sigs = {x["signature"] for x in merged}
            # One source must contain the whole merged page, and an independent source
            # must corroborate it. Empty answers from possibly pruned nodes do not count.
            confirmed = any(
                whole == all_sigs and other_host != h and bool(whole & other)
                for h, whole in pages.items()
                for other_host, other in pages.items())
            incomplete = not confirmed
    return merged, incomplete


class Progress:
    def __init__(self, wallet, exchanges, known, show_spam=False):
        self.lock = threading.RLock()
        self.wallet = wallet
        self.exchanges = exchanges
        self.known = known
        self.show_spam = show_spam
        self.entries = {}
        self.pending = []
        self.window = set()
        self.accounts = {}
        self.stats = {
            "mode": "deep", "signatures_seen": 0, "transactions_read": 0, "failed_skipped": 0,
            "swap_skipped": 0, "other_program_skipped": 0, "mass_distribution_skipped": 0,
            "dust_skipped": 0, "unavailable_transactions": 0, "excluded_counterparties": {},
            "cached_transactions": 0, "fetched_transactions": 0, "partial": False,
            "partial_reason": None, "history_exhausted": False,
        }

    def partial(self, reason):
        with self.lock:
            self.stats["partial"] = True
            if not self.stats["partial_reason"]:
                self.stats["partial_reason"] = reason

    def leads(self):
        stats = copy.deepcopy(self.stats)
        leads = {}
        hidden = {}
        times = []
        entries = sorted(self.entries.items(), key=lambda kv: _sort_key(kv[1]), reverse=True)
        for _, e in entries:
            if e.get("skip") == "failed":
                continue
            stats["transactions_read"] += 1
            if e.get("block_time"):
                times.append(e["block_time"])
        if times:
            stats["newest_block_time"] = max(times)
            stats["oldest_block_time"] = min(times)

        sent_to = {t["counterparty"] for _, e in entries for t in e["transfers"]
                   if not t.get("skip") and t["direction"] == "out"}
        for sig, e in entries:
            skip = e.get("skip")
            if skip == "failed":
                continue
            if skip == "swap":
                stats["swap_skipped"] += 1
                continue
            if skip == "other program":
                stats["other_program_skipped"] += 1
                continue
            for t in e["transfers"]:
                if t.get("skip") == "mass distribution":
                    stats["mass_distribution_skipped"] += 1
                    continue
                if t.get("skip") == "dust":
                    stats["dust_skipped"] += 1
                    continue
                cp = t["counterparty"]
                tr = {"signature": sig, "block_time": e.get("block_time"), "direction": t["direction"],
                      "asset": t["asset"], "amount": t["amount"], "kind": t["kind"],
                      "wallet_signed": bool(t.get("wallet_signed")),
                      "solscan": "https://solscan.io/tx/" + sig}
                unsolicited = t["direction"] == "in" and t["kind"] == "TOKEN" and not t.get("wallet_signed")
                # Keep a return transfer from a wallet the caller itself paid. Hide other unsolicited tokens.
                if unsolicited and cp not in sent_to and not self.show_spam:
                    hidden.setdefault(cp, []).append(tr)
                    continue
                tr["unsolicited_token"] = unsolicited
                lead = leads.setdefault(cp, {"wallet": cp, "transfers": [], "in": 0, "out": 0})
                lead[t["direction"]] += 1
                lead["transfers"].append(tr)
        return leads, hidden, stats

    @staticmethod
    def priority(lead):
        ts = lead["transfers"]
        if any(t.get("unsolicited_token") for t in ts) and all(t.get("unsolicited_token") for t in ts):
            return 3
        if lead["in"] and lead["out"]:
            return 0
        if lead["out"] or any(t["wallet_signed"] for t in ts):
            return 1
        return 2

    def ordered(self, leads):
        return sorted(leads, key=lambda c: (self.priority(leads[c]), -len(leads[c]["transfers"])))

    def result(self, client, timeout=False):
        with self.lock:
            leads, hidden, stats = self.leads()
            if timeout:
                stats["partial"] = True
                stats["partial_reason"] = "time limit reached"
            kept = []
            unchecked = 0
            for cp in self.ordered(leads):
                lead = leads[cp]
                why = analyze.counterparty_exclusion(cp, self.accounts.get(cp), self.exchanges, self.wallet)
                if why:
                    stats["excluded_counterparties"][why] = stats["excluded_counterparties"].get(why, 0) + 1
                    continue
                if cp not in self.accounts:
                    unchecked += 1
                    continue
                ts = lead["transfers"]
                signed = any(t["wallet_signed"] for t in ts)
                n = len(ts)
                priority = self.priority(lead)
                if priority == 3:
                    lead["strength"] = "possible spam"
                    lead["why"] = "incoming token transfer(s) the caller wallet did not sign; could be spam"
                elif priority == 0:
                    lead["strength"] = "stronger lead"
                    lead["why"] = "SOL or tokens moved both ways between the two wallets"
                elif lead["out"]:
                    lead["strength"] = "lead"
                    lead["why"] = "direct transfer signed by the caller wallet" + (" (%d transfers)" % n if n > 1 else "")
                elif signed:
                    lead["strength"] = "lead" if n >= 2 else "weak lead"
                    lead["why"] = "direct transfer signed by the caller wallet" + (" (%d transfers)" % n if n > 1 else "")
                else:
                    lead["strength"] = "weak lead"
                    lead["why"] = "incoming transfer(s) the caller wallet did not sign; could be unsolicited"
                lead["account_checked"] = True
                lead["label"] = analyze.LEAD_LABEL
                if cp in self.known:
                    lead["also_listed_caller"] = ", ".join(self.known[cp].get("handles", []))
                lead["transfer_count"] = n
                lead["transfers_total"] = n
                ts.sort(key=lambda t: t.get("block_time") or 0, reverse=True)
                lead["transfers"] = ts[:analyze.MAX_TX_PER_LEAD]
                kept.append(lead)
            if unchecked:
                stats["unchecked_counterparties"] = unchecked
                stats["partial"] = True
                stats["partial_reason"] = stats["partial_reason"] or (
                    "%d counterparty account(s) could not be checked and were left out" % unchecked)
            order = {"stronger lead": 0, "lead": 1, "weak lead": 2, "possible spam": 3}
            kept.sort(key=lambda l: (order[l["strength"]], -l["transfer_count"]))
            stats["leads_found"] = len(kept)
            stats["hidden_unsolicited_transfers"] = sum(len(v) for v in hidden.values())
            stats["hidden_unsolicited_wallets"] = len(hidden)
            stats["rpc_calls"] = client.calls
            stats["rpc_retries"] = client.retries
            hidden_out = [{"wallet": cp, "label": "Possible spam, evidence-based lead, not proof of ownership",
                           "transfers": v[:analyze.MAX_TX_PER_LEAD], "transfers_total": len(v)}
                          for cp, v in list(hidden.items())[:analyze.MAX_LEADS]]
            return {"leads": kept[:analyze.MAX_LEADS], "hidden_unsolicited": hidden_out, "stats": stats}


def find_links(wallet, client, cache=None, exchanges=None, known=None, show_spam=False,
               max_transactions=MAX_FETCH, progress=None):
    cache = cache if cache is not None else Cache(enabled=False)
    exchanges = labels.load_exchanges() if exchanges is None else exchanges
    p = progress or Progress(wallet, exchanges, known or {}, show_spam)
    reserve = min(6.0, client.deadline / 4)
    cached = cache.load(wallet)
    with p.lock:
        p.entries.update(cached)
        p.stats["cached_transactions"] = sum(1 for e in cached.values() if e.get("skip") != "failed")

    sigs = []
    seen = set()
    before = None
    exhausted = False
    for _ in range(MAX_PAGES):
        try:
            page, incomplete = signature_page(client, wallet, before, reserve)
        except RpcReadError as e:
            if not sigs and not cached:
                raise
            p.partial(str(e))
            break
        if incomplete:
            p.partial("some public RPC nodes could not confirm the available transaction history")
        new = [s for s in page if s["signature"] not in seen]
        for s in new:
            seen.add(s["signature"])
        sigs.extend(new)
        if len(page) < SIG_PAGE:
            exhausted = not incomplete
            break
        if not new:
            break
        before = page[-1]["signature"]
        unread = sum(1 for s in sigs if not s.get("err") and s["signature"] not in cached)
        if unread >= max_transactions:
            break

    # Remember unread signatures from earlier lookups if the current nodes return a shorter history.
    for s in cache.load_pending(wallet):
        if s["signature"] not in seen:
            seen.add(s["signature"])
            sigs.append(s)
    sigs.sort(key=_sort_key, reverse=True)

    todo = [s for s in sigs if not s.get("err")]
    pending = [s for s in todo if s["signature"] not in cached]
    wanted = select_transactions(pending, max_transactions)
    with p.lock:
        p.pending = list(pending)
        p.window = set(seen)
        p.stats["signatures_seen"] = len(sigs)
        p.stats["failed_skipped"] = len(sigs) - len(todo)
        p.stats["history_exhausted"] = exhausted

    def fetch(s):
        tx, _ = client.call("getTransaction", [s["signature"], dict(TX_OPTS)], reserve=reserve, missing=True,
                                mark_pruned=False)
        if not tx:
            return None
        try:
            return summarize(tx, wallet, s)
        except (AttributeError, TypeError, ValueError, KeyError, IndexError):
            return None

    def save_result(s, value):
        with p.lock:
            if isinstance(value, dict):
                p.entries[s["signature"]] = value
                p.stats["fetched_transactions"] += 1
            else:
                p.stats["unavailable_transactions"] += 1

    def persist():
        with p.lock:
            if client.cancelled.is_set():
                return True
            snapshot = dict(p.entries)
            return cache.save(wallet, snapshot, pending=[s for s in pending if s["signature"] not in snapshot],
                                  window=p.window)

    try:
        got = client.parallel(wanted, fetch, reserve=reserve, on_result=save_result)
        with p.lock:
            unread_left = len(pending) - p.stats["fetched_transactions"]
            unavailable = p.stats["unavailable_transactions"]
        if len(got) < len(wanted):
            p.partial("time or call limit reached")
        if unavailable:
            p.partial("%d transaction(s) could not be read" % unavailable)
        if unread_left > 0:
            p.partial("history scan limit reached; cached results let the next lookup continue")
        elif not exhausted:
            p.partial("scan window limit reached (newest %d signatures); older history was not checked"
                      % (MAX_PAGES * SIG_PAGE))

        # Save before account checks so even an interrupted account check keeps the decoded history.
        if not persist():
            with p.lock:
                p.stats["cache_warning"] = "Could not save the local cache."

        with p.lock:
            leads, _, _ = p.leads()
            cps = [cp for cp in p.ordered(leads)
                   if cp not in exchanges and cp not in labels.KNOWN_PROGRAMS and cp != wallet][:100]
        if cps and client.time_left() > 0.3:
            def check_accounts(chunk):
                res, _ = client.call("getMultipleAccounts",
                                     [chunk, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0},
                                              "commitment": "confirmed"}], account=True)
                return (res or {}).get("value") if isinstance(res, dict) else None

            def save_accounts(chunk, values):
                if isinstance(values, list):
                    with p.lock:
                        for a, v in zip(chunk, values, strict=False):
                            if v is None or isinstance(v, dict):
                                p.accounts[a] = v

            client.parallel([cps], check_accounts, on_result=save_accounts)
        return p.result(client)
    finally:
        persist()

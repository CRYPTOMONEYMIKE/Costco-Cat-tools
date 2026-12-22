"""Points-only prediction market engine for the Costco Cat Telegram group.

PLAY POINTS ONLY. No money, no tokens, no wallets, no payouts, no cash value, nothing redeemable.
State lives in SQLite (data/predict.db); every change is also appended to data/events.jsonl.
The `ledger` and `events` tables are append-only (SQLite triggers refuse UPDATE/DELETE).
Pure standard library. The clock is injectable so tests never sleep.
"""
import json, os, re, sqlite3, threading, time, datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
PT = ZoneInfo("America/Vancouver")
DEFAULTS = {
    "mode": "off",                 # off = bot ignores every command | admins = group admins only (testing) | public
    "thread_id": None,             # if set, commands only answered in this forum topic
    "start_points": 1000,
    "daily_points": 100,           # /dailypoints adds this once per Pacific day...
    "daily_cap": 1000,             # ...but never lifts the free balance above this
    "min_stake": 10,
    "max_stake_per_market": 500,   # total one member may put into one market
    "max_open_markets": 10,
    "max_new_markets_per_day": 5,  # per admin
    "max_market_days": 30,
    "options_min": 2, "options_max": 6,
    "leaderboard_size": 10,
    "user_cooldown_seconds": 2,
}
BANNED_TEXT = re.compile(r"(?i)\$?\bccat\b|\bwager\b|real money|\bcash\b|\bbetting\b|\bgambl|\bpayout in\b|\bairdrop\b|giveaway")
URL_RE = re.compile(r"(?i)(https?://|www\.|\b[a-z0-9-]+\.(?:com|net|org|io|xyz|app|fun|me|gg|co|ai|ca|so|ly)\b)")
SOL_ADDR = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
EVM_ADDR = re.compile(r"(?i)\b0x[0-9a-f]{40}\b")
DEX_LINK = re.compile(r"(?i)(pump\.fun|dexscreener\.com|jup\.ag|raydium\.io|birdeye\.so|photon|gmgn\.ai|bullx|moonshot|letsbonk|bonk\.fun|believe\.app|axiom\.trade)")
SRC_URL = re.compile(r"^https?://[^\s/]+\.[^\s/]+(/\S*)?$", re.I)

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(uid INTEGER PRIMARY KEY, name TEXT, balance INTEGER NOT NULL, joined INTEGER, last_daily TEXT);
CREATE TABLE IF NOT EXISTS markets(id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT NOT NULL, options TEXT NOT NULL,
  close_at INTEGER NOT NULL, created_by INTEGER, created_at INTEGER, status TEXT NOT NULL DEFAULT 'open',
  winner INTEGER, source TEXT, resolved_at INTEGER, resolved_by INTEGER, void_reason TEXT, thread_id INTEGER);
CREATE TABLE IF NOT EXISTS bets(id INTEGER PRIMARY KEY AUTOINCREMENT, market_id INTEGER NOT NULL, uid INTEGER NOT NULL,
  option INTEGER NOT NULL, amount INTEGER NOT NULL, ts INTEGER, payout INTEGER);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, uid INTEGER NOT NULL, delta INTEGER NOT NULL,
  reason TEXT NOT NULL, ref TEXT, balance_after INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, kind TEXT NOT NULL, data TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS ledger_no_update BEFORE UPDATE ON ledger BEGIN SELECT RAISE(ABORT,'ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS ledger_no_delete BEFORE DELETE ON ledger BEGIN SELECT RAISE(ABORT,'ledger is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'events are append-only'); END;
CREATE INDEX IF NOT EXISTS bets_market ON bets(market_id);
CREATE INDEX IF NOT EXISTS bets_user ON bets(uid);
"""

class PredictError(Exception):
    """Message is safe to show to group members."""

def load_config(path=None):
    cfg = dict(DEFAULTS)
    p = path or os.path.join(HERE, "config.json")
    try:
        cfg.update(json.load(open(p)))
    except FileNotFoundError:
        pass
    return cfg

def clean_name(name):
    """Display names go into group messages: no links, no @pings, no wallet-looking strings."""
    n = re.sub(r"\s+", " ", (name or "").strip())
    n = re.sub(r"(?i)https?://\S+|www\.\S+|t\.me\S*|@", "", n)
    n = SOL_ADDR.sub("", EVM_ADDR.sub("", n)).strip()
    n = re.sub(r"(?i)\b[a-z0-9-]+\.(com|net|org|io|xyz|app|fun|me|gg|co|ai|ca|so|ly)\b", "", n).strip()
    return (n or "Member")[:24]

def fmt_pt(ts):
    d = datetime.datetime.fromtimestamp(ts, PT)
    return d.strftime("%b %-d, %-I:%M %p PT")      # the group says "PT"; the offset comes from the system tzdata for America/Vancouver

def pt_day(ts):
    return datetime.datetime.fromtimestamp(ts, PT).strftime("%Y-%m-%d")

_TIME_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})[ T](\d{1,2})(?::(\d{2}))?\s*(am|pm)?$", re.I)
def parse_pt(text):
    """'2026-12-05 18:00' or '2026-12-05 6:30 pm' (Pacific, DST-aware) -> epoch seconds."""
    m = _TIME_RE.match((text or "").strip())
    if not m:
        raise PredictError("Close time must look like 2026-12-05 18:00 or 2026-12-05 6:30 pm (Pacific time).")
    y, mo, d, h, mi, ap = int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5] or 0), (m[6] or "").lower()
    if ap:
        if not 1 <= h <= 12: raise PredictError("Hour must be 1-12 with am/pm.")
        h = h % 12 + (12 if ap == "pm" else 0)
    try:
        dt = datetime.datetime(y, mo, d, h, mi, tzinfo=PT)
    except ValueError:
        raise PredictError("That date or time doesn't exist.")
    return int(dt.timestamp())

MONTH_ANCHOR = datetime.datetime(2026, 11, 30, tzinfo=PT)   # Monday; 4-week "monthly" blocks are counted from here
BADGES = ((100, "🥉"), (500, "🥈"), (1000, "🥇"))          # all-time points-earned milestones

def week_bounds(ts, weeks_back=0):
    """[Monday 00:00 Pacific, next Monday 00:00 Pacific) containing ts, shifted back weeks_back weeks."""
    d = datetime.datetime.fromtimestamp(ts, PT)
    mon = (d - datetime.timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    mon = mon - datetime.timedelta(weeks=weeks_back)
    return int(mon.timestamp()), int((mon + datetime.timedelta(weeks=1)).timestamp())

def four_week_bounds(ts, blocks_back=0):
    s, _ = week_bounds(ts)
    k = (datetime.datetime.fromtimestamp(s, PT).date() - MONTH_ANCHOR.date()).days // 7
    start = MONTH_ANCHOR + datetime.timedelta(weeks=(k // 4) * 4 - 4 * blocks_back)
    return int(start.timestamp()), int((start + datetime.timedelta(weeks=4)).timestamp())

def badge_for(pts):
    b = ""
    for thr, icon in BADGES:
        if pts >= thr: b = icon
    return b

def next_badge(pts):
    for thr, icon in BADGES:
        if pts < thr: return thr, icon
    return None

class Engine:
    def __init__(self, data_dir=None, clock=time.time, cfg=None):
        self.dir = data_dir or os.path.join(HERE, "data")
        os.makedirs(self.dir, exist_ok=True)
        self.clock = clock
        self.cfg = dict(DEFAULTS, **(cfg or {}))
        self.lock = threading.RLock()
        self.db = sqlite3.connect(os.path.join(self.dir, "predict.db"), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        self.jsonl = os.path.join(self.dir, "events.jsonl")

    def reload_cfg(self, cfg):
        with self.lock: self.cfg = dict(DEFAULTS, **cfg)

    def close(self):
        with self.lock: self.db.close()

    # ---------- internals ----------
    def now(self): return int(self.clock())

    def _tx(self):
        eng = self
        class T:
            def __enter__(s): eng.lock.acquire(); eng.db.execute("BEGIN IMMEDIATE"); return eng
            def __exit__(s, et, ev, tb):
                try: eng.db.execute("ROLLBACK" if et else "COMMIT")
                finally: eng.lock.release()
        return T()

    def _event(self, kind, **data):
        ts = self.now()
        self.db.execute("INSERT INTO events(ts,kind,data) VALUES(?,?,?)", (ts, kind, json.dumps(data, ensure_ascii=False)))
        with open(self.jsonl, "a") as f:
            f.write(json.dumps({"ts": ts, "kind": kind, **data}, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())

    def _move(self, uid, delta, reason, ref=None):
        self.db.execute("UPDATE users SET balance=balance+? WHERE uid=?", (delta, uid))
        bal = self.db.execute("SELECT balance FROM users WHERE uid=?", (uid,)).fetchone()[0]
        if bal < 0: raise PredictError("Not enough points.")
        self.db.execute("INSERT INTO ledger(ts,uid,delta,reason,ref,balance_after) VALUES(?,?,?,?,?,?)", (self.now(), uid, delta, reason, ref, bal))
        return bal

    def _user(self, uid, name=None):
        """Create on first sight (start grant). Must be called inside a transaction."""
        r = self.db.execute("SELECT * FROM users WHERE uid=?", (uid,)).fetchone()
        if r:
            if name and clean_name(name) != r["name"]:
                self.db.execute("UPDATE users SET name=? WHERE uid=?", (clean_name(name), uid))
            return r
        self.db.execute("INSERT INTO users(uid,name,balance,joined) VALUES(?,?,0,?)", (uid, clean_name(name), self.now()))
        self._move(uid, self.cfg["start_points"], "start_grant")
        self._event("user_joined", uid=uid, name=clean_name(name), start_points=self.cfg["start_points"])
        return self.db.execute("SELECT * FROM users WHERE uid=?", (uid,)).fetchone()

    def _market(self, mid):
        m = self.db.execute("SELECT * FROM markets WHERE id=?", (mid,)).fetchone()
        if not m: raise PredictError(f"No market #{mid}.")
        return m

    def _is_closed(self, m):
        return m["status"] != "open" or self.now() >= m["close_at"]

    @staticmethod
    def _opts(m): return json.loads(m["options"])

    # ---------- members ----------
    def mypoints(self, uid, name=None):
        with self._tx():
            u = self._user(uid, name)
            staked = self.db.execute("SELECT COALESCE(SUM(b.amount),0) FROM bets b JOIN markets m ON m.id=b.market_id WHERE b.uid=? AND m.status='open'", (uid,)).fetchone()[0]
            open_bets = [dict(r) for r in self.db.execute(
                "SELECT b.market_id, b.option, SUM(b.amount) amt FROM bets b JOIN markets m ON m.id=b.market_id WHERE b.uid=? AND m.status='open' GROUP BY b.market_id, b.option ORDER BY b.market_id", (uid,))]
            rk = self._ranked()
            pos = next((i + 1 for i, r in enumerate(rk) if r["uid"] == uid), None)
            daily_ok = u["last_daily"] != pt_day(self.now()) and u["balance"] < self.cfg["daily_cap"]
            return {"balance": u["balance"], "staked": staked, "total": u["balance"] + staked, "rank": pos, "ranked_total": len(rk),
                    "daily_available": daily_ok, "open_bets": open_bets}

    def claim_daily(self, uid, name=None):
        with self._tx():
            u = self._user(uid, name)
            day = pt_day(self.now())
            if u["last_daily"] == day:
                raise PredictError("You already took today's top-up. It resets at midnight Pacific.")
            if u["balance"] >= self.cfg["daily_cap"]:
                raise PredictError(f"No top-up needed, you have {u['balance']:,} free points (top-ups stop at {self.cfg['daily_cap']:,}).")
            amt = min(self.cfg["daily_points"], self.cfg["daily_cap"] - u["balance"])
            self.db.execute("UPDATE users SET last_daily=? WHERE uid=?", (day, uid))
            bal = self._move(uid, amt, "daily_topup", day)
            self._event("daily_topup", uid=uid, amount=amt, day=day)
            return {"added": amt, "balance": bal}

    # ---------- markets ----------
    def validate_text(self, s, what):
        if URL_RE.search(s) or SOL_ADDR.search(s) or EVM_ADDR.search(s):
            raise PredictError(f"The {what} can't contain links or wallet addresses.")
        if BANNED_TEXT.search(s):
            raise PredictError(f"The {what} can't mention money, betting words, giveaways or our own token. Play points only.")

    def create_market(self, admin_uid, question, options, close_at, thread_id=None, name=None):
        question = re.sub(r"\s+", " ", question or "").strip()
        options = [re.sub(r"\s+", " ", o or "").strip() for o in options]
        c = self.cfg
        if not 10 <= len(question) <= 200: raise PredictError("Question must be 10-200 characters.")
        if not c["options_min"] <= len(options) <= c["options_max"]: raise PredictError(f"Give {c['options_min']}-{c['options_max']} options.")
        if any(not 1 <= len(o) <= 40 for o in options): raise PredictError("Each option must be 1-40 characters.")
        if len({o.lower() for o in options}) != len(options): raise PredictError("Options must be different.")
        self.validate_text(question, "question")
        for o in options: self.validate_text(o, "option")
        with self._tx():
            now = self.now()
            if close_at <= now + 60: raise PredictError("Close time must be at least a minute from now.")
            if close_at > now + c["max_market_days"] * 86400: raise PredictError(f"Close time can be at most {c['max_market_days']} days out.")
            if self.db.execute("SELECT COUNT(*) FROM markets WHERE status='open' AND close_at>?", (now,)).fetchone()[0] >= c["max_open_markets"]:
                raise PredictError(f"Already {c['max_open_markets']} open markets. Resolve or close some first.")
            day_start = int(datetime.datetime.fromtimestamp(now, PT).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
            if self.db.execute("SELECT COUNT(*) FROM markets WHERE created_by=? AND created_at>=?", (admin_uid, day_start)).fetchone()[0] >= c["max_new_markets_per_day"]:
                raise PredictError(f"Daily limit of {c['max_new_markets_per_day']} new markets reached.")
            cur = self.db.execute("INSERT INTO markets(question,options,close_at,created_by,created_at,thread_id) VALUES(?,?,?,?,?,?)",
                                  (question, json.dumps(options, ensure_ascii=False), close_at, admin_uid, now, thread_id))
            mid = cur.lastrowid
            self._event("market_created", market=mid, by=admin_uid, question=question, options=options, close_at=close_at)
            return mid

    def predict(self, uid, name, mid, option, amount):
        """option is 1-based (as shown to members)."""
        c = self.cfg
        if not isinstance(amount, int) or amount < c["min_stake"]: raise PredictError(f"Minimum is {c['min_stake']} points.")
        with self._tx():
            self._user(uid, name)
            m = self._market(mid)
            if self._is_closed(m): raise PredictError(f"Market #{mid} is closed for predictions.")
            opts = self._opts(m)
            if not 1 <= option <= len(opts): raise PredictError(f"Pick an option from 1 to {len(opts)}.")
            prior = self.db.execute("SELECT option, SUM(amount) a FROM bets WHERE market_id=? AND uid=? GROUP BY option", (mid, uid)).fetchall()
            if prior and prior[0]["option"] != option:
                raise PredictError(f"You already predicted option {prior[0]['option']} on #{mid}. You can add to it, not switch sides.")
            have = prior[0]["a"] if prior else 0
            if have + amount > c["max_stake_per_market"]:
                raise PredictError(f"Max {c['max_stake_per_market']} points per market (you have {have} in).")
            bal = self._move(uid, -amount, "stake", f"m{mid}")
            self.db.execute("INSERT INTO bets(market_id,uid,option,amount,ts) VALUES(?,?,?,?,?)", (mid, uid, option, amount, self.now()))
            self._event("prediction", market=mid, uid=uid, option=option, amount=amount)
            v = self._view(m)
            tot_opt = v["options"][option - 1]["staked"]
            mine = have + amount
            return {"balance": bal, "my_total_on_option": mine, "pool": v["pool"], "option_staked": tot_opt,
                    "if_win_now": (v["pool"] * mine // tot_opt) if tot_opt else mine}

    def close_market(self, mid, by):
        with self._tx():
            m = self._market(mid)
            if m["status"] != "open": raise PredictError(f"Market #{mid} is already {m['status']}.")
            if self.now() >= m["close_at"]: raise PredictError(f"Market #{mid} already closed on its own.")
            self.db.execute("UPDATE markets SET close_at=? WHERE id=?", (self.now(), mid))
            self._event("market_closed_early", market=mid, by=by)

    def resolve(self, mid, option, source, by):
        source = (source or "").strip()
        if not SRC_URL.match(source) or len(source) > 300: raise PredictError("Resolving needs a source link (a normal https:// page).")
        if DEX_LINK.search(source): raise PredictError("Source can't be a trading or DEX link. Use a news, official or data page.")
        with self._tx():
            m = self._market(mid)
            if m["status"] != "open": raise PredictError(f"Market #{mid} is already {m['status']}.")
            if self.now() < m["close_at"]: raise PredictError(f"Market #{mid} is still open. Close it first with /closemarket {mid}.")
            opts = self._opts(m)
            if not 1 <= option <= len(opts): raise PredictError(f"Winning option must be 1 to {len(opts)}.")
            bets = [dict(r) for r in self.db.execute("SELECT * FROM bets WHERE market_id=? ORDER BY id", (mid,))]
            pool = sum(b["amount"] for b in bets)
            winners = [b for b in bets if b["option"] == option]
            wsum = sum(b["amount"] for b in winners)
            refunded = not winners
            if refunded:
                pays = {b["id"]: b["amount"] for b in bets}      # nobody picked it: everyone gets stake back
            else:
                pays = split_pool(pool, [(b["id"], b["amount"]) for b in winners])
                pays.update({b["id"]: 0 for b in bets if b["option"] != option})
            for b in bets:
                self.db.execute("UPDATE bets SET payout=? WHERE id=?", (pays[b["id"]], b["id"]))
            by_user = {}
            for b in bets: by_user[b["uid"]] = by_user.get(b["uid"], 0) + pays[b["id"]]
            for u, amt in by_user.items():
                if amt: self._move(u, amt, "refund_no_winner" if refunded else "payout", f"m{mid}")
            self.db.execute("UPDATE markets SET status='resolved',winner=?,source=?,resolved_at=?,resolved_by=? WHERE id=?", (option, source, self.now(), by, mid))
            self._event("market_resolved", market=mid, winner=option, source=source, by=by, pool=pool, refunded=refunded, payouts={str(k): v for k, v in by_user.items()})
            names = {r["uid"]: r["name"] for r in self.db.execute("SELECT uid,name FROM users")}
            top = sorted(((names.get(u, "Member"), a - sum(b["amount"] for b in bets if b["uid"] == u)) for u, a in by_user.items()), key=lambda t: -t[1])
            return {"question": m["question"], "winner": opts[option - 1], "option": option, "pool": pool, "bettors": len(by_user),
                    "winners": len({b["uid"] for b in winners}), "refunded": refunded, "source": source, "top": [t for t in top if t[1] > 0][:3]}

    def void(self, mid, reason, by):
        reason = re.sub(r"\s+", " ", reason or "").strip()
        if len(reason) < 3: raise PredictError("Give a short reason for voiding.")
        with self._tx():
            m = self._market(mid)
            if m["status"] != "open": raise PredictError(f"Market #{mid} is already {m['status']}.")
            bets = [dict(r) for r in self.db.execute("SELECT * FROM bets WHERE market_id=? ORDER BY id", (mid,))]
            by_user = {}
            for b in bets:
                self.db.execute("UPDATE bets SET payout=? WHERE id=?", (b["amount"], b["id"]))
                by_user[b["uid"]] = by_user.get(b["uid"], 0) + b["amount"]
            for u, amt in by_user.items(): self._move(u, amt, "refund_void", f"m{mid}")
            self.db.execute("UPDATE markets SET status='void',void_reason=?,resolved_at=?,resolved_by=? WHERE id=?", (reason[:200], self.now(), by, mid))
            self._event("market_voided", market=mid, by=by, reason=reason[:200], refunded_users=len(by_user), refunded=sum(by_user.values()))
            return {"question": m["question"], "refunded_users": len(by_user), "refunded": sum(by_user.values())}

    def _view(self, m):
        opts = self._opts(m)
        rows = self.db.execute("SELECT option, SUM(amount) s, COUNT(DISTINCT uid) n FROM bets WHERE market_id=? GROUP BY option", (m["id"],)).fetchall()
        st = {r["option"]: (r["s"], r["n"]) for r in rows}
        pool = sum(v[0] for v in st.values())
        o = []
        for i, name in enumerate(opts, 1):
            s, n = st.get(i, (0, 0))
            o.append({"n": i, "name": name, "staked": s, "bettors": n, "multiple": (pool / s) if s else None})
        return {"id": m["id"], "question": m["question"], "status": m["status"], "close_at": m["close_at"], "closed": self._is_closed(m),
                "pool": pool, "options": o, "winner": m["winner"], "source": m["source"], "void_reason": m["void_reason"]}

    def market(self, mid):
        with self.lock: return self._view(self._market(mid))

    def open_markets(self):
        with self.lock:
            return [self._view(m) for m in self.db.execute("SELECT * FROM markets WHERE status='open' ORDER BY close_at, id")]

    def pending_resolution(self):
        return [v for v in self.open_markets() if v["closed"]]

    # ---------- leaderboard / audit ----------
    def _ranked(self):
        """Rank by NET points earned from predictions (total points minus start and top-up grants),
        so claiming the daily top-up can't beat being right. Only members with a settled prediction appear."""
        rows = self.db.execute("""
          SELECT u.uid, u.name, u.balance,
            COALESCE((SELECT SUM(b.amount) FROM bets b JOIN markets m ON m.id=b.market_id WHERE b.uid=u.uid AND m.status='open'),0) staked,
            COALESCE((SELECT SUM(delta) FROM ledger l WHERE l.uid=u.uid AND l.reason IN ('start_grant','daily_topup')),0) grants,
            (SELECT COUNT(*) FROM bets b JOIN markets m ON m.id=b.market_id WHERE b.uid=u.uid AND m.status='resolved') settled,
            (SELECT COUNT(*) FROM bets b JOIN markets m ON m.id=b.market_id WHERE b.uid=u.uid AND m.status='resolved' AND b.payout>b.amount) wins
          FROM users u""").fetchall()
        out = [{"uid": r["uid"], "name": r["name"], "total": r["balance"] + r["staked"], "net": r["balance"] + r["staked"] - r["grants"],
                "settled": r["settled"], "wins": r["wins"], "joined": 0} for r in rows if r["settled"] > 0]
        out.sort(key=lambda r: (-r["net"], -r["total"], r["uid"]))
        return out

    def leaderboard(self, n=None):
        with self.lock: return self._ranked()[: n or self.cfg["leaderboard_size"]]

    # ---------- two boards: weekly (resets Monday 00:00 Pacific) + all-time (never resets) ----------
    def period_board(self, start_ts, end_ts):
        """Points earned from predictions on markets RESOLVED in [start_ts, end_ts), per member:
        sum(payout - stake). A market counts in the week it was resolved, so a prediction placed on
        Sunday and settled on Monday counts for the new week. Voided markets (full refunds) are ignored.
        Ties: the member whose earliest prediction in the period came first ranks higher."""
        rows = self.db.execute("""
          SELECT b.uid, u.name, SUM(COALESCE(b.payout,0) - b.amount) pts, MIN(b.ts) first_ts,
                 COUNT(DISTINCT b.market_id) settled,
                 COUNT(DISTINCT CASE WHEN b.payout > b.amount THEN b.market_id END) wins
          FROM bets b JOIN markets m ON m.id=b.market_id JOIN users u ON u.uid=b.uid
          WHERE m.status='resolved' AND m.resolved_at>=? AND m.resolved_at<?
          GROUP BY b.uid""", (int(start_ts), int(end_ts))).fetchall()
        out = [{"uid": r["uid"], "name": r["name"], "pts": r["pts"], "first_ts": r["first_ts"],
                "settled": r["settled"], "wins": r["wins"]} for r in rows]
        out.sort(key=lambda r: (-r["pts"], r["first_ts"] or 0, r["uid"]))
        return out

    def weekly_board(self, at_ts=None, weeks_back=0):
        """Weekly board for the Pacific Monday-Sunday week containing at_ts (default now), shifted back weeks_back weeks."""
        s, e = week_bounds(self.now() if at_ts is None else at_ts, weeks_back)
        return {"start": s, "end": e, "rows": self.period_board(s, e)}

    def four_week_board(self, at_ts=None, blocks_back=0):
        """Monthly grand-prize window: 4 consecutive Monday-Sunday Pacific weeks (block anchored at MONTH_ANCHOR)."""
        s, e = four_week_bounds(self.now() if at_ts is None else at_ts, blocks_back)
        return {"start": s, "end": e, "rows": self.period_board(s, e)}

    def alltime_board(self):
        """All-time points earned from predictions (never resets), with milestone badges."""
        first = {r["uid"]: r["f"] for r in self.db.execute("SELECT uid, MIN(ts) f FROM bets GROUP BY uid")}
        out = []
        for r in self._ranked():
            out.append(dict(r, pts=r["net"], first_ts=first.get(r["uid"]), badge=badge_for(r["net"]), next_badge=next_badge(r["net"])))
        out.sort(key=lambda r: (-r["pts"], r["first_ts"] or 0, r["uid"]))
        return out

    def audit(self):
        """Invariants. Returns a list of problems (empty = healthy)."""
        with self.lock:
            q = lambda s, *a: self.db.execute(s, a).fetchone()[0]
            problems = []
            for r in self.db.execute("SELECT uid, balance, (SELECT COALESCE(SUM(delta),0) FROM ledger WHERE uid=users.uid) s FROM users"):
                if r["balance"] != r["s"]: problems.append(f"user {r['uid']}: balance {r['balance']} != ledger sum {r['s']}")
                if r["balance"] < 0: problems.append(f"user {r['uid']}: negative balance")
            issued = q("SELECT COALESCE(SUM(delta),0) FROM ledger WHERE reason IN ('start_grant','daily_topup')")
            held = q("SELECT COALESCE(SUM(balance),0) FROM users") + q("SELECT COALESCE(SUM(b.amount),0) FROM bets b JOIN markets m ON m.id=b.market_id WHERE m.status='open'")
            if issued != held: problems.append(f"conservation: issued {issued} != held {held}")
            for m in self.db.execute("SELECT id FROM markets WHERE status IN ('resolved','void')"):
                st = q("SELECT COALESCE(SUM(amount),0) FROM bets WHERE market_id=?", m["id"]); pay = q("SELECT COALESCE(SUM(payout),0) FROM bets WHERE market_id=?", m["id"])
                if st != pay: problems.append(f"market {m['id']}: staked {st} != paid {pay}")
            return problems

def split_pool(pool, shares):
    """Split `pool` (int) across [(key, stake)] in proportion to stake, exactly, by largest remainder.
    Ties on remainder go to the earlier entry. Sum of results == pool."""
    total = sum(s for _, s in shares)
    base, rem = {}, []
    for i, (k, s) in enumerate(shares):
        q, r = divmod(pool * s, total)
        base[k] = q; rem.append((-r, i, k))
    left = pool - sum(base.values())
    for _, _, k in sorted(rem)[:left]:
        base[k] += 1
    return base

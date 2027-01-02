"""Parity cases + Python outputs, compared with the Rug-Proof Simulator web TypeScript reference (parity_ref.mjs)."""
import datetime
import json
import math
import os
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # noqa: S404  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from rpsim import engine as E, sanitize as S, scoring as SC, share as SH, shuffle as SHU  # noqa: E402
from rpsim.data import MISSIONS, DEFAULT_CORRECT_SLOTS  # noqa: E402

VITE = "/workspace/tools/tokenomics-lab/reference/node_modules/.bin/vite-node"
BT = chr(96)


def enc(v):
    if isinstance(v, float) and not math.isfinite(v):
        return "NaN" if math.isnan(v) else ("Infinity" if v > 0 else "-Infinity")
    return v


def dec(v):
    if v == "NaN":
        return math.nan
    if v == "Infinity":
        return math.inf
    if v == "-Infinity":
        return -math.inf
    if v == "undef":
        return None
    return v


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures only
    c = {}
    handles = ["", "   ", "<img src=x onerror=alert(1)>Scout", "Cat<script>alert(1)<\/script>", "A&lt;B&gt;C",
               "Scout<>\"'" + BT, "Ru\u0000g\nProof", "WarehouseScoutHandleNameTooLong", "  Dock   Scout_7  ",
               "@pallet.scout", "a" * 80, "Hi\u0007There", "\uff33\uff43\uff4f\uff55\uff54", "\U0001F431 cat",
               "caf\u00e9 \u00d1and\u00fa", "\u200bzero\u200dwidth", "\u202eevil\u202c", "!!!", "___", "+-._",
               "123", "\u0661\u0662", "\u4e2d\u6587 \u540d\u5b57", "\u0410\u043b\u0435\u043a\u0441", "a\u0301bc",
               "x" * 23 + "\U0001F600", "x" * 22 + "\U0001F600\U0001F600", "\t\n spaced \u00a0 out \u3000",
               "&amp;&copy;&#169;&#x41;", "<a href='x'>link</a>", "<<>>", "a<b", "Costco Cat Scout",
               "\ufeffBOM", "semi;colon,comma", "slash/back\\slash", "emoji\U0001F680" * 6, "\u0130stanbul",
               "\u00df sharp", "MiXeD CaSe", "   leading", "trailing   ", "a" * 24, "a" * 25, "a" * 23 + " b",
               "\U0001D54F math", "\u2163 roman", "\u00bd half", None, 12, True, [], {}]
    alpha = list("abcXYZ019 @._+-<>&\"'" + BT + "/\\;:,!?#$%^*()[]{}|\u00e9\u4e2d\U0001F600\u200b\u0001\t\n\u00a0\ufb01\uff21")
    for _ in range(3000):
        handles.append("".join(rng.choice(alpha) for _ in range(rng.randint(0, 40))))
    c["sanitize"] = handles

    ranks = []
    for s in list(range(-5, 16)) + [0.5, 5.9, 6.0, 8.99, 9.0, -0.5, 1e9, -1e9]:
        for t in (None, 10, 5, 20):
            ranks.append([s, t])
    for s in (math.nan, math.inf, -math.inf):
        ranks.append([enc(s), None])
        ranks.append([enc(s), 10])
    for _ in range(500):
        ranks.append([rng.uniform(-3, 13), rng.choice([None, 10, 8])])
    c["rank"] = ranks
    c["streak"] = [[s, ok] for s in (-3, -1, 0, 1, 2, 5, 10, 0.5) for ok in (True, False)]
    prog = []
    for cur in list(range(-2, 14)) + [0.5, 3.7, 10.9]:
        for t in (None, 10, 5):
            prog.append([cur, t])
    for cur in (math.nan, math.inf, -math.inf):
        prog.append([enc(cur), None])
    c["progress"] = prog
    c["correct"] = [[m["id"], ch["id"]] for m in MISSIONS for ch in m["choices"]] + [[1, "zz"], [11, "1a"], [3, ""]]

    answers = []
    ids = [m["id"] for m in MISSIONS]
    for _ in range(1500):
        seq = []
        for _ in range(rng.randint(0, 25)):
            seq.append({"missionId": rng.choice(ids + [99]), "choiceId": "x", "correct": rng.random() < 0.5,
                        "firstTry": rng.random() < 0.7})
        answers.append(seq)
    answers.append([{"missionId": i, "choiceId": "x", "correct": True, "firstTry": True} for i in ids])
    c["answers"] = answers

    share = []
    for h in handles[:60]:
        for s in (0, 4, 5, 6, 7, 8, 9, 10, 11, -1, 3.5):
            share.append([h, s, None, None])
    for s in (math.nan, math.inf):
        share.append(["Dock Scout", enc(s), None, None])
    share.append(["Dock Scout", 9, 10, "Sharp Scout"])
    share.append(["Dock Scout", 2, 5, None])
    share.append(["Dock Scout", 2, 5, ""])
    c["share"] = share

    dates = [int(datetime.datetime(2026, 12, 25, 12, tzinfo=datetime.timezone.utc).timestamp() * 1000)]
    for _ in range(400):
        dates.append(rng.randint(0, 2_000_000_000_000))
    dates += [0, 951782400000, 1735689599999, 1735689600000]
    c["date"] = dates

    cert = []
    for h in handles[:40]:
        for s in (0, 5, 6, 9, 10, 12, -2):
            cert.append({"handle": h if isinstance(h, str) else "", "score": s, "total": 10,
                         "rank": rng.choice(["", "Rug-Proof Legend", "Sharp Scout"]), "completedOn": "December 25, 2026"})
    cert.append({"handle": "<script>x<\/script>Legend", "score": 10, "total": 10, "rank": "Rug-Proof Legend",
                 "completedOn": "December 23, 2026"})
    c["cert"] = cert

    seeds = list(range(0, 200)) + [2**31, 2**32 - 1, 2**32, -1, -7, 4294967297]
    c["rng"] = seeds
    c["shuffle"] = [[s, items] for s in seeds[:60] for items in (["a", "b", "c", "d"], ["a", "b", "c"], [], ["x"],
                                                                 [1, 2, 3, 4, 5])]
    c["seeds"] = seeds
    c["place"] = [[m["id"], slot] for m in MISSIONS for slot in (-2, -1, 0, 1, 2, 3, 4, 9)]
    c["slots"] = [DEFAULT_CORRECT_SLOTS, [0] * 10, [3, 3, 3], [1, 2]]

    sessions = []
    choice_ids = [ch["id"] for m in MISSIONS for ch in m["choices"]]
    for _k in range(1200):
        ops = []
        if rng.random() < 0.1:
            ops.append(["next", None])
        ops.append([rng.choice(["start", "restart"]), None])
        for _ in range(rng.randint(0, 70)):
            r = rng.random()
            if r < 0.42:
                ops.append(["pick", rng.randint(0, 3)])
            elif r < 0.50:
                ops.append(["choose", rng.choice(choice_ids + ["zz"])])
            elif r < 0.85:
                ops.append(["next", None])
            elif r < 0.93:
                ops.append(["retry", None])
            elif r < 0.96:
                ops.append(["restart", None])
            else:
                ops.append([rng.choice(["pick", "next"]), rng.randint(0, 5)])
        sessions.append({"seed": rng.choice(seeds), "ops": ops})
    c["sessions"] = sessions
    return c


def snap(state):
    m = E.current_mission(state)
    s = E.summary(state)
    return {"screen": state["screen"], "queue": state["queue"], "queueIndex": state["queueIndex"],
            "answers": state["answers"], "selectedChoiceId": state["selectedChoiceId"], "streak": state["streak"],
            "drillMode": state["drillMode"], "order": [[c["id"] for c in mm["choices"]] for mm in state["runMissions"]],
            "current": m["id"] if m else None, "score": s["score"], "rank": s["rank"], "missed": s["missed"],
            "firstMisses": s["firstMisses"], "recovered": s["recovered"]}


def py_sessions(sessions):
    out = []
    for sess in sessions:
        rng = SHU.create_seeded_rng(sess["seed"])
        state = E.initial_state()
        trace = [snap(state)]
        for op, arg in sess["ops"]:
            if op in ("start", "restart"):
                state = E.start_run(rng)
            elif op == "choose":
                state, _ = E.choose(state, arg)
            elif op == "pick":
                m = E.current_mission(state)
                if m and 0 <= arg < len(m["choices"]):
                    state, _ = E.choose(state, m["choices"][arg]["id"])
            elif op == "next":
                state, _ = E.continue_after_feedback(state)
            elif op == "retry":
                state, _ = E.retry_missed(state, rng)
            trace.append(snap(state))
        out.append(trace)
    return out


def mission_by_id(mid):
    for m in MISSIONS:
        if m["id"] == mid:
            return m
    return None


def py_outputs(c):
    o = {}
    o["missions"] = [MISSIONS, DEFAULT_CORRECT_SLOTS]
    o["sanitize"] = [[S.sanitize_handle(None if v is None else v),
                      S.clamp_handle_input(v) if isinstance(v, str) else None] for v in c["sanitize"]]
    o["rank"] = [SC.rank_for_score(dec(s)) if t is None else SC.rank_for_score(dec(s), dec(t)) for s, t in c["rank"]]
    o["streak"] = [SC.next_streak(a, b) for a, b in c["streak"]]
    o["progress"] = [SC.progress_label(dec(a)) if t is None else SC.progress_label(dec(a), dec(t))
                     for a, t in c["progress"]]
    o["correct"] = [SC.is_correct_choice(mission_by_id(mid) or {"choices": []}, cid) for mid, cid in c["correct"]]
    o["answers"] = [[SC.score_from_answers(a), SC.recovered_count(a), SC.missed_mission_ids(MISSIONS, a),
                     SC.first_try_missed_ids(a)] for a in c["answers"]]
    o["share"] = [SH.format_share_text(h, dec(s), None if t is None else dec(t), r) for h, s, t, r in c["share"]]
    o["date"] = [SH.format_completion_date(datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc))
                 for ms in c["date"]]
    o["cert"] = [SH.normalize_certificate_data(d) for d in c["cert"]]
    o["rng"] = []
    for seed in c["rng"]:
        r = SHU.create_seeded_rng(seed)
        o["rng"].append([r() for _ in range(12)])
    o["shuffle"] = [SHU.shuffle_choices(items, SHU.create_seeded_rng(s)) for s, items in c["shuffle"]]
    o["missionShuffle"] = [[[ch["id"] for ch in m["choices"]] for m in
                            SHU.shuffle_mission_choices(MISSIONS, SHU.create_seeded_rng(s))] for s in c["seeds"]]
    o["place"] = [[ch["id"] for ch in SHU.place_correct_choice(mission_by_id(mid)["choices"], slot)]
                  for mid, slot in c["place"]]
    o["slots"] = [[[ch["id"] for ch in m["choices"]] for m in SHU.with_default_correct_slots(MISSIONS, sl)]
                  for sl in c["slots"]]
    o["correctIdx"] = [SHU.correct_choice_index(m) for m in MISSIONS]
    o["sessions"] = py_sessions(c["sessions"])
    return o


def leaves(x):
    if isinstance(x, dict):
        return sum(leaves(v) for v in x.values()) if x else 1
    if isinstance(x, list):
        return sum(leaves(v) for v in x) if x else 1
    return 1


def groups(x):
    return len(x) if isinstance(x, (list, dict)) else 1


def norm(x):
    """Compare numbers as IEEE doubles; JSON prints integral doubles differently in JS and Python."""
    if isinstance(x, bool) or x is None or isinstance(x, str):
        return x
    if isinstance(x, (int, float)):
        return float(x)
    if isinstance(x, list):
        return [norm(v) for v in x]
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items()}
    return x


def diff(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in set(a) | set(b):
            diff(a.get(k, "<missing>"), b.get(k, "<missing>"), path + "." + str(k), out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            diff(x, y, path + "[%d]" % i, out)
    elif a != b:
        out.append((path, a, b))


def main():
    c = build_cases()
    path = os.path.join(HERE, ".parity_cases.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(c, f)
    ref = json.loads(subprocess.run([VITE, os.path.join(HERE, "parity_ref.mjs"), path], check=True,  # noqa: S603  # nosec B603
                                    capture_output=True, text=True).stdout)
    os.remove(path)
    py = json.loads(json.dumps(py_outputs(c)))
    mism = []
    total_groups = 0
    total_leaves = 0
    for k in sorted(set(ref) | set(py)):
        d = []
        diff(norm(ref.get(k)), norm(py.get(k)), k, d)
        mism += d
        total_groups += groups(ref.get(k))
        total_leaves += leaves(ref.get(k))
        print("%-14s groups=%-6d mismatches=%d" % (k, groups(ref.get(k)), len(d)))
    for m in mism[:20]:
        print("MISMATCH", repr(m)[:600])
    print("PARITY: %d case groups, %d leaf values, %d mismatches" % (total_groups, total_leaves, len(mism)))
    return 1 if mism else 0


if __name__ == "__main__":
    sys.exit(main())

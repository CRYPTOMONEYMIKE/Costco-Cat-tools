"""Scoring ported from the Rug-Proof Simulator web app src/lib/scoring.ts."""
import math

from .data import MISSION_COUNT


def js_is_finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def js_num_str(x):
    if isinstance(x, float) and math.isnan(x):
        return "NaN"
    if isinstance(x, float) and math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    if isinstance(x, float) and x.is_integer() and abs(x) < 1e21:
        return str(int(x))
    return str(x)


def is_correct_choice(mission, choice_id):
    for item in mission["choices"]:
        if item["id"] == choice_id:
            return bool(item.get("correct"))
    return False


def score_from_answers(answers):
    first_try = {}
    for answer in answers:
        if answer["missionId"] not in first_try:
            first_try[answer["missionId"]] = bool(answer["correct"] and answer["firstTry"])
    return sum(1 for correct in first_try.values() if correct)


def recovered_count(answers):
    first_try = {}
    latest = {}
    for answer in answers:
        if answer["missionId"] not in first_try:
            first_try[answer["missionId"]] = bool(answer["correct"] and answer["firstTry"])
        latest[answer["missionId"]] = answer["correct"]
    recovered = 0
    for mission_id, first in first_try.items():
        if not first and latest.get(mission_id):
            recovered += 1
    return recovered


def rank_for_score(score, total=MISSION_COUNT):
    safe = max(0, min(total, math.floor(score))) if js_is_finite(score) else 0
    if safe >= 9:
        return "Rug-Proof Legend"
    if safe >= 6:
        return "Sharp Scout"
    return "Needs More Drills"


def next_streak(current, correct):
    if not correct:
        return 0
    return max(0, current) + 1


def missed_mission_ids(missions, answers):
    latest = {}
    for answer in answers:
        latest[answer["missionId"]] = answer["correct"]
    return [m["id"] for m in missions if latest.get(m["id"]) is not True]


def first_try_missed_ids(answers):
    seen = set()
    missed = []
    for answer in answers:
        if answer["missionId"] in seen:
            continue
        seen.add(answer["missionId"])
        if not (answer["correct"] and answer["firstTry"]):
            missed.append(answer["missionId"])
    return missed


def _floor_or_nan(x):
    return x if isinstance(x, float) and not math.isfinite(x) else math.floor(x)


def progress_label(current, total=MISSION_COUNT):
    fl = _floor_or_nan(current)
    # JS Math.max/Math.min propagate NaN.
    if isinstance(fl, float) and math.isnan(fl):
        safe = fl
    else:
        safe = max(1, min(total, fl))
    return "Mission %s of %s" % (js_num_str(safe), js_num_str(total))

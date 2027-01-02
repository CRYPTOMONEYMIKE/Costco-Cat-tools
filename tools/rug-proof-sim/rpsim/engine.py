"""Bootcamp session state machine, ported from the web app src/App.tsx (startRun, choose, continueAfterFeedback,
retryMissed) so Telegram play follows exactly the same rules as the web version."""
import copy
import random  # nosec B311 - shuffles quiz choices only, not security

from .data import MISSIONS, MISSION_COUNT, clone_missions
from .scoring import (first_try_missed_ids, missed_mission_ids, next_streak, rank_for_score, recovered_count,
                      score_from_answers)
from .shuffle import shuffle_mission_choices


def initial_state():
    return {
        "screen": "welcome",
        "queue": [m["id"] for m in MISSIONS],
        "queueIndex": 0,
        "answers": [],
        "selectedChoiceId": None,
        "streak": 0,
        "drillMode": False,
        "runMissions": clone_missions(),
    }


def current_mission(state):
    queue = state["queue"]
    idx = state["queueIndex"]
    mid = queue[idx] if 0 <= idx < len(queue) else None
    if not mid:
        return None
    for mission in state["runMissions"]:
        if mission["id"] == mid:
            return mission
    return None


def first_try_already_recorded(answers, mission_id):
    return any(a["missionId"] == mission_id and a["firstTry"] for a in answers)


def default_rng():
    return random.random  # nosec B311 - shuffles quiz choices only


def start_run(rng=None):
    state = initial_state()
    state["screen"] = "mission"
    state["runMissions"] = shuffle_mission_choices(MISSIONS, rng or default_rng())
    return state


def choose(state, choice_id):
    """Pick a choice on the mission screen. Returns (new_state, changed)."""
    mission = current_mission(state)
    if not mission or state["screen"] != "mission":
        return state, False
    choice = None
    for c in mission["choices"]:
        if c["id"] == choice_id:
            choice = c
            break
    if choice is None:
        return state, False
    first_try = (not state["drillMode"]) and not first_try_already_recorded(state["answers"], mission["id"])
    answer = {"missionId": mission["id"], "choiceId": choice["id"], "correct": bool(choice["correct"]),
              "firstTry": first_try}
    streak = next_streak(state["streak"], bool(choice["correct"])) if first_try else state["streak"]
    new = copy.deepcopy(state)
    new["screen"] = "feedback"
    new["selectedChoiceId"] = choice["id"]
    new["answers"] = new["answers"] + [answer]
    new["streak"] = streak
    return new, True


def continue_after_feedback(state):
    if state["screen"] != "feedback":
        return state, False
    new = copy.deepcopy(state)
    next_index = state["queueIndex"] + 1
    new["selectedChoiceId"] = None
    if next_index >= len(state["queue"]):
        new["screen"] = "results"
        return new, True
    new["screen"] = "mission"
    new["queueIndex"] = next_index
    return new, True


def retry_missed(state, rng=None):
    ids = missed_mission_ids(MISSIONS, state["answers"])
    if len(ids) == 0 or state["screen"] != "results":
        return state, False
    new = copy.deepcopy(state)
    new["screen"] = "mission"
    new["queue"] = ids
    new["queueIndex"] = 0
    new["selectedChoiceId"] = None
    new["drillMode"] = True
    new["runMissions"] = shuffle_mission_choices(state["runMissions"], rng or default_rng())
    return new, True


def selected_choice(state):
    mission = current_mission(state)
    if not mission:
        return None
    for c in mission["choices"]:
        if c["id"] == state["selectedChoiceId"]:
            return c
    return None


def summary(state):
    score = score_from_answers(state["answers"])
    return {
        "score": score,
        "rank": rank_for_score(score),
        "total": MISSION_COUNT,
        "missed": missed_mission_ids(MISSIONS, state["answers"]),
        "firstMisses": first_try_missed_ids(state["answers"]),
        "recovered": recovered_count(state["answers"]),
    }

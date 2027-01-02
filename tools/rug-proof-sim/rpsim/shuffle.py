"""Choice shuffling ported from the Rug-Proof Simulator web app v2 src/lib/shuffle.ts."""
import math


def _u32(x):
    return x & 0xFFFFFFFF


def _imul(a, b):
    return _u32(_u32(a) * _u32(b))


class SeededRng:
    """createSeededRng(seed): mulberry32 with the same 32-bit arithmetic as the TypeScript version."""

    def __init__(self, seed):
        self.state = _u32(int(seed)) if isinstance(seed, (int, float)) and math.isfinite(seed) else 0

    def __call__(self):
        self.state = _u32(self.state + 0x6D2B79F5)
        state = self.state
        nxt = _imul(state ^ (state >> 15), 1 | state)
        nxt = _u32(nxt ^ _u32(nxt + _imul(nxt ^ (nxt >> 7), 61 | nxt)))
        return _u32(nxt ^ (nxt >> 14)) / 4294967296


def create_seeded_rng(seed):
    return SeededRng(seed)


def shuffle_choices(items, rng):
    nxt = list(items)
    for index in range(len(nxt) - 1, 0, -1):
        swap_with = math.floor(rng() * (index + 1))
        nxt[index], nxt[swap_with] = nxt[swap_with], nxt[index]
    return nxt


def place_correct_choice(choices, slot):
    correct_index = -1
    for i, choice in enumerate(choices):
        if choice.get("correct"):
            correct_index = i
            break
    if correct_index < 0:
        return list(choices)
    nxt = list(choices)
    correct = nxt.pop(correct_index)
    target = max(0, min(slot, len(nxt)))
    nxt.insert(target, correct)
    return nxt


def with_default_correct_slots(missions, slots):
    out = []
    for index, mission in enumerate(missions):
        m = dict(mission)
        m["choices"] = place_correct_choice(mission["choices"], slots[index] if index < len(slots) else 0)
        out.append(m)
    return out


def shuffle_mission_choices(missions, rng):
    out = []
    for mission in missions:
        m = dict(mission)
        m["choices"] = shuffle_choices(mission["choices"], rng)
        out.append(m)
    return out


def correct_choice_index(mission):
    for i, choice in enumerate(mission["choices"]):
        if choice.get("correct"):
            return i
    return -1

"""Mission catalog and constants for Rug-Proof Simulator.

missions.json was exported from the web app v2 src/data/missions.ts (MISSIONS, already placed in the default
correct-answer slots, plus DEFAULT_CORRECT_SLOTS) with vite-node, so the text is byte-identical to the reference."""
import copy
import json
import os

MISSION_COUNT = 10
DEFAULT_HANDLE = "Costco Cat Scout"
HANDLE_MAX_LENGTH = 24
CERT_WIDTH = 1200
CERT_HEIGHT = 675

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "missions.json"), encoding="utf-8") as _f:
    _DATA = json.load(_f)

MISSIONS = _DATA["missions"]
DEFAULT_CORRECT_SLOTS = list(_DATA["slots"])


def clone_missions(missions=None):
    return copy.deepcopy(MISSIONS if missions is None else missions)

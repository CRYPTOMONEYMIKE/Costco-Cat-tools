#!/usr/bin/env python3
"""unittest wrapper so `python3 -m unittest discover -s . -p 'test_phase*.py'` works.

The Phase 1-7 suites are plain scripts (they print PASS/FAIL and exit). Each script is run in its own
process from this folder, and the wrapper asserts exit code 0 and a "FAILS: 0" summary.
Run: python3 -m unittest discover -s . -p 'test_phase*.py'   (or: python3 test_phase7_suites_unittest.py)
"""
import glob
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

# GitHub staging (Dec 20 2026): fresh checkouts have no config.json (gitignored) and only the compressed
# blocklist. Prepare both from the committed templates so the suites run out of the box.
_cfg = os.path.join(HERE, "config.json")
_ex = os.path.join(HERE, "config.example.json")
if not os.path.exists(_cfg) and os.path.exists(_ex):
    import shutil
    shutil.copyfile(_ex, _cfg)
    print("setup: created config.json from config.example.json")
_bl = os.path.join(HERE, "job2a_phishing_drainer_domains.json")
if not os.path.exists(_bl) and os.path.exists(_bl + ".gz"):
    import gzip
    with gzip.open(_bl + ".gz", "rb") as _src, open(_bl, "wb") as _dst:
        _dst.write(_src.read())
    print("setup: unpacked job2a_phishing_drainer_domains.json.gz")
SUITES = sorted(f for f in glob.glob(os.path.join(HERE, "test_phase*.py"))
                if os.path.basename(f) != os.path.basename(__file__))
# Phase 9B: Market Safety Board suite (named test_market_safety_board.py)
_msb = os.path.join(HERE, "test_market_safety_board.py")
if os.path.exists(_msb):
    SUITES.append(_msb)
# Phase 11A: lookalike engine v2 suite (named test_lookalike_v2.py)
_la = os.path.join(HERE, "test_lookalike_v2.py")
if os.path.exists(_la):
    SUITES.append(_la)
# Phase 11B/11C: /presign + /drain suite is test_phase11bc_tools.py (already picked up by the test_phase*.py glob above).
# Phase 12A/12B: /admincheck + /scamcheck + /sendcheck + /sweeper + /approvals suite is test_phase12_tools.py (picked up by the glob above).
# Phase 13A: /nftcheck suite is test_phase13a_tools.py (picked up by the glob above).


class PhaseSuites(unittest.TestCase):
    pass


def _make(path):
    def test(self):
        p = subprocess.run([sys.executable, path], cwd=HERE, capture_output=True, text=True, timeout=900)
        summary = [l for l in p.stdout.splitlines() if "passed" in l]
        self.assertEqual(p.returncode, 0, f"{os.path.basename(path)} exited {p.returncode}\n{p.stdout[-3000:]}\n{p.stderr[-2000:]}")
        self.assertTrue(summary and "FAILS: 0" in summary[-1], f"{os.path.basename(path)}: {summary[-1:] }")
        print(f"{os.path.basename(path)}: {summary[-1]}")
    return test


for _p in SUITES:
    setattr(PhaseSuites, "test_" + os.path.basename(_p)[:-3], _make(_p))


if __name__ == "__main__":
    unittest.main(verbosity=2)

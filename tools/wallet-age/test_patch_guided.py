#!/usr/bin/env python3
"""Install test for patch_guided.py: fresh install, v1 upgrade, and re-run on the current bot all end identical
to the live v3 wiring for the guided hooks; a missing required file writes nothing."""
import importlib
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = "/workspace/telegram"
FRESH = os.path.join(HERE, "backups_before_change", "bot.py")   # bot before any guided change
V1 = os.path.join(HERE, "backups_before_change", "bot.py.before_v2")
os.environ["ALLOW_PATCH_GUIDED"] = "1"   # Dec 29 2026: the installer is disabled unless this is set (tests only)


def setup(src_bot):
    d = tempfile.mkdtemp(prefix="pg_test_")
    shutil.copy(src_bot, os.path.join(d, "bot.py"))
    for f in ("free_tools_menu.py", "config.json", "guided_tools.py", "guided_base.py", "dm_waiting.py"):
        shutil.copy(os.path.join(LIVE, f), os.path.join(d, f))
    return d


def run(d, args=()):
    os.environ["PATCH_TG_DIR"] = d
    sys.path.insert(0, HERE)
    import patch_guided
    importlib.reload(patch_guided)
    return patch_guided


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def guided_lines(text):
    return [ln for ln in text.splitlines() if "guided_tools" in ln]


class T(unittest.TestCase):
    def tearDown(self):
        os.environ.pop("PATCH_TG_DIR", None)

    def check_against_live(self, src):
        d = setup(src)
        try:
            pg = run(d)
            pg.main([])
            out = _read(os.path.join(d, "bot.py"))
            live = _read(os.path.join(LIVE, "bot.py"))
            self.assertEqual(guided_lines(out), guided_lines(live))
            self.assertIn("guided_tools.moderation_exempt(", out)
            self.assertNotIn("is_tool_command", out)
            self.assertLess(out.find("guided_tools.handle_private("), out.find("bag_watch_tg.handle_private("))
            compile(out, "bot.py", "exec")
            self.assertEqual(pg.main([]), [])      # second run: no changes
        finally:
            shutil.rmtree(d)

    def test_fresh_install(self):
        self.check_against_live(FRESH)

    def test_upgrade_from_v1(self):
        self.check_against_live(V1)

    def test_current_is_noop(self):
        d = setup(os.path.join(LIVE, "bot.py"))
        try:
            self.assertEqual(run(d).main([]), [])
        finally:
            shutil.rmtree(d)

    def test_missing_required_file_writes_nothing(self):
        d = setup(FRESH)
        try:
            os.remove(os.path.join(d, "dm_waiting.py"))
            before = _read(os.path.join(d, "bot.py"))
            pg = run(d)
            with self.assertRaises(pg.PatchError):
                pg.main([])
            self.assertEqual(_read(os.path.join(d, "bot.py")), before)
        finally:
            shutil.rmtree(d)


class Disabled(unittest.TestCase):
    def test_refuses_without_flag(self):
        import subprocess  # nosec B404 - test runs the local script
        env = dict(os.environ)
        env.pop("ALLOW_PATCH_GUIDED", None)
        env["PATCH_TG_DIR"] = tempfile.mkdtemp()
        p = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "patch_guided.py")],  # noqa: S603 # nosec B603
                           capture_output=True, text=True, env=env, check=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("DISABLED", p.stderr + p.stdout)
        self.assertEqual(os.listdir(env["PATCH_TG_DIR"]), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)

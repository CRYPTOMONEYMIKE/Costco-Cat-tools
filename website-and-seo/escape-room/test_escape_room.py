#!/usr/bin/env python3
"""Automated tests for the Costco Cat Safety Escape Room (#8).

Run:  python3 test_escape_room.py
Checks HTML/CSS/JS integrity, the 6 scenarios and their explanations,
banned wording, and the Pillow certificate generator. Uses only the
Python standard library, Node.js (for JS checks) and Pillow.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OFFICIAL_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
# same pattern the Costco Cat bot uses (telegram/redflags.py BANNED_WORDS)
_W = ["sc"+"am\w*", "ru"+"g", "ru"+"gs", "ru"+"gged", "ru"+"gpull\w*", "fra"+"ud\w*", "paid "+"sh"+"ill\w*", "avo"+"id\w*"]
BANNED = re.compile(r"(?i)\b(" + "|".join(_W) + r")\b")
TEXT_EXT = (".html", ".js", ".css", ".py", ".md", ".txt", ".json")


def rd(rel):
    with open(os.path.join(HERE, rel), encoding="utf-8") as f:
        return f.read()


def node(code):
    r = subprocess.run(["node", "-e", code], cwd=HERE, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return r.stdout


LOAD_ROOMS = r"""
const fs=require('fs'), vm=require('vm');
const ctx={console}; ctx.window=ctx;
ctx.document={readyState:'loading', addEventListener(){}};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('app.js','utf8'), ctx);
process.stdout.write(JSON.stringify({rooms: ctx.CCATEscapeRoom.ROOMS, tools: ctx.CCATEscapeRoom.TOOLS, ca: ctx.CCATEscapeRoom.OFFICIAL_CA}));
"""


class TagChecker(HTMLParser):
    VOID = {"meta", "link", "img", "br", "hr", "input", "source", "wbr"}

    def __init__(self):
        super().__init__()
        self.stack, self.errors, self.ids, self.refs = [], [], set(), []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            if a["id"] in self.ids:
                self.errors.append("duplicate id " + a["id"])
            self.ids.add(a["id"])
        for k in ("src", "href"):
            if k in a:
                self.refs.append(a[k])
        if tag not in self.VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append("unexpected </%s> (open: %s)" % (tag, self.stack[-3:]))
        else:
            self.stack.pop()


class TestFiles(unittest.TestCase):
    def test_required_files_exist(self):
        for f in ["index.html", "app.js", "styles.css", "generate_certificate.py", "test_escape_room.py",
                  "assets/ccat_mascot.jpg", "assets/mascot_data.js", "README.md"]:
            self.assertTrue(os.path.isfile(os.path.join(HERE, f)), "missing " + f)


class TestHtmlCssJs(unittest.TestCase):
    def setUp(self):
        self.html = rd("index.html")

    def test_doctype_and_viewport(self):
        self.assertTrue(self.html.lstrip().lower().startswith("<!doctype html>"))
        self.assertIn('name="viewport"', self.html)
        self.assertIn('lang="en"', self.html)

    def test_tags_balanced_and_ids_unique(self):
        p = TagChecker()
        p.feed(self.html)
        self.assertEqual(p.errors, [])
        self.assertEqual(p.stack, [], "unclosed tags: %s" % p.stack)

    def test_required_elements_present(self):
        p = TagChecker()
        p.feed(self.html)
        for i in ["screen-start", "screen-room", "screen-end", "start-btn", "choices", "feedback", "next-btn",
                  "score-num", "progress-num", "final-score", "cert-name", "make-cert-btn", "cert-canvas",
                  "download-btn", "tools-list", "again-btn"]:
            self.assertIn(i, p.ids, "missing element #" + i)

    def test_local_assets_exist_and_no_external_resources(self):
        p = TagChecker()
        p.feed(self.html)
        for ref in p.refs:
            self.assertFalse(re.match(r"(?i)^(https?:)?//", ref), "external resource " + ref)
            self.assertTrue(os.path.exists(os.path.join(HERE, ref)), "broken local reference " + ref)
        js = rd("app.js")
        self.assertNotRegex(js, r"""(fetch\(|XMLHttpRequest|https?://)""", "app.js must not call outside services")

    def test_script_tags_closed_properly(self):
        self.assertNotIn("<\\/script>", self.html)
        self.assertEqual(len(re.findall(r"<script\b[^>]*>", self.html)), len(re.findall(r"</script\s*>", self.html)))

    def test_js_syntax(self):
        for f in ["app.js", "assets/mascot_data.js"]:
            r = subprocess.run(["node", "--check", f], cwd=HERE, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        if os.path.exists(os.path.join(HERE, "tests_browser", "browser_check.js")):
            r = subprocess.run(["node", "--check", "tests_browser/browser_check.js"], cwd=HERE, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_js_loads_and_exposes_api(self):
        d = json.loads(node(LOAD_ROOMS))
        self.assertEqual(d["ca"], OFFICIAL_CA)

    def test_css_braces_balanced_and_mobile_rules(self):
        css = rd("styles.css")
        css_nc = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        self.assertEqual(css_nc.count("{"), css_nc.count("}"))
        self.assertIn("@media (min-width: 600px)", css)
        self.assertRegex(css, r"#cert-canvas \{[^}]*width: 100%")

    def test_python_files_compile(self):
        for f in ["generate_certificate.py", "test_escape_room.py"]:
            r = subprocess.run([sys.executable, "-m", "py_compile", f], cwd=HERE, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


class TestScenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = json.loads(node(LOAD_ROOMS))
        cls.rooms, cls.tools = d["rooms"], d["tools"]

    def test_exactly_six_rooms(self):
        self.assertEqual(len(self.rooms), 6)
        self.assertEqual([r["id"] for r in self.rooms], [1, 2, 3, 4, 5, 6])

    def test_required_scenario_topics(self):
        blob = [json.dumps(r, ensure_ascii=False).lower() for r in self.rooms]
        topics = {
            "fake airdrop": ["airdrop"],
            "copycat CCAT": ["ccat", "contract address"],
            "reclaim SOL drainer": ["reclaim", "sol"],
            "token-2022 trap": ["token-2022", "permanent delegate", "transfer fee"],
            "admin support seed phrase": ["admin", "seed phrase"],
            "bundled launch": ["bundle", "78%"],
        }
        for name, keys in topics.items():
            self.assertTrue(any(all(k in b for k in keys) for b in blob), "no room covers " + name)

    def test_each_room_has_scene_question_and_three_choices(self):
        for r in self.rooms:
            for k in ["title", "scene", "mock", "question", "emoji"]:
                self.assertTrue(str(r.get(k, "")).strip(), "room %s missing %s" % (r["id"], k))
            self.assertEqual(len(r["choices"]), 3, "room %s" % r["id"])
            self.assertEqual([c["key"] for c in r["choices"]], ["A", "B", "C"])

    def test_each_room_has_exactly_one_correct_choice(self):
        for r in self.rooms:
            self.assertEqual(sum(1 for c in r["choices"] if c["correct"]), 1, "room %s" % r["id"])

    def test_every_choice_has_plain_explanation(self):
        for r in self.rooms:
            for c in r["choices"]:
                self.assertGreaterEqual(len(c.get("plain", "").split()), 15,
                                        "room %s choice %s plain explanation too short" % (r["id"], c["key"]))

    def test_every_choice_has_technical_breakdown(self):
        for r in self.rooms:
            for c in r["choices"]:
                self.assertGreaterEqual(len(c.get("tech", "").split()), 15,
                                        "room %s choice %s technical breakdown too short" % (r["id"], c["key"]))

    def test_feedback_ui_shows_plain_then_deeper_breakdown(self):
        js = rd("app.js")
        self.assertIn("Deeper Technical Breakdown", js)
        self.assertIn("details class=", js)
        self.assertLess(js.index("<p class="), js.index("<summary>"))

    def test_score_and_tools_cta(self):
        html = rd("index.html")
        self.assertIn("Score <span id=\"score-num\">0</span>/6", html)
        self.assertEqual([t[0] for t in self.tools], ["/check", "/dev", "/twins", "/link", "/wallet", "/bundle", "/watch"])
        self.assertIn("@CostcopussycatCCAT_bot", html)
        self.assertIn("Try our free Telegram tools", html)

    def test_official_ca_shown(self):
        self.assertIn(OFFICIAL_CA, rd("index.html"))
        self.assertIn(OFFICIAL_CA, rd("generate_certificate.py"))

    def test_browser_certificate_generator_present(self):
        js = rd("app.js")
        for s in ["drawCertificate", "toBlob", "canvas", "SAFETY CERTIFICATE", "costcocat.com",
                  "Not affiliated with Costco Wholesale", "Not financial advice"]:
            self.assertIn(s, js)


class TestBannedWords(unittest.TestCase):
    def test_no_banned_words_in_any_text_file(self):
        hits = []
        for root, dirs, files in os.walk(HERE):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for f in files:
                if f.endswith(TEXT_EXT):
                    p = os.path.join(root, f)
                    for n, line in enumerate(open(p, encoding="utf-8", errors="replace"), 1):
                        m = BANNED.search(line)
                        if m:
                            hits.append("%s:%d: %s" % (os.path.relpath(p, HERE), n, m.group(0)))
        self.assertEqual(hits, [], "banned wording found: %s" % hits)

    def test_no_banned_words_in_rendered_room_data(self):
        d = json.loads(node(LOAD_ROOMS))
        self.assertIsNone(BANNED.search(json.dumps(d, ensure_ascii=False)))

    def test_banned_pattern_matches_expected_words(self):
        # sanity check that the filter itself works
        for w in ["sc"+"am", "Sc"+"ams", "ru"+"g", "ru"+"gs", "ru"+"gged", "ru"+"gpull", "fra"+"ud", "avo"+"id", "avo"+"iding"]:
            self.assertIsNotNone(BANNED.search("x " + w + " y"), w)
        self.assertIsNone(BANNED.search("drug rugrat struggle"))


class TestCertificateGenerator(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ccat_cert_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def gen(self, *args):
        return subprocess.run([sys.executable, os.path.join(HERE, "generate_certificate.py"), *args],
                              cwd=self.tmp, capture_output=True, text=True, timeout=60)

    def check_png(self, path):
        self.assertTrue(os.path.isfile(path), "no output file")
        self.assertGreater(os.path.getsize(path), 20000, "PNG too small")
        with open(path, "rb") as f:
            self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n", "not a PNG signature")
        im = Image.open(path)
        im.load()
        self.assertEqual(im.format, "PNG")
        self.assertEqual(im.size, (1200, 1500))
        self.assertEqual(im.mode, "RGB")
        colors = im.convert("RGB").getcolors(maxcolors=10_000_000)
        self.assertGreater(len(colors), 500, "image looks blank")
        orange = sum(c for c, (r, g, b) in colors if r > 220 and 100 < g < 170 and b < 70)
        self.assertGreater(orange, 5000, "Costco Cat orange branding missing")
        return im

    def test_perfect_score_certificate(self):
        out = os.path.join(self.tmp, "c6.png")
        r = self.gen("--name", "@CryptoCatFan", "--score", "6", "--date", "2026-12-19", "--out", out)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.check_png(out)

    def test_all_scores_generate(self):
        for s in range(7):
            out = os.path.join(self.tmp, "s%d.png" % s)
            r = self.gen("--name", "Member %d" % s, "--score", str(s), "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.check_png(out)

    def test_scores_look_different(self):
        a, b = os.path.join(self.tmp, "a.png"), os.path.join(self.tmp, "b.png")
        self.gen("--name", "Same", "--score", "6", "--date", "2026-12-19", "--out", a)
        self.gen("--name", "Same", "--score", "2", "--date", "2026-12-19", "--out", b)
        self.assertNotEqual(open(a, "rb").read(), open(b, "rb").read())

    def test_long_unicode_and_empty_names(self):
        for i, n in enumerate(["A Very Long Display Name That Goes On", "", "🐱猫 Cat", "<b>html</b>"]):
            out = os.path.join(self.tmp, "n%d.png" % i)
            r = self.gen("--name", n, "--score", "5", "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.check_png(out)

    def test_invalid_scores_rejected(self):
        for s in ["7", "-1"]:
            r = self.gen("--name", "X", "--score", s, "--out", os.path.join(self.tmp, "bad.png"))
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "bad.png")))

    def test_bad_date_rejected(self):
        r = self.gen("--name", "X", "--score", "3", "--date", "not-a-date", "--out", os.path.join(self.tmp, "bd.png"))
        self.assertNotEqual(r.returncode, 0)

    def test_rank_labels(self):
        sys.path.insert(0, HERE)
        import generate_certificate as gc
        self.assertEqual(gc.rank_for(6), "Costco Cat Safety Certified")
        self.assertEqual(gc.rank_for(4), "Costco Cat Safety Trained")
        self.assertEqual(gc.rank_for(3), "Costco Cat Safety Learner")
        self.assertEqual(gc.clean_name("   "), "Costco Cat Member")
        self.assertEqual(len(gc.clean_name("x" * 100)), 24)


if __name__ == "__main__":
    unittest.main(verbosity=2)

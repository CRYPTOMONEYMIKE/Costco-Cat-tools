#!/usr/bin/env python3
"""Store-kit validation for Costco Cat Safety Check v1.1.0 (includes all v1.0.3 checks) (Chrome + Firefox packages).
Run from the store kit folder: python3 test_store_kit.py
"""
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile
from PIL import Image

KIT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(KIT, "chrome_build")  # v1.0.3: the kit builds from its own chrome_build/ (../browser_extension is still v1.0.2)
TESTS_SRC = os.path.join(SRC, "tests") if os.path.isdir(os.path.join(SRC, "tests")) else os.path.join(KIT, "extension_tests")
V = "1.1.0"
CHROME_ZIP = os.path.join(KIT, f"costco_cat_safety_chrome_v{V}.zip")
FF_ZIP = os.path.join(KIT, f"costco_cat_safety_firefox_v{V}.zip")
results = []

def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))

def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()

def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)

tmp = tempfile.mkdtemp(prefix="store_kit_test_")
C, F = os.path.join(tmp, "chrome"), os.path.join(tmp, "firefox")
for z, d in [(CHROME_ZIP, C), (FF_ZIP, F)]:
    check(os.path.basename(z) + " exists", os.path.exists(z))
    zipfile.ZipFile(z).extractall(d)

for label, z, d in [("chrome", CHROME_ZIP, C), ("firefox", FF_ZIP, F)]:
    names = zipfile.ZipFile(z).namelist()
    check(f"{label}: manifest.json at zip root", "manifest.json" in names)
    junk = [n for n in names if re.search(r"(^|/)(\.DS_Store|__MACOSX|node_modules|tests|scripts|package\.json|\.git)", n)]
    check(f"{label}: no junk / dev / test files", not junk, str(junk))
    m = json.load(open(os.path.join(d, "manifest.json")))
    check(f"{label}: manifest parses, MV3, version {V}", m["manifest_version"] == 3 and m["version"] == V)
    check(f"{label}: permissions exactly tabs + activeTab", sorted(m["permissions"]) == ["activeTab", "tabs"])
    txt = json.dumps(m)
    check(f"{label}: no host permissions / all_urls / scripting / content scripts",
          not any(k in m for k in ["host_permissions", "optional_permissions", "optional_host_permissions", "content_scripts", "web_accessible_resources"])
          and "<all_urls>" not in txt and "scripting" not in txt)
    for f in ["lib/checker.js", "popup/popup.html", "popup/popup.js", "popup/popup.css", "data/rules.json",
              "data/phishing_hashes.bin", "data/path_hashes.bin", "background/service_worker.js"]:
        if label == "firefox" and f == "background/service_worker.js":
            check("firefox: unused background/service_worker.js NOT shipped (v1.0.3 polish)",
                  "background/service_worker.js" not in zipfile.ZipFile(z).namelist())
            continue
        check(f"{label}: {f} identical to reviewed source", sha(os.path.join(d, f)) == sha(os.path.join(SRC, f)))

cm = json.load(open(os.path.join(C, "manifest.json")))
check("chrome: manifest byte-identical to source manifest", sha(os.path.join(C, "manifest.json")) == sha(os.path.join(SRC, "manifest.json")))
check("chrome: background service_worker module", cm["background"].get("service_worker") == "background/service_worker.js" and cm["background"].get("type") == "module")
check("chrome: no Firefox-only keys", "browser_specific_settings" not in cm)

fm = json.load(open(os.path.join(F, "manifest.json")))
g = fm.get("browser_specific_settings", {}).get("gecko", {})
check("firefox: gecko id + strict_min_version 109.0", g.get("id") == "safety-guard@costcocat.com" and g.get("strict_min_version") == "109.0")
check("firefox: data_collection_permissions required none", g.get("data_collection_permissions") == {"required": ["none"]})
check("firefox: background.scripts classic bundle, no service_worker key", fm["background"].get("scripts") == ["background/firefox_background.js"] and "service_worker" not in fm["background"])
fb = open(os.path.join(F, "background/firefox_background.js")).read()
check("firefox: background bundle has no import/export and maps chrome to browser", not re.search(r"^\s*(import|export)\s", fb, re.M) and "globalThis.chrome = browser" in fb)

for rel in ["lib/checker.js", "popup/popup.html", "popup/popup.js", "popup/popup.css", "data/rules.json", "data/phishing_hashes.bin", "data/path_hashes.bin"]:
    check(f"chrome and firefox share identical {rel}", sha(os.path.join(C, rel)) == sha(os.path.join(F, rel)))

rules = json.load(open(os.path.join(C, "data/rules.json")))
for bad in ["metmask.com", "metacask.com", "opensea.ru", "localhost", "127.0.0.1", "t.me", "discord.gg"]:
    check(f"rules: {bad} not in allowlist", bad not in rules["allowlist"])
for sh in ["sites.google.com", "docs.google.com", "drive.google.com", "t.me", "discord.gg", "script.google.com", "colab.research.google.com"]:
    check(f"rules: {sh} is a shared hosting root", sh in rules["sharedHostingRoots"])

# Unit tests from the extracted zips
for label, d in [("chrome", C), ("firefox", F)]:
    shutil.copytree(TESTS_SRC, os.path.join(d, "tests"))
    ff_stub = None
    if label == "firefox" and not os.path.exists(os.path.join(d, "background/service_worker.js")):
        # v1.0.3: the Firefox zip no longer ships the unused service_worker.js, but two source tests read it.
        # Give those source-inspection tests the Chrome copy temporarily; remove it again before the harness runs.
        ff_stub = os.path.join(d, "background/service_worker.js")
        shutil.copy(os.path.join(SRC, "background/service_worker.js"), ff_stub)
    r = run(["node", "--test"] + ["tests/" + f for f in sorted(os.listdir(os.path.join(d, "tests"))) if f.endswith(".test.mjs")], cwd=d)
    m = re.search(r"^. pass (\d+)", r.stdout, re.M); f_ = re.search(r"^. fail (\d+)", r.stdout, re.M)
    p, fl = int(m.group(1)), int(f_.group(1))
    if label == "chrome":
        check(f"chrome extracted zip: unit tests 50/50", p == 50 and fl == 0, f"{p} pass {fl} fail")
    else:
        only = [l for l in r.stdout.splitlines() if l.startswith("✖")]
        check("firefox extracted zip: 49/50 unit tests, only failure is the Chrome-only service_worker manifest assertion",
              p == 49 and fl == 1 and all("module service worker" in l for l in only[:1]), f"{p} pass {fl} fail {only[:2]}")
        shutil.copy(os.path.join(KIT, "tests/firefox_manifest_compat.test.mjs"), os.path.join(d, "tests"))
        files = ["tests/" + f for f in sorted(os.listdir(os.path.join(d, "tests"))) if f != "manifest.test.mjs" and f.endswith(".test.mjs")]
        r2 = run(["node", "--test"] + files, cwd=d)
        m2 = re.search(r"^. pass (\d+)", r2.stdout, re.M); f2 = re.search(r"^. fail (\d+)", r2.stdout, re.M)
        check("firefox extracted zip: all non-Chrome-manifest tests + Firefox manifest compat test pass",
              int(f2.group(1)) == 0 and int(m2.group(1)) == 42, f"{m2.group(1)} pass {f2.group(1)} fail")
    shutil.rmtree(os.path.join(d, "tests"))
    if label == "firefox" and ff_stub and os.path.exists(ff_stub):
        os.remove(ff_stub)

fb_ff = open(os.path.join(F, "background/firefox_background.js")).read()
check("firefox: background bundle updates badges on tab switch and navigation",
      all(x in fb_ff for x in ["onActivated", "onUpdated", "setBadgeText", "setBadgeBackgroundColor"]))

# Background harness: v1.0.2 review cases
expect = {
  "https://metmask.com/": "WARN", "https://metacask.com/": "WARN", "https://opensea.ru/": "WARN",
  "https://sites.google.com/view/x": "INFO", "https://docs.google.com/document/d/x": "INFO", "https://drive.google.com/": "INFO",
  "https://t.me/somechannel": "INFO", "https://discord.gg/abc": "INFO", "http://localhost:3000/": "INFO", "http://127.0.0.1:8545/": "INFO",
  "https://costcocat.com/": "SAFE", "https://0-chain.com/": "SCAM", "https://sites.google.com/99cryptowallet.com/exoduswalletextension": "SCAM",
  "https://google.com/": "SAFE", "https://example.com/": "INFO", "https://opensea.io/": "SAFE",
}
for label, d in [("chrome", C), ("firefox", F)]:
    r = run(["node", os.path.join(KIT, "tests/store_kit_harness_v102.mjs"), d, label])
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        got = {}
    bad = {k: (got.get(k), v) for k, v in expect.items() if got.get(k) != v}
    check(f"{label}: background harness badges correct for all {len(expect)} v1.0.2 cases", not bad and got, str(bad) + r.stderr[-300:])

# Mozilla addons-linter on the Firefox package
linter = os.path.join(os.path.dirname(KIT), "store_kit_tools/node_modules/.bin/addons-linter")
if os.path.exists(linter):
    r = run([linter, FF_ZIP, "--output", "json"])
    try:
        s = json.loads(r.stdout)["summary"]
        check("firefox: addons-linter reports 0 errors", s["errors"] == 0, json.dumps(s))
    except Exception as e:
        check("firefox: addons-linter reports 0 errors", False, str(e))
else:
    print("SKIP addons-linter not installed")

# v1.0.3 polish: popup footer count = actual bundled entries
for label, d in [("chrome", C), ("firefox", F)]:
    pj = open(os.path.join(d, "popup/popup.js")).read()
    n_dom = os.path.getsize(os.path.join(d, "data/phishing_hashes.bin")) // 8
    n_path = os.path.getsize(os.path.join(d, "data/path_hashes.bin")) // 8
    check(f"{label}: popup footer counts entries in the bundled .bin files", 'bundledCount("data/phishing_hashes.bin"' in pj and 'bundledCount("data/path_hashes.bin"' in pj)
    check(f"{label}: bundled domain count {n_dom} and page count {n_path}", n_dom == 495508 and n_path == 5931, f"{n_dom} {n_path}")

# v1.0.3 Phase 11A lookalike checks on the extracted zips
v103 = {
  "https://pumps.fan/": "WARN", "https://pumpp.fun/": "WARN", "https://hyper1iquid.xyz/": "WARN", "https://phant0m.app/": "WARN",
  "https://pump.fan/": "WARN", "https://pumpdotfun.com/": "WARN", "https://pumps.vercel.app/": "WARN",
  "https://pump.fun/": "SAFE", "https://app.hyperliquid.xyz/": "SAFE", "https://phantom.app/": "SAFE", "https://jup.ag/": "SAFE",
  "https://pumpkin.com/": "INFO", "https://waterpump.org/": "INFO", "https://phantomjs.org/": "INFO", "https://jupiter.com/": "INFO",
  "https://script.google.com/macros/s/x": "INFO", "https://colab.research.google.com/": "INFO",
}
for label, d in [("chrome", C), ("firefox", F)]:
    r = run(["node", os.path.join(KIT, "tests/store_kit_harness_v103.mjs"), d, label])
    try:
        got = json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        got = {}
    bad = {k: (got.get(k), v) for k, v in v103.items() if got.get(k) != v}
    check(f"{label}: background harness badges correct for all {len(v103)} v1.0.3 cases", not bad and got, str(bad) + r.stderr[-300:])
    check(f"{label}: no v1.0.3 lookalike case is a false SAFE", all(got.get(k) != "SAFE" for k, v in v103.items() if v != "SAFE") and got, str(got))

# ---------------- v1.1.0 checks ----------------
for label, d in [("chrome", C), ("firefox", F)]:
    for f in ["lib/paste_checker.js", "lib/bip39_words.js"]:
        check(f"{label}: v1.1.0 {f} shipped and identical to chrome_build", os.path.exists(os.path.join(d, f)) and sha(os.path.join(d, f)) == sha(os.path.join(SRC, f)))
    html = open(os.path.join(d, "popup/popup.html")).read()
    check(f"{label}: popup has the Paste to Check box", 'id="paste-input"' in html and 'id="paste-check"' in html)
    for f in ["lib/paste_checker.js", "popup/popup.js", "lib/checker.js"]:
        src_txt = open(os.path.join(d, f)).read()
        remote = re.findall(r"fetch\w*\s*\(\s*([\"'`])(https?:)", src_txt)
        check(f"{label}: {f} makes no remote network calls", not remote and "XMLHttpRequest" not in src_txt and "WebSocket" not in src_txt)
    r = run(["node", os.path.join(KIT, "tests/adversarial_v110.mjs"), d])
    m110 = re.search(r"ADVERSARIAL v1\.1\.0 \S+: (\d+)/(\d+) passed", r.stdout)
    check(f"{label}: adversarial_v110 all pass", r.returncode == 0 and m110 and m110.group(1) == m110.group(2),
          (m110.group(0) if m110 else r.stdout[-200:] + r.stderr[-300:]))
    if m110:
        print(f"      ({label}: {m110.group(0)})")

# Firefox manifest compat test runs standalone (no ./helpers.mjs) from the kit and from an extracted Firefox zip
standalone = tempfile.mkdtemp(prefix="ff_compat_")
os.makedirs(os.path.join(standalone, "tests"))
zipfile.ZipFile(FF_ZIP).extractall(standalone)
shutil.copy(os.path.join(KIT, "tests/firefox_manifest_compat.test.mjs"), os.path.join(standalone, "tests"))
check("firefox_manifest_compat.test.mjs has no ./helpers.mjs import",
      "helpers.mjs" not in open(os.path.join(KIT, "tests/firefox_manifest_compat.test.mjs")).read().split("\n", 6)[-1] or "from \"./helpers.mjs\"" not in open(os.path.join(KIT, "tests/firefox_manifest_compat.test.mjs")).read())
for label, cwd in [("store kit folder", KIT), ("extracted firefox zip", standalone)]:
    r = run(["node", "--test", "tests/firefox_manifest_compat.test.mjs"], cwd=cwd)
    mp = re.search(r"^. pass (\d+)", r.stdout, re.M); mf = re.search(r"^. fail (\d+)", r.stdout, re.M)
    check(f"firefox_manifest_compat standalone from {label}: 2/2 pass", mp and mf and mp.group(1) == "2" and mf.group(1) == "0",
          (mp.group(1) if mp else "?") + " pass " + (mf.group(1) if mf else "?") + " " + r.stderr[-200:])
shutil.rmtree(standalone)

# Kepler #2 optional LOW notes from v1.0.3: stale v1.0.2 zips and archive_v1.0.1 removed
stale = [n for n in os.listdir(KIT) if "v1.0.2" in n or "v1.0.1" in n] + (["archive_v1.0.1"] if os.path.isdir(os.path.join(KIT, "archive_v1.0.1")) else [])
check("no stale v1.0.1 / v1.0.2 zips or archive_v1.0.1 in the store kit", not stale, str(stale))

# Listing + privacy docs
listing = open(os.path.join(KIT, "STORE_LISTING.md")).read()
summary = "Checks the site in your current tab against a local list of known crypto scam sites. Read-only. No wallet access."
check("listing: summary present and <= 132 chars", summary in listing and len(summary) <= 132, str(len(summary)))
for needle in ["Single purpose", "**tabs**", "**activeTab**", "remote code", "costcocat.com/extension-privacy", f"v{V}"]:
    check(f"listing contains {needle!r}", needle in listing)
for f in ["PRIVACY_POLICY.md", "privacy_policy.html"]:
    t = open(os.path.join(KIT, f)).read().lower()
    check(f"{f}: says no data collection / no tracking / no wallet access", "no data collection" in t and "no tracking" in t and "no wallet access" in t)

# Screenshots
for f in ["screenshot_1_scam_warning_1280x800.png", "screenshot_2_safe_costcocat_1280x800.png", "screenshot_3_not_listed_readonly_1280x800.png"]:
    p = os.path.join(KIT, "screenshots", f)
    ok = os.path.exists(p) and Image.open(p).size == (1280, 800)
    check(f"screenshot {f} is 1280x800", ok)

shutil.rmtree(tmp)
n_ok = sum(1 for _, ok in results if ok)
print(f"\nSTORE KIT: {n_ok}/{len(results)} checks passed")
sys.exit(0 if n_ok == len(results) else 1)

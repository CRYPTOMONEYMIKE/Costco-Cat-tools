"""Unit + CLI + adversarial tests for the Costco Cat Safety Kit (offline)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
sys.path.insert(0, KIT)

from ccat_safety import address as A, calldata as C, iplook, linkcheck as L, secretcheck as SC  # noqa: E402
from ccat_safety import safety as S  # noqa: E402

SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
HEXKEY = "a1b2c3d4" * 8


def run_cli(args, stdin=None):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-m", "ccat_safety"] + args, input=stdin, capture_output=True,
                       text=True, cwd=KIT, env=env, timeout=60)
    return p.returncode, p.stdout, p.stderr


def w(n):
    return format(n, "064x")


def addr_word(a):
    return "0" * 24 + a.lower().replace("0x", "")


SPENDER = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
MAXU = (1 << 256) - 1


class TestLink(unittest.TestCase):
    def lvl(self, u, meeting=False):
        return L.check_links(u, meeting=meeting)["level"]

    def test_official(self):
        for u in ["https://zoom.us/j/123", "zoom.com", "https://teams.microsoft.com/l/meetup-join/x",
                  "https://meet.google.com/abc-defg-hij", "https://jup.ag/swap", "https://phantom.app",
                  "https://costcocat.com"]:
            self.assertEqual(self.lvl(u), "ok", u)

    def test_meeting_lookalikes(self):
        for u in ["zoom-meeting-update.com", "https://zoom.us.secure-login.xyz/update", "zoom-us.live",
                  "teams-update-download.com", "calendly-invite-meeting.xyz", "meet-google-invite.com",
                  "z00m-update.com"]:
            self.assertEqual(self.lvl(u), "danger", u)

    def test_crypto_lookalikes(self):
        for u in ["https://phantom-wallet-login.xyz", "jup-claim.xyz", "metamask-verify.com", "raydlum.io"]:
            self.assertEqual(self.lvl(u), "danger", u)

    def test_disguised_ipv4(self):
        for u in ["0x7f000001", "http://127.1/", "http://2130706433/a", "http://0177.0.0.1/", "http://0x7f.1/",
                  "https://0x7f000001/login"]:
            r = L.check_links(u)
            self.assertEqual(r["level"], "danger", u)
            self.assertEqual(r["links"][0]["kind"], "disguised_ip", u)

    def test_ip_literal(self):
        r = L.check_links("http://8.8.8.8/")
        self.assertEqual(r["links"][0]["kind"], "ip")
        self.assertEqual(r["level"], "danger")

    def test_loose_ipv4_values(self):
        self.assertEqual(str(iplook.loose_ipv4("0x7f000001")), "127.0.0.1")
        self.assertEqual(str(iplook.loose_ipv4("2130706433")), "127.0.0.1")
        self.assertEqual(str(iplook.loose_ipv4("127.1")), "127.0.0.1")
        self.assertEqual(str(iplook.loose_ipv4("0177.0.0.1")), "127.0.0.1")
        self.assertIsNone(iplook.loose_ipv4("example.com"))
        self.assertEqual(iplook.ip_literal_kind("127.0.0.1")[0], "canonical")
        self.assertFalse(iplook.is_public_ip("198.18.0.1"))
        self.assertFalse(iplook.is_public_ip("::ffff:127.0.0.1"))
        self.assertTrue(iplook.is_public_ip("8.8.8.8"))

    def test_punycode_confusable(self):
        r = L.check_links("https://xn--pypal-4ve.com")
        self.assertEqual(r["level"], "danger")
        self.assertTrue(r["links"][0].get("mixed_script"))
        self.assertTrue(r["links"][0].get("punycode"))

    def test_userinfo_trick(self):
        r = L.check_links("https://zoom.us@evil-site.com/join")
        self.assertEqual(r["level"], "danger")
        self.assertTrue(r["links"][0].get("userinfo_trick"))

    def test_shortener_and_redirect(self):
        self.assertEqual(self.lvl("https://bit.ly/3xyz"), "caution")
        r = L.check_links("https://www.google.com/url?q=https://zoom-update-download.xyz/setup.exe")
        self.assertEqual(r["level"], "danger")

    def test_dangerous_scheme(self):
        self.assertEqual(self.lvl("javascript:alert(1)"), "danger")

    def test_executable_download_on_bait(self):
        self.assertEqual(self.lvl("https://zoom-download.example.xyz/ZoomUpdate.exe"), "danger")

    def test_defanged_input_and_output(self):
        r = L.check_links("hxxps://zoom-meeting-update[.]com/x")
        self.assertEqual(r["level"], "danger")
        self.assertNotIn("https://", r["links"][0]["input"])

    def test_benign_words_not_flagged(self):
        for u in ["https://zoominfo.com", "https://heirloom.com", "https://teamsnap.com"]:
            self.assertNotEqual(self.lvl(u), "danger", u)


    def test_squashed_brand_false_positives(self):
        for u in ["https://orca-sound.com", "phantom-apply.com"]:
            self.assertNotEqual(self.lvl(u), "danger", u)
        for u in ["zoomus-login.com", "phantomapp-verify.com", "metamaskio-login.com", "zoom-us.live"]:
            self.assertEqual(self.lvl(u), "danger", u)

    def test_no_link(self):
        self.assertEqual(self.lvl("hello there"), "info")

    def test_too_long_incomplete(self):
        r = L.check_links("https://zoom.us " + "x" * 30000)
        self.assertTrue(r["incomplete"])


class TestMeet(unittest.TestCase):
    def test_clickfix(self):
        r = L.check_links("Verify you are human: press Windows + R, then Ctrl+V and Enter", meeting=True)
        self.assertEqual(r["level"], "danger")
        self.assertIn("clickfix_run", {x["key"] for x in r["lures"]})

    def test_shell_command(self):
        r = L.check_links("powershell -enc SQBFAFgA", meeting=True)
        self.assertEqual(r["level"], "danger")

    def test_update_lure_with_unofficial_link(self):
        r = L.check_links("Your Zoom audio is out of date, update here: https://zoom-audio-fix.live/update", meeting=True)
        self.assertEqual(r["level"], "danger")

    def test_official_invite_ok(self):
        self.assertEqual(L.check_links("Join: https://zoom.us/j/98765", meeting=True)["level"], "ok")

    def test_seed_request(self):
        r = L.check_links("To join the meeting, connect your wallet to verify", meeting=True)
        self.assertEqual(r["level"], "danger")

    def test_link_mode_ignores_message_lures(self):
        self.assertEqual(L.check_links("press Windows + R", meeting=False)["level"], "info")


class TestAddress(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(A.classify("0x" + "ab" * 20)["chain"], "EVM")
        self.assertEqual(A.classify("9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM")["chain"], "Solana")
        self.assertFalse(A.classify("0x1234")["valid"])
        self.assertFalse(A.classify("hello")["valid"])

    def test_burn(self):
        r = A.check_address("0x000000000000000000000000000000000000dEaD")
        self.assertTrue(r["addresses"][0]["burn"])
        self.assertEqual(r["level"], "caution")
        r = A.check_address("11111111111111111111111111111111")
        self.assertTrue(r["addresses"][0]["burn"])

    def test_poisoning(self):
        r = A.check_address("0xAbC1234567890123456789012345678901234567", "0xabc9999999999999999999999999999999999567")
        self.assertEqual(r["level"], "danger")
        self.assertTrue(r["comparison"]["poisoning"])

    def test_solana_poisoning(self):
        a = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
        b = "9Wz" + "AAAAAAA" + a[10:-4] + "AWWM"
        r = A.check_address(a, b)
        self.assertEqual(r["level"], "danger", r)

    def test_same_case_insensitive(self):
        r = A.check_address("0x" + "ab" * 20, "0x" + "AB" * 20)
        self.assertTrue(r["comparison"]["same"])
        self.assertTrue(r["comparison"]["case_only"])
        self.assertEqual(r["level"], "ok")

    def test_unrelated(self):
        r = A.check_address("0x" + "11" * 20, "0x" + "22" * 20)
        self.assertFalse(r["comparison"]["poisoning"])
        self.assertEqual(r["level"], "ok")


class TestCalldata(unittest.TestCase):
    def test_unlimited_approve(self):
        r = C.decode_calldata("0x095ea7b3" + addr_word(SPENDER) + w(MAXU))
        self.assertEqual(r["level"], "danger")
        self.assertTrue(r["calls"][0]["args"]["unlimited"])

    def test_limited_and_revoke(self):
        self.assertEqual(C.decode_calldata("0x095ea7b3" + addr_word(SPENDER) + w(1000))["level"], "caution")
        r = C.decode_calldata("0x095ea7b3" + addr_word(SPENDER) + w(0))
        self.assertEqual(r["level"], "ok")

    def test_near_max_is_unlimited(self):
        r = C.decode_calldata("0x095ea7b3" + addr_word(SPENDER) + w(1 << 255))
        self.assertEqual(r["level"], "danger")

    def test_set_approval_for_all(self):
        self.assertEqual(C.decode_calldata("0xa22cb465" + addr_word(SPENDER) + w(1))["level"], "danger")
        self.assertEqual(C.decode_calldata("0xa22cb465" + addr_word(SPENDER) + w(0))["level"], "ok")

    def test_permit(self):
        data = "0xd505accf" + addr_word("0x" + "11" * 20) + addr_word(SPENDER) + w(MAXU) + w(99999) + w(27) + w(1) + w(2)
        self.assertEqual(C.decode_calldata(data)["level"], "danger")

    def test_transfer_from_and_increase(self):
        d = "0x23b872dd" + addr_word("0x" + "11" * 20) + addr_word(SPENDER) + w(5)
        self.assertEqual(C.decode_calldata(d)["level"], "caution")
        d = "0x39509351" + addr_word(SPENDER) + w(MAXU)
        self.assertEqual(C.decode_calldata(d)["level"], "danger")

    def test_multicall_hidden_approve(self):
        inner = "095ea7b3" + addr_word(SPENDER) + w(MAXU)
        inner2 = "a9059cbb" + addr_word(SPENDER) + w(1)
        items = [inner, inner2]
        # multicall(bytes[]): offset=0x20, then array
        arr = w(len(items))
        offsets, blobs, pos = [], "", 32 * len(items)
        for it in items:
            offsets.append(w(pos))
            b = w(len(it) // 2) + it + "0" * ((64 - len(it) % 64) % 64)
            blobs += b
            pos += len(b) // 2  # byte offsets
        data = "0xac9650d8" + w(32) + arr + "".join(offsets) + blobs
        r = C.decode_calldata(data)
        self.assertEqual(r["level"], "danger")
        self.assertEqual(len(r["calls"]), 3)
        self.assertEqual(r["calls"][1]["depth"], 1)

    def test_multicall_truncated(self):
        r = C.decode_calldata("0xac9650d8" + w(32) + w(5))
        self.assertTrue(r["incomplete"])

    def test_unknown_selector(self):
        r = C.decode_calldata("0xdeadbeef" + w(1))
        self.assertEqual(r["level"], "caution")

    def test_errors(self):
        for bad in ["0x1234", "0xZZZZZZZZ", "0x095ea7b", "0x" + "ab" * 20, ""]:
            with self.assertRaises(C.CalldataError, msg=bad):
                C.decode_calldata(bad)

    def test_whitespace_and_case(self):
        r = C.decode_calldata("0x095EA7B3 " + addr_word(SPENDER) + "\n" + w(MAXU))
        self.assertEqual(r["level"], "danger")


class TestSecrets(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(S.detect_secret(SEED), "seed-phrase")
        self.assertEqual(S.detect_secret(HEXKEY), "hex-private-key")
        self.assertEqual(S.detect_secret("[" + ",".join(["1"] * 64) + "]"), "json-keypair")
        self.assertIsNone(S.detect_secret("https://zoom.us/j/1"))

    def test_calldata_not_secret(self):
        data = "0x095ea7b3" + addr_word(SPENDER) + w(MAXU)
        self.assertIsNone(S.detect_secret(data, allow_calldata=True))

    def test_scan_file_reports_without_secret(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "notes.txt")
            with open(p, "w") as f:
                f.write("hello\nmy key " + HEXKEY + "\n" + SEED + "\n")
            findings, skipped, n = SC.scan_path(p)
            kinds = " ".join(x["kind"] for x in findings)
            self.assertIn("hex-private-key", kinds)
            self.assertIn("seed-phrase", kinds)
            blob = json.dumps(findings)
            self.assertNotIn(HEXKEY, blob)
            self.assertNotIn("abandon", blob)
            self.assertEqual(n, 1)

    def test_clean_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "ok.txt")
            with open(p, "w") as f:
                f.write("just a normal note about zoom.us\napi_key = YOUR_API_KEY_HERE\n")
            findings, _, _ = SC.scan_path(p)
            self.assertEqual(findings, [])

    def test_directory_needs_recursive(self):
        with tempfile.TemporaryDirectory() as d:
            _, skipped, n = SC.scan_path(d)
            self.assertEqual(n, 0)
            self.assertTrue(skipped)


class TestCLI(unittest.TestCase):
    def test_json_outputs(self):
        for args, code in [(["link", "zoom-meeting-update.com"], 2), (["link", "https://zoom.us/j/1"], 0),
                           (["meet", "https://teams.microsoft.com/x"], 0), (["address", "0x" + "ab" * 20], 0),
                           (["calldata", "0x095ea7b3" + addr_word(SPENDER) + w(MAXU)], 2)]:
            rc, out, err = run_cli(args + ["--json"])
            self.assertEqual(rc, code, (args, out, err))
            d = json.loads(out)
            self.assertEqual(d["exit_code"], code)
            rc2, out2, _ = run_cli(["--json"] + args)
            self.assertEqual(rc2, code)
            json.loads(out2)

    def test_stdin(self):
        rc, out, _ = run_cli(["link", "-", "--json"], stdin="https://phantom-wallet-login.xyz\n")
        self.assertEqual(rc, 2)
        json.loads(out)

    def test_secret_stop_zero_echo(self):
        for args, inp in [(["link", SEED], None), (["meet", "-"], SEED), (["address", SEED], None),
                          (["link", HEXKEY], None), (["secret-check", SEED], None),
                          (["calldata", "0x" + HEXKEY + HEXKEY], None)]:
            rc, out, err = run_cli(args, stdin=inp)
            self.assertEqual(rc, 4, (args[0], out, err))
            self.assertIn("Stop!", out)
            for word in ("abandon", HEXKEY):
                self.assertNotIn(word, out + err)
            rc, out, err = run_cli(args + ["--json"], stdin=inp)
            self.assertEqual(rc, 4)
            self.assertEqual(json.loads(out)["status"], "stopped")
            for word in ("abandon", HEXKEY):
                self.assertNotIn(word, out + err)

    def test_secret_check_cli_zero_echo(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "leak.env")
            with open(p, "w") as f:
                f.write("PRIVATE_KEY=" + HEXKEY + "\n")
            rc, out, err = run_cli(["secret-check", p, "--json"])
            self.assertEqual(rc, 2)
            dd = json.loads(out)
            self.assertEqual(dd["status"], "found")
            self.assertNotIn(HEXKEY, out + err)
        rc, out, err = run_cli(["secret-check"], stdin=SEED)
        self.assertEqual(rc, 2)
        self.assertNotIn("abandon", out + err)
        rc, out, err = run_cli(["secret-check"], stdin="nothing secret here")
        self.assertEqual(rc, 0)

    def test_usage_errors(self):
        rc, out, err = run_cli([])
        self.assertEqual(rc, 3)
        rc, out, err = run_cli(["calldata", "0x1234", "--json"])
        self.assertEqual(rc, 3)
        self.assertEqual(json.loads(out)["status"], "error")
        rc, out, err = run_cli(["secret-check", "/nonexistent/path/xyz"])
        self.assertEqual(rc, 3)
        rc, out, err = run_cli(["link", "--bogus", SEED])
        self.assertEqual(rc, 3)
        self.assertNotIn("abandon", out + err)

    def test_help_version(self):
        rc, out, _ = run_cli(["--help"])
        self.assertEqual(rc, 0)
        self.assertIn("secret-check", out)
        rc, out, _ = run_cli(["--version"])
        self.assertEqual(rc, 0)


class TestPackaging(unittest.TestCase):
    def test_pyproject(self):
        try:
            import tomllib
        except ImportError:  # pragma: no cover
            self.skipTest("tomllib needs Python 3.11+")
        with open(os.path.join(KIT, "pyproject.toml"), "rb") as f:
            d = tomllib.load(f)
        p = d["project"]
        self.assertEqual(p["name"], "costco-cat-safety-kit")
        self.assertEqual(p["license"], "MIT")
        self.assertEqual(p["dependencies"], [])
        self.assertEqual(p["requires-python"], ">=3.10")
        self.assertEqual(d["project"]["scripts"]["ccat-safety"], "ccat_safety.cli:main")
        self.assertEqual(p["urls"]["Homepage"], "https://costcocat.com")
        self.assertTrue(os.path.exists(os.path.join(KIT, "LICENSE")))
        with open(os.path.join(KIT, "LICENSE")) as fh:
            self.assertIn("MIT License", fh.read())

    def test_data_files(self):
        data = os.path.join(KIT, "ccat_safety", "data")
        with open(os.path.join(data, "meeting_brands.json")) as fh:
            m = json.load(fh)
        self.assertEqual(m["schema"], "costco_cat.meeting_brands.v1")
        with open(os.path.join(data, "bip39_english.txt")) as fh:
            self.assertEqual(len(fh.read().split()), 2048)


if __name__ == "__main__":
    unittest.main()

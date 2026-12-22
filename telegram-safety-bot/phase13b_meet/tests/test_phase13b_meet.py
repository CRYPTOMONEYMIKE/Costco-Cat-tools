"""Unit + adversarial tests for Phase 13B /meet. Run: python3 -m unittest discover -s phase13b_meet/tests -t . -v"""
import io
import json
import os
import re
import socket
import unittest
import urllib.error
from datetime import datetime, timezone

from phase13b_meet import analyze as A
from phase13b_meet import brands as B
from phase13b_meet import net
from phase13b_meet.reply import meet_reply
from phase13b_meet.safety import STOP_TEXT, looks_like_secret

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)
SEED = "legal winner thank year wave sausage worth useful legal winner thank yellow"
HEXKEY = "0x" + "ab" * 32
BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|avoid\w*|doxxed|fraud\w*)\b")


def old_domain(domain, timeout=4.0):
    return 200, {"events": [{"eventAction": "registration", "eventDate": "2011-04-21T00:00:00Z"}]}


def young_domain(domain, timeout=4.0):
    return 200, {"events": [{"eventAction": "registration", "eventDate": "2026-12-15T00:00:00Z"}]}


def not_found(domain, timeout=4.0):
    return 404, None


def unreachable(domain, timeout=4.0):
    raise net.FetchError("timeout", "timeout")


def reply(arg, fetcher=old_domain, rdap=True):
    return meet_reply(arg, rdap=rdap, rdap_fetcher=fetcher, now=NOW)


def res(arg, fetcher=old_domain, rdap=True):
    return A.analyze_meet(arg, rdap=rdap, rdap_fetcher=fetcher, now=NOW)


class FakeResp(io.BytesIO):
    def __init__(self, body, status=200, headers=None):
        super().__init__(body)
        self.status = status
        self.headers = headers or {}


class OfficialLinks(unittest.TestCase):
    OFFICIAL = [
        ("https://zoom.us/j/1234567890?pwd=abc", "Zoom"),
        ("https://us02web.zoom.us/j/98765", "Zoom"),
        ("zoom.com", "Zoom"),
        ("https://zoomgov.com/j/1", "Zoom"),
        ("https://teams.microsoft.com/l/meetup-join/19%3ameeting_abc", "Microsoft Teams"),
        ("https://teams.live.com/meet/9312345", "Microsoft Teams"),
        ("https://meet.google.com/abc-defg-hij", "Google Meet"),
        ("https://calendly.com/jane-doe/podcast", "Calendly"),
        ("https://company.webex.com/meet/bob", "Webex"),
        ("https://riverside.fm/studio/xyz", "Riverside"),
        ("https://www.loom.com/share/abc", "Loom"),
        ("https://t.me/joinchat/AAAA", "Telegram"),
        ("https://discord.gg/abcdef", "Discord"),
    ]

    def test_official_links_green(self):
        for url, brand in self.OFFICIAL:
            with self.subTest(url=url):
                r = res(url)
                self.assertEqual(r["links"][0]["kind"], "official")
                self.assertEqual(r["links"][0]["brand"], brand)
                self.assertEqual(r["level"], "ok")
                out = reply(url)
                self.assertTrue(out.startswith("🟢"), out)
                self.assertIn("official", out)

    def test_official_with_command_prefix(self):
        self.assertTrue(reply("/meet https://zoom.us/j/1").startswith("🟢"))
        self.assertTrue(reply("/meet@CostcoCatBot meet.google.com/abc-defg-hij").startswith("🟢"))

    def test_official_download_is_caution(self):
        out = reply("https://zoom.com/download?file=ZoomInstaller.exe")
        self.assertTrue(out.startswith("🟡"), out)

    def test_parent_company_site_not_called_meeting(self):
        r = res("https://www.google.com/search?q=meet")
        self.assertEqual(r["links"][0]["kind"], "official_parent")

    def test_benign_similar_names_not_flagged(self):
        for url in ("zoominfo.com", "heirloom.com", "teaming.com"):
            with self.subTest(url=url):
                self.assertNotEqual(res(url)["level"], "danger")


class Lookalikes(unittest.TestCase):
    BAD = [
        ("zoom-meeting-update.com", "Zoom"),
        ("zoomus-meeting.live", "Zoom"),
        ("teams-meet-update.com", "Microsoft Teams"),
        ("calendly-call.io", "Calendly"),
        ("zo0m-update.com", "Zoom"),
        ("zoom-download.pages.dev", "Zoom"),
        ("teams-update.live", "Microsoft Teams"),
        ("microsoft-teams-download.com", "Microsoft Teams"),
        ("meet-google-invite.com", "Google Meet"),
        ("g00gle-meet.live", "Google Meet"),
        ("webex-meeting-update.com", "Webex"),
        ("riverside-podcast-invite.com", "Riverside"),
        ("discord-nitro-call.com", "Discord"),
        ("telegram-call-invite.xyz", "Telegram"),
        ("calendly.com.secure-booking.xyz", "Calendly"),
        ("zohm.com", "Zoom"),
        ("xn--zom-dna.us", "Zoom"),
        ("linkedln-invite.com", "LinkedIn"),
    ]

    def test_lookalikes_flagged_danger_and_defanged(self):
        for url, brand in self.BAD:
            with self.subTest(url=url):
                r = res(url)
                self.assertEqual(r["level"], "danger", r)
                out = reply(url)
                self.assertTrue(out.startswith("🛑"), out)
                self.assertIn("NOT a real", out)
                self.assertNotIn(url, out)  # suspicious link must be defanged
                self.assertIn("[.]", out)

    def test_punycode_cyrillic(self):
        host = "teаms-update.com"  # Cyrillic 'а'
        r = res(host)
        self.assertEqual(r["level"], "danger")

    def test_userinfo_trick(self):
        r = res("https://zoom.us@evil-site.com/j/1")
        self.assertEqual(r["level"], "danger")
        self.assertTrue(r["links"][0].get("userinfo_trick"))

    def test_research_gap_domains_now_caught(self):
        # deep research section 3: /link said 'no tricks found' for these three
        for d in ("zoom-meeting-update.com", "zoomus-meeting.live", "teams-meet-update.com"):
            self.assertEqual(res(d)["links"][0]["kind"], "lookalike")


class Lures(unittest.TestCase):
    def test_sdk_update_download_lure(self):
        msg = ("Hi! Thanks for agreeing to the podcast interview. Your audio SDK is out of date, "
               "please install the update here: https://zoomus-update.live/ZoomAudioSDK.dmg")
        r = res(msg)
        self.assertEqual(r["level"], "danger")
        keys = {l["key"] for l in r["lures"]}
        self.assertIn("update_lure", keys)
        self.assertIn("dmg", r["links"][0].get("download_exts", []))
        out = reply(msg)
        self.assertIn("hxxps://zoomus-update[.]live/ZoomAudioSDK[.]dmg", out)

    def test_clickfix_win_r(self):
        msg = "To fix your microphone, press Win + R, then Ctrl + V and Enter to paste the fix. https://teams-meet-fix.com"
        r = res(msg)
        keys = {l["key"] for l in r["lures"]}
        self.assertIn("clickfix_run", keys)
        self.assertIn("clickfix_paste", keys)
        self.assertEqual(r["level"], "danger")

    def test_clickfix_powershell(self):
        msg = "Meeting failed to load. Paste into Terminal: powershell -enc SQBFAFgA"
        r = res(msg)
        self.assertIn("clickfix_shell", {l["key"] for l in r["lures"]})
        self.assertEqual(r["level"], "danger")

    def test_clickfix_without_link(self):
        out = reply("Your Zoom is broken. Press Windows + R and paste the command.")
        self.assertTrue(out.startswith("🛑"), out)

    def test_executable_extensions(self):
        for ext in ("exe", "msi", "dmg", "pkg", "zip", "bat", "ps1", "sh"):
            with self.subTest(ext=ext):
                r = res("https://zoom-update-center.com/setup.%s" % ext)
                self.assertIn(ext, r["links"][0].get("download_exts", []))
                self.assertEqual(r["level"], "danger")

    def test_shortener(self):
        r = res("Join: https://bit.ly/3xyzabc")
        self.assertEqual(r["links"][0]["kind"], "shortener")
        self.assertEqual(r["level"], "caution")

    def test_open_redirect_google(self):
        r = res("https://www.google.com/url?q=https://zoom-update.live/a.exe")
        self.assertEqual(r["level"], "danger")
        self.assertTrue(r["links"][0].get("redirect"))

    def test_open_redirect_to_official_is_caution(self):
        r = res("https://www.google.com/url?q=https://zoom.us/j/123")
        self.assertEqual(r["level"], "caution")

    def test_seed_request_lure(self):
        r = res("To join the meeting, connect your wallet to join and verify your wallet.")
        self.assertIn("seed_request", {l["key"] for l in r["lures"]})

    def test_defanged_input_is_parsed(self):
        r = res("hxxps://zoom-meeting-update[.]com/a")
        self.assertEqual(r["level"], "danger")

    def test_multiple_links_extracted(self):
        r = res("Join https://zoom.us/j/555 or https://meet.google.com/abc-defg-hij.")
        self.assertEqual(len(r["links"]), 2)

    def test_times_and_versions_not_links(self):
        self.assertEqual(A.extract_urls("meet at 12.30, version v1.0.3"), [])


class IPAndSSRF(unittest.TestCase):
    NONCANON = ["0x7f000001", "2130706433", "127.1", "0177.0.0.1", "0x7f.1"]

    def test_noncanonical_classified(self):
        for h in self.NONCANON:
            with self.subTest(h=h):
                self.assertEqual(net.ip_literal_kind(h)[0], "noncanonical")
        self.assertEqual(net.ip_literal_kind("127.0.0.1")[0], "canonical")
        self.assertEqual(net.ip_literal_kind("zoom.us")[0], "none")

    def test_noncanonical_inputs_flagged_in_meet(self):
        for h in self.NONCANON:
            with self.subTest(h=h):
                r = res(h + "/update")
                self.assertTrue(r["links"], "not extracted: " + h)
                self.assertEqual(r["links"][0]["kind"], "ip")
                self.assertEqual(r["level"], "danger")

    def test_raw_ip_hosts_flagged(self):
        for h in ("http://127.0.0.1/a", "http://192.168.1.5/", "http://[::1]/", "http://8.8.8.8/zoom"):
            with self.subTest(h=h):
                self.assertEqual(res(h)["level"], "danger")

    def test_guard_rejects_bad_urls(self):
        pub = lambda h: ["8.8.8.8"]
        bad = ["http://rdap.org/x", "https://127.0.0.1/", "https://0x7f000001/", "https://2130706433/",
               "https://127.1/", "https://0177.0.0.1/", "https://[::1]/", "https://localhost/",
               "https://10.0.0.1/", "https://169.254.169.254/", "https://[::ffff:127.0.0.1]/",
               "https://192.168.0.1/", "https://100.64.0.1/", "https://rdap.org:8443/",
               "https://user@rdap.org/", "https://metadata.internal/", "https://[fe80::1]/"]
        for u in bad:
            with self.subTest(u=u):
                with self.assertRaises(net.BlockedURL):
                    net.check_url(u, resolver=pub)

    def test_guard_checks_every_resolved_address(self):
        with self.assertRaises(net.BlockedURL):
            net.check_url("https://rdap.org/", resolver=lambda h: ["8.8.8.8", "10.1.2.3"])
        with self.assertRaises(net.BlockedURL):
            net.check_url("https://rdap.org/", resolver=lambda h: ["198.18.0.1"])
        self.assertEqual(net.check_url("https://rdap.org/", resolver=lambda h: ["8.8.8.8"]), ["8.8.8.8"])

    def test_guard_uses_getaddrinfo(self):
        calls = []
        orig = socket.getaddrinfo

        def fake(host, *a, **k):
            calls.append(host)
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
        socket.getaddrinfo = fake
        try:
            with self.assertRaises(net.BlockedURL):
                net.check_url("https://rebind.example/")
        finally:
            socket.getaddrinfo = orig
        self.assertEqual(calls, ["rebind.example"])

    def test_redirect_hops_validated(self):
        seen = []

        def opener(url, timeout):
            seen.append(url)
            if url.startswith("https://rdap.org/"):
                raise urllib.error.HTTPError(url, 302, "Found", {"Location": "https://127.0.0.1/secret"}, None)
            return FakeResp(b"{}")
        with self.assertRaises(net.BlockedURL):
            net.safe_get_json("https://rdap.org/domain/x", resolver=lambda h: ["8.8.8.8"], opener=opener)
        self.assertEqual(len(seen), 1)

        def opener2(url, timeout):
            seen.append(url)
            if "rdap.org" in url:
                raise urllib.error.HTTPError(url, 302, "Found", {"Location": "https://0x7f000001/"}, None)
            return FakeResp(b"{}")
        with self.assertRaises(net.BlockedURL):
            net.safe_get_json("https://rdap.org/domain/x", resolver=lambda h: ["8.8.8.8"], opener=opener2)

    def test_public_redirect_followed_and_404(self):
        def opener(url, timeout):
            if "rdap.org" in url:
                raise urllib.error.HTTPError(url, 302, "Found", {"Location": "https://rdap.verisign.com/com/v1/domain/x"}, None)
            return FakeResp(json.dumps({"events": []}).encode())
        status, data = net.safe_get_json("https://rdap.org/domain/x", resolver=lambda h: ["8.8.8.8"], opener=opener)
        self.assertEqual(status, 200)

        def opener404(url, timeout):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        self.assertEqual(net.safe_get_json("https://rdap.org/domain/x", resolver=lambda h: ["8.8.8.8"], opener=opener404), (404, None))

    def test_rdap_domain_injection_blocked(self):
        for d in ("../../etc", "a.com/../x", "a b.com", ""):
            with self.assertRaises(net.BlockedURL):
                A.default_rdap_fetch(d)


class RDAP(unittest.TestCase):
    def test_young_domain_caution(self):
        r = res("https://random-podcast-room.com/join", fetcher=young_domain)
        self.assertEqual(r["level"], "caution")
        self.assertIn("registered only 5 day", reply("https://random-podcast-room.com/join", fetcher=young_domain))

    def test_unreachable_reports_partial(self):
        out = reply("zoom-meeting-update.com", fetcher=unreachable)
        self.assertIn("RDAP", out)
        self.assertIn("not available", out)
        out2 = reply("example-meeting-room.com", fetcher=unreachable)
        self.assertFalse(out2.startswith("🟢") and "not available" not in out2)

    def test_not_found_noted(self):
        out = reply("zoom-meeting-update.com", fetcher=not_found)
        self.assertIn("No registration record", out)

    def test_official_links_skip_rdap(self):
        called = []

        def f(domain, timeout=4.0):
            called.append(domain)
            return old_domain(domain)
        res("https://zoom.us/j/1", fetcher=f)
        self.assertEqual(called, [])


class LimitsAndSecrets(unittest.TestCase):
    def test_secret_paste_zero_echo(self):
        for s in (SEED, "/meet " + SEED, HEXKEY, "[12, 34, 56," + " 1," * 60 + " 9]",
                  "x" * 6000 + " " + SEED, SEED + " https://zoom.us/j/1"):
            with self.subTest(s=s[:20]):
                out = reply(s)
                self.assertEqual(out, STOP_TEXT)
                for w in s.split():
                    if len(w) >= 4 and w not in STOP_TEXT.split():
                        self.assertNotIn(w, out)

    def test_normal_invite_not_secret(self):
        self.assertFalse(looks_like_secret("Hi! Please join our podcast interview tomorrow at 3pm on Zoom: https://zoom.us/j/123"))

    def test_oversized_padded_phishing_never_false_clean(self):
        padded = ("Thanks for joining. " * 210) + " https://zoom-meeting-update.com/Zoom.dmg"
        self.assertGreater(len(padded), 4000)
        r = res(padded)
        self.assertEqual(r["status"], "too_long")
        self.assertFalse(r["green_allowed"])
        self.assertEqual(r["level"], "danger")  # the hidden link past 4000 chars is still found
        out = reply(padded)
        self.assertIn("too long", out)
        self.assertFalse(out.startswith("🟢"))

    def test_oversized_clean_padding_not_green(self):
        padded = ("Looking forward to our chat tomorrow. " * 120) + " https://zoom.us/j/123"
        self.assertGreater(len(padded), 4000)
        out = reply(padded)
        self.assertFalse(out.startswith("🟢"), out)
        self.assertIn("too long", out)
        self.assertIn("could not verify it completely", out)

    def test_secret_checked_before_length(self):
        big = ("word " * 2000) + SEED
        self.assertGreater(len(big), 4000)
        self.assertEqual(reply(big), STOP_TEXT)

    def test_output_cap_3900(self):
        many = " ".join("https://zoom-update-%d.com/a.exe" % i for i in range(25))
        out = reply(many)
        self.assertLessEqual(len(out), 3900)
        huge = " ".join("https://very-long-subdomain-name-for-testing-%d.zoom-meeting-update.example-site-%d.com/path/%s.dmg" % (i, i, "x" * 150) for i in range(40))
        self.assertLessEqual(len(reply(huge)), 3900)
        self.assertLessEqual(len(reply("a" * 300000)), 3900)

    def test_too_many_links_not_green(self):
        many = " ".join("https://zoom.us/j/%d" % i for i in range(30))
        r = res(many)
        self.assertTrue(r["incomplete"])
        self.assertFalse(reply(many).startswith("🟢"))

    def test_empty_shows_usage(self):
        self.assertIn("/meet", reply(""))
        self.assertIn("/meet", reply("/meet"))

    def test_no_banned_words_in_output(self):
        samples = ["zoom.us/j/1", "zoom-meeting-update.com", "bit.ly/x", "", SEED,
                   "Press Win+R", "https://scam-zoom.com", "zoom.us/j/1 " + "a" * 5000]
        for s in samples:
            out = reply(s)
            self.assertIsNone(BANNED.search(out), (s[:30], out))
            self.assertIn("Not financial advice", out) if s != SEED else None

    def test_attacker_text_banned_words_masked(self):
        out = reply("https://scam-zoom-update.com/")
        self.assertIsNone(BANNED.search(out), out)

    def test_footer_and_layout(self):
        out = reply("zoom-meeting-update.com")
        self.assertLess(out.index("Technical Details"), out.index("Not financial advice"))
        self.assertTrue(out.startswith("🛑"))


class BrandTable(unittest.TestCase):
    def test_registry_covers_required_brands(self):
        names = {b["brand"] for b in B.MEETING_BRANDS}
        for n in ("Zoom", "Microsoft Teams", "Google Meet", "Calendly", "Webex", "Riverside", "Loom", "Telegram", "Discord"):
            self.assertIn(n, names)
        official = {d for b in B.MEETING_BRANDS for d in b.get("official", []) + b.get("extra_official", [])}
        for d in ("zoom.us", "zoom.com", "zoomgov.com", "teams.microsoft.com", "teams.live.com", "meet.google.com",
                  "calendly.com", "webex.com", "riverside.fm", "loom.com", "t.me", "discord.gg", "discord.com"):
            self.assertIn(d, official)

    def test_json_export_matches_and_is_valid(self):
        path = os.path.join(os.path.dirname(B.__file__), "meeting_brands.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data, json.loads(json.dumps(B.export_meeting_brands())))
        self.assertEqual(data["schema"], "costco_cat.meeting_brands.v1")
        for b in data["brands"]:
            for k in ("brand", "official", "tokens"):
                self.assertIn(k, b)

    def test_lookalike_v2_shape(self):
        for e in B.lookalike_v2_entries():
            self.assertIsInstance(e["official"], list)
            self.assertTrue(e["tokens"])


if __name__ == "__main__":
    unittest.main()

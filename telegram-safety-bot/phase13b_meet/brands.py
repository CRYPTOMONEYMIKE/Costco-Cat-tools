"""Meeting & invite brand registry for Phase 13B (/meet, /link, Browser Extension v1.1).

Pure data + stdlib. The same table is exported as meeting_brands.json by export_meeting_brands().

Fields per brand (lookalike_v2-compatible names):
  brand            display name
  official         official registrable domains (host == d or subdomain of d => official)
  extra_official   official hosts that live under a shared parent (exact or subdomain)
  official_parents parent company domains that are real but are NOT meeting links
  tokens           brand words matched on the confusable skeleton, anywhere in the host
  weak             ordinary-word brand names: an exact use on another site is not enough alone;
                   a typo, a bait word, a meeting word or another brand word is needed
  guard_prefix / guard_suffix  benign words that contain the token (teaming, zookeeper...)
"""
import json
import os

VERSION = "13B.1"
SCHEMA = "costco_cat.meeting_brands.v1"

MEETING_BRANDS = [
    {"brand": "Zoom", "official": ["zoom.us", "zoom.com", "zoomgov.com"],
     "official_parents": [], "tokens": ["zoomus", "zoomgov", "zoom"],
     "guard_prefix": ["zookeeper", "zoology", "zoosk"], "guard_suffix": []},
    {"brand": "Microsoft Teams", "official": ["teams.live.com"],
     "extra_official": ["teams.microsoft.com", "teams.microsoft.us", "teams.cloud.microsoft"],
     "official_parents": ["microsoft.com", "live.com", "office.com", "office365.com", "microsoftonline.com",
                          "microsoft.us", "cloud.microsoft", "skype.com", "outlook.com"],
     "tokens": ["microsoftteams", "msteams", "teams"], "weak": ["teams"],
     "guard_prefix": ["teaming", "teamster", "teamsters"], "guard_suffix": ["dreamteams", "dreamteam", "steamteams"]},
    {"brand": "Google Meet", "official": [], "extra_official": ["meet.google.com"],
     "official_parents": ["google.com", "goo.gle", "withgoogle.com"],
     "tokens": ["googlemeet", "gmeet"], "weak": [],
     "guard_prefix": [], "guard_suffix": []},
    {"brand": "Calendly", "official": ["calendly.com"], "tokens": ["calendly"],
     "guard_prefix": [], "guard_suffix": []},
    {"brand": "Webex", "official": ["webex.com", "webex.com.cn"], "official_parents": ["cisco.com"],
     "tokens": ["webex"], "guard_prefix": [], "guard_suffix": []},
    {"brand": "Riverside", "official": ["riverside.fm"], "tokens": ["riversidefm", "riverside"], "weak": ["riverside"],
     "guard_prefix": [], "guard_suffix": []},
    {"brand": "Loom", "official": ["loom.com"], "tokens": ["loom"], "weak": ["loom"],
     "guard_prefix": ["loomis", "loomer"], "guard_suffix": ["heirloom", "bloom", "gloom", "abloom"]},
    {"brand": "Telegram", "official": [], "extra_official": ["t.me", "telegram.me", "telegram.org", "telegram.dog"],
     "official_parents": [], "tokens": ["telegram"], "guard_prefix": [], "guard_suffix": []},
    {"brand": "Discord", "official": ["discord.gg", "discord.com", "discordapp.com", "discord.media"],
     "tokens": ["discord"], "guard_prefix": [], "guard_suffix": []},
    # Invite / document lures named in the research (DocSend phishing, LinkedIn podcast lures)
    {"brand": "DocSend", "official": ["docsend.com"], "official_parents": ["dropbox.com"],
     "tokens": ["docsend"], "guard_prefix": [], "guard_suffix": []},
    {"brand": "LinkedIn", "official": ["linkedin.com", "lnkd.in"], "tokens": ["linkedin"],
     "guard_prefix": [], "guard_suffix": []},
]

# Meeting-context words. "meet" is only a brand signal together with a meeting brand or these words.
MEETING_WORDS = ["meeting", "meetings", "meet", "call", "calls", "conference", "webinar", "interview",
                 "podcast", "invite", "invitation", "join", "video", "session", "room"]

# Bait words used in fake meeting / fake update lures.
UPDATE_BAIT_WORDS = ["update", "updates", "updated", "upgrade", "download", "downloads", "install",
                     "installer", "setup", "sdk", "plugin", "plugins", "extension", "addon", "fix",
                     "repair", "patch", "audio", "camera", "microphone", "mic", "driver", "codec",
                     "launcher", "client", "verify", "verification", "secure", "security", "support",
                     "login", "signin", "auth", "web", "app", "desktop", "online", "live", "official",
                     "recording", "recordings", "voicemail"]
STRONG_UPDATE_BAIT = ["update", "updates", "updated", "upgrade", "download", "downloads", "install",
                      "installer", "setup", "sdk", "plugin", "plugins", "extension", "addon", "fix",
                      "repair", "patch", "driver", "codec", "launcher", "verify", "verification",
                      "login", "signin", "support"]

EXECUTABLE_EXTENSIONS = ["exe", "msi", "dmg", "pkg", "zip", "rar", "7z", "iso", "img", "bat", "cmd",
                         "ps1", "sh", "scr", "vbs", "vbe", "js", "jse", "hta", "jar", "apk", "appx",
                         "msix", "deb", "rpm", "lnk", "wsf", "com", "pif", "gadget", "dll"]
# ".com" is a TLD, never treated as an extension (only matched as a path extension followed by ? or end
# is still ambiguous, so it is excluded).
PATH_EXEC_EXTENSIONS = [e for e in EXECUTABLE_EXTENSIONS if e != "com"]
MOBILE_STORE_HINT = ["apk"]

SHORTENERS = ["bit.ly", "t.co", "tinyurl.com", "goo.gl", "ow.ly", "is.gd", "buff.ly", "cutt.ly",
              "rebrand.ly", "shorturl.at", "rb.gy", "tiny.cc", "bl.ink", "s.id", "t.ly", "v.gd",
              "short.io", "dub.sh", "qrco.de", "lnkiy.in", "urlz.fr", "clck.ru", "shorte.st",
              "adf.ly", "trib.al", "bitly.com", "hyperurl.co", "soo.gd", "mcaf.ee", "su.pr",
              "tr.im", "x.co", "cli.gs", "ity.im", "q.gs", "po.st", "bc.vc", "u.to", "j.mp",
              "buzurl.com", "cutt.us", "kutt.it", "rotf.lol", "shorturl.com", "1url.com", "snip.ly"]

# Hosts that are open redirectors when they carry a URL in the query/path.
OPEN_REDIRECTORS = {
    "www.google.com": ["/url"], "google.com": ["/url"], "www.bing.com": ["/ck/"],
    "l.facebook.com": [], "lm.facebook.com": [], "l.instagram.com": [], "l.messenger.com": [],
    "out.reddit.com": [], "t.umblr.com": [], "slack-redir.net": [], "away.vk.com": [],
    "youtube.com": ["/redirect"], "www.youtube.com": ["/redirect"], "href.li": [],
    "steamcommunity.com": ["/linkfilter"], "www.linkedin.com": ["/redir/redirect"],
    "linkedin.com": ["/redir/redirect"], "safelinks.protection.outlook.com": [],
    "urldefense.com": [], "urldefense.proofpoint.com": [],
}
REDIRECT_PARAMS = ["url", "u", "q", "target", "dest", "destination", "redirect", "redirect_url",
                   "redirect_uri", "redir", "next", "continue", "return", "returnurl", "return_to",
                   "goto", "to", "out", "link", "r", "forward", "callback", "checkout_url"]

# Anyone can host content here: judge the subdomain labels, not the platform.
SHARED_HOSTING_ROOTS = ["github.io", "gitlab.io", "pages.dev", "workers.dev", "vercel.app", "netlify.app",
                        "web.app", "firebaseapp.com", "blogspot.com", "wixsite.com", "weebly.com",
                        "wordpress.com", "sites.google.com", "glitch.me", "repl.co", "replit.app",
                        "onrender.com", "herokuapp.com", "surge.sh", "azurewebsites.net", "r2.dev",
                        "ipfs.io", "dweb.link", "cf-ipfs.com", "cloudflare-ipfs.com", "ipfs.dweb.link",
                        "4everland.io", "s3.amazonaws.com", "storage.googleapis.com", "notion.site",
                        "framer.website", "carrd.co", "webflow.io", "godaddysites.com", "typedream.app",
                        "000webhostapp.com", "ngrok.io", "ngrok-free.app", "trycloudflare.com",
                        "translate.goog", "appspot.com", "fly.dev", "railway.app", "bitbucket.io",
                        "sharepoint.com", "blob.core.windows.net", "dropboxusercontent.com",
                        "googleusercontent.com", "duckdns.org", "ddns.net", "hopto.org", "zapto.org",
                        "serveo.net", "loca.lt", "telebit.io"]

RISKY_TLDS = ["zip", "mov", "xyz", "top", "click", "bond", "rest", "quest", "cfd", "sbs", "icu", "cyou",
              "lol", "site", "online", "live", "buzz", "monster", "fit", "cam", "work", "live", "info",
              "support", "help", "download", "app.fake"]

MULTI_SUFFIXES = ["co.uk", "org.uk", "me.uk", "ac.uk", "gov.uk", "com.au", "net.au", "org.au", "co.nz",
                  "org.nz", "co.jp", "ne.jp", "or.jp", "com.br", "net.br", "com.mx", "com.ar", "com.tr",
                  "com.cn", "net.cn", "org.cn", "co.in", "net.in", "org.in", "co.za", "org.za", "com.sg",
                  "com.hk", "com.tw", "co.kr", "co.id", "com.my", "com.ph", "com.vn", "com.ua", "com.pl",
                  "co.il", "com.co", "webex.com.cn", "com.ng", "co.ke"]

# Real sites whose names legitimately contain a meeting brand word.
BENIGN_DOMAINS = ["riverside.com", "riversidetheatre.com", "loom.co", "heirloom.com", "bloom.com",
                  "jitsi.org", "meet.jit.si", "whereby.com", "teamsnap.com", "zoominfo.com",
                  "skype.com", "gotomeeting.com", "bluejeans.com", "chime.aws"]


def _entry(b):
    e = {
        "brand": b["brand"],
        "official": list(b.get("official", [])),
        "extra_official": list(b.get("extra_official", [])),
        "official_parents": list(b.get("official_parents", [])),
        "tokens": list(b.get("tokens", [])),
        "weak": list(b.get("weak", [])),
        "guard_prefix": list(b.get("guard_prefix", [])),
        "guard_suffix": list(b.get("guard_suffix", [])),
    }
    return e


def export_meeting_brands():
    """Return the JSON/JS-ready rule table (dict)."""
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "generated_for": ["/meet", "/link (lookalike_v2 BRANDS)", "Browser Extension v1.1 protectedBrands"],
        "brands": [_entry(b) for b in MEETING_BRANDS],
        "meeting_words": list(MEETING_WORDS),
        "update_bait_words": list(UPDATE_BAIT_WORDS),
        "strong_update_bait": list(STRONG_UPDATE_BAIT),
        "executable_extensions": list(PATH_EXEC_EXTENSIONS),
        "shorteners": list(SHORTENERS),
        "open_redirectors": {k: list(v) for k, v in OPEN_REDIRECTORS.items()},
        "redirect_params": list(REDIRECT_PARAMS),
        "shared_hosting_roots": list(SHARED_HOSTING_ROOTS),
        "risky_tlds": sorted(set(RISKY_TLDS)),
        "multi_suffixes": list(MULTI_SUFFIXES),
        "benign_domains": list(BENIGN_DOMAINS),
        "notes": [
            "official: host == d or host endswith '.' + d  => real site for that brand.",
            "extra_official: same rule, for official hosts under a shared parent (meet.google.com).",
            "official_parents: real company domains that are not meeting links (google.com, microsoft.com).",
            "weak tokens need a typo, bait word, meeting word or other brand word to count as a lookalike.",
            "Match tokens on the confusable skeleton (punycode decoded, NFKC/NFKD, Cyrillic/Greek map, leet).",
        ],
    }


def lookalike_v2_entries():
    """Brand entries shaped exactly like lookalike_v2.BRANDS (brand/official/extra_official/tokens/weak/guards)."""
    out = []
    for b in MEETING_BRANDS:
        e = {"brand": b["brand"], "official": list(b.get("official", []))}
        if b.get("extra_official"):
            e["extra_official"] = list(b["extra_official"])
        e["tokens"] = list(b.get("tokens", []))
        if b.get("weak"):
            e["weak"] = list(b["weak"])
        if b.get("guard_prefix"):
            e["guard_prefix"] = list(b["guard_prefix"])
        if b.get("guard_suffix"):
            e["guard_suffix"] = list(b["guard_suffix"])
        out.append(e)
    return out


def write_meeting_brands_json(path=None):
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)), "meeting_brands.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(export_meeting_brands(), f, indent=2, ensure_ascii=False)
        f.write("\n")
    return path


if __name__ == "__main__":
    print(write_meeting_brands_json())

#!/usr/bin/env python3
"""Standing public hosting for Red Flag graphics on the Costco Cat Wix site ONLY.

Why two steps: the Wix connector is an MCP tool with OAuth held by the platform; a box
script cannot call it or hold its credentials. So this helper does every scriptable part
and prints the ONE exact MCP call to make in between.

  1) python3 host_graphic.py prep <png>            -> copies the PNG into the hosting folder,
                                                      writes <copy>.b64, prints the MCP call
  2) CallDynamicTool(namespace="user-Wix-mcp", toolName="UploadImageToWixSite",
                     arguments=<printed "arguments">, write_to_file=true)
     (imageBase64 is passed as "$file:/abs/path.b64", which the platform expands)
  3) python3 host_graphic.py verify --file <copy> --result <saved MCP result file>
        (or --url <https url> if you already have it)
                                                   -> downloads the public URL, checks HTTP 200,
                                                      image content-type and identical bytes,
                                                      appends to research_work/hosted_graphics.jsonl,
                                                      prints {"url": ...} for Buffer.

Site lock: Costco Cat (costcocat.com) siteId b9b91998-58ae-4af4-8eb6-8ee821d1fbdb only.
Never the Aaaa Genetics site. Uploading here does not post anything anywhere.
"""
import argparse, base64, datetime as dt, hashlib, json, os, re, shutil, subprocess, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
COSTCOCAT_SITE_ID = "b9b91998-58ae-4af4-8eb6-8ee821d1fbdb"
HOST_DIR = os.path.join(HERE, "redflags_graphics_hosted")
LEDGER = os.path.join(HERE, "research_work", "hosted_graphics.jsonl")
PT = ZoneInfo("America/Vancouver")
MAX_BYTES = 7 * 1024 * 1024  # keep base64 well under the 10 MB tool payload
URL_RE = re.compile(r"https://static\.wixstatic\.com/media/[A-Za-z0-9_~.\-]+")
MAGIC = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}


def sniff(b):
    for k, v in MAGIC.items():
        if b.startswith(k):
            return v
    return None


def sha256(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def stamp():
    return dt.datetime.now(PT).strftime("%Y%m%d-%H%M%S")


def cmd_prep(a):
    src = os.path.abspath(a.file)
    data = open(src, "rb").read()
    mime = sniff(data)
    if not mime:
        print(json.dumps({"error": "not a PNG/JPEG"})); return 2
    if len(data) > MAX_BYTES:
        print(json.dumps({"error": f"file is {len(data)} bytes; shrink below {MAX_BYTES}"})); return 2
    os.makedirs(HOST_DIR, exist_ok=True)
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.basename(src))
    dst = os.path.join(HOST_DIR, f"{stamp()}_{base}")
    shutil.copyfile(src, dst)
    b64 = dst + ".b64"
    with open(b64, "w") as f:
        f.write(base64.b64encode(data).decode())
    display = a.display_name or os.path.splitext(base)[0]
    call = {"namespace": "user-Wix-mcp", "toolName": "UploadImageToWixSite", "write_to_file": True,
            "mcpDetails": {"description": "Upload one Red Flags graphic to the Costco Cat site's media library for public hosting"},
            "arguments": {"siteId": COSTCOCAT_SITE_ID, "imageBase64": f"$file:{b64}", "mimeType": mime,
                          "displayName": display}}
    print(json.dumps({"file": dst, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                      "mime": mime, "mcp_call": call}, indent=1))
    return 0


def extract_url(text):
    m = URL_RE.findall(text)
    if not m:
        return None
    # prefer the exact media URL (no resize/transform path)
    m.sort(key=len)
    return m[0]


def download(url, out):
    r = subprocess.run(["curl", "-sS", "-L", "--max-time", "60", "-o", out, "-w", "%{http_code} %{content_type}", url],
                       capture_output=True, text=True)
    code, _, ctype = r.stdout.strip().partition(" ")
    return int(code or 0), ctype, r.stderr.strip()


def cmd_verify(a):
    f = os.path.abspath(a.file)
    url = a.url
    media_id = None
    if not url and a.result:
        txt = open(a.result, errors="replace").read()
        if COSTCOCAT_SITE_ID not in txt and "b9b91998" not in txt:
            pass  # result files may not echo the site id; site lock is enforced at prep time
        url = extract_url(txt)
        m = re.search(r'"(?:id|mediaId|fileId)"\s*:\s*"([^"]+)"', txt)
        media_id = m.group(1) if m else None
    if not url or not url.startswith("https://"):
        print(json.dumps({"ok": False, "error": "no https wixstatic URL found"})); return 2
    tmp = f + ".downloaded"
    code, ctype, err = download(url, tmp)
    same = os.path.exists(tmp) and sha256(tmp) == sha256(f)
    ok = code == 200 and ctype.startswith("image/") and same
    row = {"ts_pt": dt.datetime.now(PT).strftime("%Y-%m-%d %I:%M %p PT"), "file": f, "sha256": sha256(f),
           "url": url, "media_id": media_id, "site_id": COSTCOCAT_SITE_ID, "http": code, "content_type": ctype,
           "bytes_match": same, "ok": ok, "purpose": a.purpose, "posted_anywhere": False}
    if os.path.exists(tmp):
        os.remove(tmp)
    if not a.no_ledger:
        with open(LEDGER, "a") as fh:
            fh.write(json.dumps(row) + "\n")
    print(json.dumps(row, indent=1))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("prep"); p.add_argument("file"); p.add_argument("--display-name")
    p = sp.add_parser("verify"); p.add_argument("--file", required=True); p.add_argument("--url")
    p.add_argument("--result"); p.add_argument("--purpose", default="redflags_graphic")
    p.add_argument("--no-ledger", action="store_true")
    a = ap.parse_args(argv)
    return {"prep": cmd_prep, "verify": cmd_verify}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

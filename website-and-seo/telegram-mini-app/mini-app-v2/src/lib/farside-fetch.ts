import { spawn } from "node:child_process";
import { fetchText, SourceError } from "./http";

const FARSIDE_URLS = new Set(["https://farside.co.uk/btc/", "https://farside.co.uk/eth/"]);
const PYTHON_BINS = ["python3", "python"];

function fetchWithPythonBin(bin: string, url: string): Promise<string> {
  const script = `
import sys, urllib.request, urllib.error
from urllib.parse import urljoin, urlparse

ALLOWED = {"farside.co.uk"}
MAX = 2000000
url = sys.argv[1]

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def allowed(value):
    parsed = urlparse(value)
    return parsed.scheme == "https" and parsed.hostname in ALLOWED

if not allowed(url):
    sys.exit(2)

opener = urllib.request.build_opener(NoRedirect)
headers = {
  "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
  "Accept": "text/html,application/xhtml+xml",
  "Accept-Language": "en-US,en;q=0.9",
}
current = url
for hop in range(4):
    req = urllib.request.Request(current, headers=headers)
    try:
        resp = opener.open(req, timeout=20)
    except urllib.error.HTTPError as err:
        if err.code in (301, 302, 303, 307, 308):
            location = err.headers.get("Location")
            if not location or hop == 3:
                sys.exit(3)
            nxt = urljoin(current, location)
            if not allowed(nxt):
                sys.exit(4)
            current = nxt
            continue
        raise
    data = resp.read(MAX + 1)
    if len(data) > MAX:
        sys.exit(5)
    sys.stdout.buffer.write(data)
    break
else:
    sys.exit(6)
`;
  return new Promise((resolve, reject) => {
    const child = spawn(bin, ["-c", script, url], {
      stdio: ["ignore", "pipe", "pipe"],
      env: {
        PATH: process.env.PATH || "/usr/local/bin:/usr/bin:/bin",
        LANG: "C.UTF-8",
      } as unknown as NodeJS.ProcessEnv,
    });
    let out = "";
    let err = "";
    const timer = setTimeout(() => {
      child.kill("SIGKILL");
      reject(new SourceError());
    }, 22000);
    child.stdout.on("data", (chunk) => {
      out += chunk.toString("utf8");
      if (out.length > 2_000_000) {
        child.kill("SIGKILL");
        reject(new SourceError());
      }
    });
    child.stderr.on("data", (chunk) => {
      err += chunk.toString("utf8");
    });
    child.on("error", () => {
      clearTimeout(timer);
      reject(new SourceError());
    });
    child.on("close", (code) => {
      clearTimeout(timer);
      if (code === 0 && out.includes("<table") && !out.includes("Just a moment")) resolve(out);
      else reject(new SourceError(err.slice(0, 120)));
    });
  });
}

async function fetchWithPython(url: string): Promise<string> {
  if (!FARSIDE_URLS.has(url)) throw new SourceError();
  let lastError: unknown;
  for (const bin of PYTHON_BINS) {
    try {
      return await fetchWithPythonBin(bin, url);
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError instanceof Error ? lastError : new SourceError();
}

export async function fetchFarsideHtml(url: string): Promise<string> {
  if (!FARSIDE_URLS.has(url)) throw new SourceError();
  try {
    return await fetchText(url);
  } catch {
    return fetchWithPython(url);
  }
}

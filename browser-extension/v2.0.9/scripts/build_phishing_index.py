#!/usr/bin/env python3
"""
Build the compact local phishing & lookalike domain index for the
Costco Cat Safety Browser Extension (Manifest V3).

Reads Kepler #2's normalized phishing feeds on disk, merges & deduplicates them,
filters out protected legitimate domains and bare shared-hosting roots, and emits:
  - data/phishing_hashes.bin : sorted 64-bit big-endian SHA-256 prefixes (8 bytes/domain)
  - data/path_hashes.bin     : sorted 64-bit big-endian SHA-256 prefixes for host/path entries
  - data/rules.json          : allowlist, shared hosting roots, Costco Cat & crypto lookalike brand rules, metadata
"""
import hashlib
import json
import os
import struct
import time

V1_PATH = "/workspace/ccat/kepler2-3jobs-2026-12-19/phishing_domains_feed.json"
V2_PATH = "/workspace/ccat/kepler2-3jobs-2026-12-19-v2/job2a_phishing_drainer_domains.json"
OUT_DIR = "/workspace/costco_cat_tools/browser_extension/data"

# Legitimate domains that must NEVER be flagged
EXTRA_ALLOWLIST = [
    "costcocat.com",
    "dexscreener.com",
    "pump.fun",
    "jup.ag",
    "jupiter.ag",
    "raydium.io",
    "orca.so",
    "meteora.ag",
    "phantom.app",
    "phantom.com",
    "solflare.com",
    "backpack.app",
    "metamask.io",
    "solscan.io",
    "solana.fm",
    "explorer.solana.com",
    "birdeye.so",
    "rugcheck.xyz",
    "gopluslabs.io",
    "etherscan.io",
    "basescan.org",
    "bscscan.com",
    "arbiscan.io",
    "polygonscan.com",
    "uniswap.org",
    "app.uniswap.org",
    "coingecko.com",
    "coinmarketcap.com",
    "binance.com",
    "coinbase.com",
    "kraken.com",
    "google.com",
    "github.com",
    "x.com",
    "twitter.com",
    "telegram.org",
    "web.telegram.org",
    "discord.com",
    "youtube.com",
    "reddit.com",
    "wikipedia.org",
    "cloudflare.com",
    "brave.com",
    "chromewebstore.google.com",
    # v1.0.2: verified official crypto domains that used to arrive via the imported
    # MetaMask whitelist. Curated by hand; the imported whitelist is no longer used.
    "opensea.io",
    "ledger.com",
    "trezor.io",
    "solana.com",
    "magiceden.io",
    "tensor.trade",
    "myetherwallet.com",
    "revoke.cash",
    "walletconnect.com",
    "walletconnect.org",
]

# v1.0.2: NEVER imported into the allowlist. MetaMask's eth-phishing-detect whitelist
# (v1 feed "excluded.protected_list") contains lookalikes such as metmask.com,
# metacask.com and opensea.ru, plus 127.0.0.1. Only CURATED_ALLOWLIST may be green SAFE.
NEVER_ALLOWLIST = [
    "localhost", "127.0.0.1", "[::1]", "0.0.0.0",
    "t.me", "discord.gg",
]

# v1.0.2: shared hosts whose pages anyone can create. Checked BEFORE the allowlist,
# so e.g. sites.google.com does not inherit SAFE from google.com.
EXTRA_SHARED_HOSTS_V102 = [
    "sites.google.com",
    "docs.google.com",
    "drive.google.com",
    "t.me",
    "discord.gg",
]

# Shared hosting roots: NEVER flag the bare root; only flag specific phishing subdomains
EXTRA_SHARED_ROOTS = [
    "vercel.app",
    "netlify.app",
    "github.io",
    "gitlab.io",
    "pages.dev",
    "workers.dev",
    "web.app",
    "firebaseapp.com",
    "herokuapp.com",
    "fly.dev",
    "onrender.com",
    "railway.app",
    "glitch.me",
    "blogspot.com",
    "wordpress.com",
    "wixsite.com",
    "weebly.com",
    "godaddysites.com",
    "squarespace.com",
    "notion.site",
    "gitbook.io",
    "linktr.ee",
    "sites.google.com",
    "docs.google.com",
    "drive.google.com",
    "forms.gle",
    "cloudflare-ipfs.com",
    "cf-ipfs.com",
    "ipfs.io",
    "ipfs.dweb.link",
    "dweb.link",
    "nftstorage.link",
    "r2.dev",
    "ic0.app",
    "icp0.io",
    "azurewebsites.net",
    "cloudfront.net",
    "s3.amazonaws.com",
    "storage.googleapis.com",
    "replit.app",
    "repl.co",
    "surge.sh",
    "bitbucket.io",
    "myshopify.com",
    "carrd.co",
    "framer.website",
    "webflow.io",
    "typedream.app",
    "fleek.co",
    "4everland.app",
    "ngrok.io",
    "ngrok-free.app",
]

PROTECTED_BRANDS = [
    {
        "brand": "Costco Cat",
        "officialDomains": ["costcocat.com"],
        "tokens": ["costcocat", "costcopussycat", "ccat"],
        "strictSubstring": ["costcocat", "costcopussycat"],
        "maxEditDistance": 2,
    },
    {
        "brand": "Phantom Wallet",
        "officialDomains": ["phantom.app", "phantom.com"],
        "tokens": ["phantom"],
        "strictSubstring": ["phantomwallet", "phantom-app", "phantomapp"],
        "maxEditDistance": 1,
    },
    {
        "brand": "Jupiter Exchange",
        "officialDomains": ["jup.ag", "jupiter.ag"],
        "tokens": ["jupiter", "jup"],
        "strictSubstring": ["jup-ag", "jupiter-ag", "jupag", "jupiterswap", "jup-airdrop"],
        "maxEditDistance": 1,
    },
    {
        "brand": "Raydium",
        "officialDomains": ["raydium.io"],
        "tokens": ["raydium"],
        "strictSubstring": ["raydium"],
        "maxEditDistance": 2,
    },
    {
        "brand": "DexScreener",
        "officialDomains": ["dexscreener.com"],
        "tokens": ["dexscreener"],
        "strictSubstring": ["dexscreener"],
        "maxEditDistance": 2,
    },
    {
        "brand": "pump.fun",
        "officialDomains": ["pump.fun"],
        "tokens": ["pumpfun"],
        "strictSubstring": ["pumpfun", "pump-fun"],
        "maxEditDistance": 1,
    },
    {
        "brand": "MetaMask",
        "officialDomains": ["metamask.io"],
        "tokens": ["metamask"],
        "strictSubstring": ["metamask"],
        "maxEditDistance": 2,
    },
    {
        "brand": "Solflare",
        "officialDomains": ["solflare.com"],
        "tokens": ["solflare"],
        "strictSubstring": ["solflare"],
        "maxEditDistance": 2,
    },
    {
        "brand": "Solscan",
        "officialDomains": ["solscan.io"],
        "tokens": ["solscan"],
        "strictSubstring": ["solscan"],
        "maxEditDistance": 2,
    },
    {
        "brand": "OpenSea",
        "officialDomains": ["opensea.io", "opensea.com"],
        "tokens": ["opensea"],
        "strictSubstring": ["opensea"],
        "maxEditDistance": 1,
    },
    {
        "brand": "Uniswap",
        "officialDomains": ["uniswap.org"],
        "tokens": ["uniswap"],
        "strictSubstring": ["uniswap"],
        "maxEditDistance": 2,
    },
]


def normalize_host(raw: str) -> str:
    h = raw.strip().lower().rstrip(".")
    if h.startswith("www."):
        h = h[4:]
    return h


def sha256_u64(text: str) -> int:
    digest = hashlib.sha256(text.encode("utf-8")).digest()
    return struct.unpack(">Q", digest[:8])[0]


def main():
    t0 = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)

    with open(V1_PATH, "r", encoding="utf-8") as f:
        v1 = json.load(f)
    with open(V2_PATH, "r", encoding="utf-8") as f:
        v2 = json.load(f)

    # v1.0.2: curated allowlist only. Do NOT import v1 excluded.protected_list
    # (MetaMask whitelist), which contains lookalike domains.
    allowlist = set(normalize_host(d) for d in EXTRA_ALLOWLIST)
    shared_preview = set(normalize_host(d) for d in EXTRA_SHARED_ROOTS + EXTRA_SHARED_HOSTS_V102)
    for d in v1.get("excluded", {}).get("shared_roots_list", []):
        shared_preview.add(normalize_host(d))
    for bad in NEVER_ALLOWLIST:
        allowlist.discard(normalize_host(bad))
    allowlist -= shared_preview
    allowlist.discard("metamask.com")

    shared_roots = set(normalize_host(d) for d in EXTRA_SHARED_ROOTS + EXTRA_SHARED_HOSTS_V102)
    for d in v1.get("excluded", {}).get("shared_roots_list", []):
        shared_roots.add(normalize_host(d))

    # Merge v1 + v2 domains
    domains = set()
    for d in v1.get("domains", []):
        nd = normalize_host(d)
        if nd and "." in nd and nd not in allowlist and nd not in shared_roots:
            domains.add(nd)
    for d in v2.get("domains", []):
        nd = normalize_host(d)
        if nd and "." in nd and nd not in allowlist and nd not in shared_roots:
            domains.add(nd)

    # Also include IP addresses from v1 if present
    for ip in v1.get("ip_addresses", []):
        nip = ip.strip()
        if nip and nip not in allowlist:
            domains.add(nip)

    # Hash domains to sorted unique 64-bit big-endian ints
    domain_hashes = sorted(set(sha256_u64(d) for d in domains))
    phish_bin_path = os.path.join(OUT_DIR, "phishing_hashes.bin")
    with open(phish_bin_path, "wb") as f:
        for h in domain_hashes:
            f.write(struct.pack(">Q", h))

    # Hash path-specific entries (e.g. sites.google.com/...)
    raw_paths = v1.get("path_specific_entries", [])
    norm_paths = set()
    for entry in raw_paths:
        e = entry.strip().lower().rstrip("/")
        if e.startswith("www."):
            e = e[4:]
        if e and "/" in e:
            norm_paths.add(e)
    path_hashes = sorted(set(sha256_u64(p) for p in norm_paths))
    path_bin_path = os.path.join(OUT_DIR, "path_hashes.bin")
    with open(path_bin_path, "wb") as f:
        for h in path_hashes:
            f.write(struct.pack(">Q", h))

    rules = {
        "metadata": {
            "builtAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "hashAlgorithm": "SHA-256-64BE",
            "totalDomainsIndexed": len(domain_hashes),
            "totalPathsIndexed": len(path_hashes),
            "sources": [
                "MetaMask eth-phishing-detect",
                "ScamSniffer Public Domain Blacklist",
                "Polkadot.js Phishing List",
                "Phantom Blocklist (Wayback snapshot)",
            ],
            "officialCcatMint": "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH",
        },
        "allowlist": sorted(allowlist),
        "sharedHostingRoots": sorted(shared_roots),
        "protectedBrands": PROTECTED_BRANDS,
    }
    rules_path = os.path.join(OUT_DIR, "rules.json")
    with open(rules_path, "w", encoding="utf-8") as f:
        json.dump(rules, f, indent=2)

    elapsed = time.time() - t0
    print(f"Built phishing index in {elapsed:.2f}s:")
    print(f"  phishing_hashes.bin: {len(domain_hashes):,} hashes ({os.path.getsize(phish_bin_path):,} bytes)")
    print(f"  path_hashes.bin:     {len(path_hashes):,} hashes ({os.path.getsize(path_bin_path):,} bytes)")
    print(f"  rules.json:          {len(allowlist)} allowlist, {len(shared_roots)} shared roots, {len(PROTECTED_BRANDS)} brands ({os.path.getsize(rules_path):,} bytes)")


if __name__ == "__main__":
    main()

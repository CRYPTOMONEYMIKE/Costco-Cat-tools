# Hijacked Front-End Watch

A standalone monitor that spots signs of a **domain takeover or front-end hijack** on official crypto sites (a changed registrar, changed nameservers, a new CNAME, or a changed TLS certificate). It uses only the Python 3.10+ standard library and needs **no API keys**.

**Private by design:** anomalies are only appended to `private_review_queue.jsonl` for a human to review. This tool never posts to Telegram, X or anywhere else.

## Use

```bash
# from this folder (frontend_watch/) or from the bundle root
python3 -m frontend_watch --init-baseline     # save today's snapshot as the baseline
python3 -m frontend_watch --dry-run           # compare now, print alerts, write nothing
python3 -m frontend_watch --check             # compare and append new alerts to the private queue
python3 -m frontend_watch --check --json      # same, JSON output
python3 -m frontend_watch --check --state-dir /path/to/state   # keep baseline + queue elsewhere
python3 -m frontend_watch --check --accept-changes            # after review, move the baseline forward
```

Run `--check` on a schedule (for example every hour from cron). Exit codes: 0 = no alerts, 1 = alerts found (or partial coverage on --init-baseline), 3 = usage or data error.

## What it checks

| Source | How | What is compared |
|---|---|---|
| DNS | DNS-over-HTTPS JSON from dns.google, falling back to cloudflare-dns.com | A, AAAA, CNAME of the watched host; NS of the registrable domain |
| RDAP | IANA bootstrap (data.iana.org/rdap/dns.json) then the TLD's RDAP server | registrar (name + IANA id), registry nameservers, lock statuses |
| TLS | direct TLS handshake on port 443 with certificate verification | issuer, subject, SAN list, SHA-256 fingerprint |

Alert kinds: `registrar_change` (critical), `dns_nameserver_change` / `rdap_nameserver_change` (critical when the DNS provider changes, else high), `rdap_domain_missing`, `dns_nxdomain` (critical), `registry_lock_removed`, `dns_ns_missing`, `dns_address_missing`, `cname_change` (high), `tls_san_change`, `tls_cert_invalid` (high), `tls_issuer_change` (medium), `dns_address_drift` (info: CDN rotation is common), `partial_coverage` (info).

## Honest partial coverage

If a source fails, its fields are **not** compared, so an outage never creates a false takeover alarm. The domain is marked `partial_coverage`, and an info record goes to the queue (once per domain per day). TLDs with no RDAP service (.ag, .io, .so, .us) always show RDAP as `unsupported`; their nameservers are still watched through DNS.

## Network safety (SSRF guard)

- Only https on port 443, no userinfo, and only allowlisted DoH / RDAP / IANA hosts (RDAP hosts come from the IANA bootstrap).
- IP-literal URLs are always refused, including disguised forms such as `0x7f000001`, `2130706433`, `127.1` and `0177.0.0.1`.
- Every resolved address must be public. The box proxy range `198.18.0.0/15` is accepted only after DNS resolution, and only for allowlisted hosts (or watchlist hosts for the TLS probe).
- Redirects are followed manually, and every hop goes through the same guard.

## Files

- `watchlist.json`: 20 curated official domains
- `frontend_watch/`: the code (`collect.py`, `diff.py`, `queue.py`, `net.py`, `__main__.py`)
- `baselines.json`, `private_review_queue.jsonl`: created at runtime (the queue is chmod 600)

Not financial advice. Costco Cat is not affiliated with Costco. https://costcocat.com

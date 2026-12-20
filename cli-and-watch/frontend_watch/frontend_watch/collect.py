"""Snapshot collection: DoH DNS records, RDAP registrar + nameservers, TLS certificate summary."""
import re
import urllib.parse

from . import net

MULTI_SUFFIXES = {"co.uk", "org.uk", "com.au", "co.nz", "com.br", "co.jp", "com.sg", "com.hk"}
DOH_ENDPOINTS = [("dns.google", "https://dns.google/resolve?name={name}&type={rtype}"),
                 ("cloudflare-dns.com", "https://cloudflare-dns.com/dns-query?name={name}&type={rtype}")]
IANA_BOOTSTRAP = "https://data.iana.org/rdap/dns.json"
TYPE_NUM = {"A": 1, "NS": 2, "CNAME": 5, "AAAA": 28}
DOMAIN_OK = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$")


def registrable(domain):
    labels = domain.lower().rstrip(".").split(".")
    if len(labels) >= 3 and ".".join(labels[-2:]) in MULTI_SUFFIXES:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


class Collector:
    def __init__(self, fetch=None, tls=None, timeout=8.0, tls_enabled=True):
        self.fetch = fetch or (lambda url, allowed: net.fetch_json(url, allowed, timeout=timeout))
        self.tls = tls or (lambda host: net.tls_probe(host, timeout=timeout))
        self.tls_enabled = tls_enabled
        self._bootstrap = None
        self._bootstrap_error = None

    # ---------------- DNS
    def doh(self, name, rtype):
        errors = []
        for host, tmpl in DOH_ENDPOINTS:
            url = tmpl.format(name=urllib.parse.quote(name), rtype=rtype)
            try:
                status, data = self.fetch(url, {host})
            except (net.FetchError, net.BlockedURL) as e:
                errors.append("%s: %s" % (host, getattr(e, "kind", "blocked")))
                continue
            if status != 200 or not isinstance(data, dict):
                errors.append("%s: HTTP %s" % (host, status))
                continue
            rcode = data.get("Status")
            answers = data.get("Answer") or []
            want = TYPE_NUM[rtype]
            vals = sorted({str(a.get("data", "")).strip().rstrip(".").lower() for a in answers
                           if a.get("type") == want and a.get("data")})
            cnames = sorted({str(a.get("data", "")).strip().rstrip(".").lower() for a in answers if a.get("type") == 5})
            return {"status": "ok" if rcode == 0 else ("nxdomain" if rcode == 3 else "rcode_%s" % rcode),
                    "values": vals, "cnames": cnames, "resolver": host}
        return {"status": "error", "values": [], "cnames": [], "errors": errors}

    def dns_snapshot(self, domain, reg):
        out, cov = {}, {}
        for rt in ("A", "AAAA", "CNAME"):
            r = self.doh(domain, rt)
            cov[rt] = r["status"]
            out[rt] = r["values"] if rt != "CNAME" else sorted(set(r["values"]) | set(r["cnames"]))
            if rt == "A":
                out["A_status"] = r["status"]
        # zone NS: the registrable domain's delegation
        r = self.doh(reg, "NS")
        cov["NS"] = r["status"]
        out["NS"] = r["values"]
        return out, cov

    # ---------------- RDAP
    def bootstrap(self):
        if self._bootstrap is not None or self._bootstrap_error:
            return self._bootstrap
        try:
            status, data = self.fetch(IANA_BOOTSTRAP, net.BOOTSTRAP_HOSTS)
            if status != 200 or not isinstance(data, dict):
                raise net.FetchError("http_error", "bootstrap unavailable")
            m, hosts = {}, set()
            for tlds, urls in data.get("services", []):
                for t in tlds:
                    m[t.lower()] = list(urls)
                for u in urls:
                    h = urllib.parse.urlsplit(u).hostname
                    if h:
                        hosts.add(h.lower())
            self._bootstrap = (m, hosts)
        except (net.FetchError, net.BlockedURL, ValueError, TypeError) as e:
            self._bootstrap_error = getattr(e, "kind", "error")
        return self._bootstrap

    def rdap_snapshot(self, reg):
        tld = reg.rsplit(".", 1)[-1]
        boot = self.bootstrap()
        if not boot:
            return {"status": "unavailable", "reason": "IANA RDAP bootstrap unavailable (%s)" % self._bootstrap_error}
        m, hosts = boot
        bases = m.get(tld)
        if not bases:
            return {"status": "unsupported", "reason": "no RDAP service published for .%s" % tld}
        last = None
        for base in bases:
            url = base.rstrip("/") + "/domain/" + urllib.parse.quote(reg)
            try:
                status, data = self.fetch(url, hosts)
            except (net.FetchError, net.BlockedURL) as e:
                last = getattr(e, "kind", "blocked")
                continue
            if status == 404:
                return {"status": "not_found"}
            if not isinstance(data, dict):
                last = "bad_json"
                continue
            registrar, registrar_id = None, None
            for ent in data.get("entities") or []:
                if "registrar" in (ent.get("roles") or []):
                    for v in ((ent.get("vcardArray") or [None, []])[1] or []):
                        if isinstance(v, list) and v and v[0] == "fn" and len(v) > 3 and v[3]:
                            registrar = str(v[3]).strip()
                    for pid in ent.get("publicIds") or []:
                        if "IANA" in str(pid.get("type", "")):
                            registrar_id = str(pid.get("identifier"))
                    break
            ns = sorted({str(n.get("ldhName", "")).strip().rstrip(".").lower() for n in data.get("nameservers") or []
                         if n.get("ldhName")})
            events = {e.get("eventAction"): e.get("eventDate") for e in data.get("events") or []}
            return {"status": "ok", "registrar": registrar, "registrar_id": registrar_id, "nameservers": ns,
                    "domain_status": sorted(str(s) for s in data.get("status") or []),
                    "last_changed": events.get("last changed")}
        return {"status": "error", "reason": last or "unknown"}

    # ---------------- TLS
    def tls_snapshot(self, domain):
        if not self.tls_enabled:
            return {"status": "skipped"}
        try:
            return self.tls(domain)
        except (net.FetchError, net.BlockedURL) as e:
            return {"status": "error", "reason": getattr(e, "kind", "blocked")}
        except Exception as e:  # never crash the whole run on one host
            return {"status": "error", "reason": e.__class__.__name__}

    def snapshot(self, entry):
        domain = entry["domain"].lower().rstrip(".")
        if not DOMAIN_OK.fullmatch(domain) or net.ip_literal_kind(domain)[0] != "none":
            raise ValueError("invalid watchlist domain")
        reg = (entry.get("rdap_domain") or registrable(domain)).lower()
        dns, dns_cov = self.dns_snapshot(domain, reg)
        rdap = self.rdap_snapshot(reg)
        tls = self.tls_snapshot(domain)
        coverage = {"dns": dns_cov, "rdap": rdap.get("status"), "tls": tls.get("status")}
        partial = (any(v not in ("ok", "nxdomain") for v in dns_cov.values()) or rdap.get("status") != "ok"
                   or tls.get("status") not in ("ok", "skipped"))
        return {"domain": domain, "registrable": reg, "dns": dns, "rdap": rdap, "tls": tls,
                "coverage": coverage, "partial": partial}

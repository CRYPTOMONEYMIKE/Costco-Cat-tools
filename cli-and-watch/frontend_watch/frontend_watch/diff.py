"""Compare a current snapshot with the baseline and produce structured alert records."""
import hashlib
import json

SEVERITY_ORDER = {"info": 0, "medium": 1, "high": 2, "critical": 3}


def _ns_provider(ns_list):
    """Group nameservers by their registrable-ish parent (last two labels) to spot provider swaps."""
    return sorted({".".join(n.split(".")[-2:]) for n in ns_list if n})


def _alert(domain, kind, severity, before, after, message):
    rec = {"domain": domain, "kind": kind, "severity": severity, "before": before, "after": after,
           "message": message}
    key = json.dumps([domain, kind, before, after], sort_keys=True, default=str)
    rec["dedupe_key"] = hashlib.sha256(key.encode()).hexdigest()[:24]
    return rec


def compare(base, cur):
    """Return list of alerts. Fields whose current source failed are NOT compared (no false alarms)."""
    d = cur["domain"]
    alerts = []
    b_rdap, c_rdap = base.get("rdap") or {}, cur.get("rdap") or {}
    if b_rdap.get("status") == "ok" and c_rdap.get("status") == "ok":
        b_reg = (b_rdap.get("registrar_id") or b_rdap.get("registrar") or "").lower()
        c_reg = (c_rdap.get("registrar_id") or c_rdap.get("registrar") or "").lower()
        if b_reg and c_reg and b_reg != c_reg:
            alerts.append(_alert(d, "registrar_change", "critical",
                                 {"registrar": b_rdap.get("registrar"), "registrar_id": b_rdap.get("registrar_id")},
                                 {"registrar": c_rdap.get("registrar"), "registrar_id": c_rdap.get("registrar_id")},
                                 "Registrar changed. A registrar move can be the first step of a domain takeover."))
        b_ns, c_ns = b_rdap.get("nameservers") or [], c_rdap.get("nameservers") or []
        if b_ns and c_ns and b_ns != c_ns:
            sev = "critical" if _ns_provider(b_ns) != _ns_provider(c_ns) else "high"
            alerts.append(_alert(d, "rdap_nameserver_change", sev, b_ns, c_ns,
                                 "Registry nameserver list changed."))
        b_st, c_st = set(b_rdap.get("domain_status") or []), set(c_rdap.get("domain_status") or [])
        lost = sorted(s for s in b_st - c_st if "prohibited" in s.lower() or "lock" in s.lower())
        if lost:
            alerts.append(_alert(d, "registry_lock_removed", "high", sorted(b_st), sorted(c_st),
                                 "Registry lock status removed: %s." % ", ".join(lost)))
    elif b_rdap.get("status") == "ok" and c_rdap.get("status") == "not_found":
        alerts.append(_alert(d, "rdap_domain_missing", "critical", "registered", "not_found",
                             "The registry no longer has a registration record for this domain."))

    b_dns, c_dns = base.get("dns") or {}, cur.get("dns") or {}
    b_cov, c_cov = (base.get("coverage") or {}).get("dns", {}), (cur.get("coverage") or {}).get("dns", {})
    if c_cov.get("NS") in ("ok", "nxdomain") and b_cov.get("NS", "ok") in ("ok", "nxdomain"):
        b_ns, c_ns = b_dns.get("NS") or [], c_dns.get("NS") or []
        if b_ns and not c_ns:
            alerts.append(_alert(d, "dns_ns_missing", "high", b_ns, c_ns, "The domain's NS records disappeared."))
        elif b_ns and c_ns and b_ns != c_ns:
            sev = "critical" if _ns_provider(b_ns) != _ns_provider(c_ns) else "high"
            alerts.append(_alert(d, "dns_nameserver_change", sev, b_ns, c_ns, "DNS nameservers changed."))
    if c_cov.get("CNAME") in ("ok", "nxdomain"):
        b_cn, c_cn = b_dns.get("CNAME") or [], c_dns.get("CNAME") or []
        if b_cn != c_cn:
            alerts.append(_alert(d, "cname_change", "high", b_cn, c_cn,
                                 "CNAME target changed. A new CNAME can point the site at someone else's hosting."))
    if b_dns.get("A_status") in ("ok", None) and c_dns.get("A_status") == "nxdomain":
        alerts.append(_alert(d, "dns_nxdomain", "critical", b_dns.get("A_status"), "nxdomain",
                             "The domain stopped resolving (NXDOMAIN)."))
    elif c_cov.get("A") == "ok" and c_cov.get("AAAA") == "ok":
        b_a = set(b_dns.get("A") or []) | set(b_dns.get("AAAA") or [])
        c_a = set(c_dns.get("A") or []) | set(c_dns.get("AAAA") or [])
        if b_a and not c_a and not (c_dns.get("CNAME") or []):
            alerts.append(_alert(d, "dns_address_missing", "high", sorted(b_a), [], "Address records disappeared."))
        elif b_a and c_a and not (b_a & c_a):
            a = _alert(d, "dns_address_drift", "info", sorted(b_a), sorted(c_a),
                       "All address records changed (often normal CDN rotation; review with other signals).")
            # CDN answers rotate constantly: dedupe drift per domain + baseline, not per answer set.
            a["dedupe_key"] = hashlib.sha256(json.dumps([d, "dns_address_drift", sorted(b_a)]).encode()).hexdigest()[:24]
            alerts.append(a)

    b_tls, c_tls = base.get("tls") or {}, cur.get("tls") or {}
    if b_tls.get("status") == "ok" and c_tls.get("status") == "ok":
        if (b_tls.get("issuer_org"), b_tls.get("issuer_cn")) != (c_tls.get("issuer_org"), c_tls.get("issuer_cn")):
            alerts.append(_alert(d, "tls_issuer_change", "medium",
                                 {"issuer_org": b_tls.get("issuer_org"), "issuer_cn": b_tls.get("issuer_cn")},
                                 {"issuer_org": c_tls.get("issuer_org"), "issuer_cn": c_tls.get("issuer_cn")},
                                 "TLS certificate issuer changed (can be a normal CA rotation; review)."))
        b_san, c_san = set(b_tls.get("san") or []), set(c_tls.get("san") or [])
        if b_san != c_san:
            lost_self = d in b_san and d not in c_san and ("*." + ".".join(d.split(".")[1:])) not in c_san
            alerts.append(_alert(d, "tls_san_change", "high" if lost_self else "medium", sorted(b_san), sorted(c_san),
                                 "TLS certificate names (SAN) changed." + (" The host name is no longer covered." if lost_self else "")))
    elif b_tls.get("status") == "ok" and c_tls.get("status") == "cert_invalid":
        alerts.append(_alert(d, "tls_cert_invalid", "high", "ok", c_tls.get("error"),
                             "The TLS certificate no longer validates."))
    return alerts

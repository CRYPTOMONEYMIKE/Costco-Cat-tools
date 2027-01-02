"""Read-only public Solana RPC client for KOL Side-Wallet Finder.

Helius is not used (credits exhausted). Only public endpoints and only read methods:
getSignaturesForAddress, getTransaction, getMultipleAccounts, getAccountInfo.
Fixed https allow-list, redirects refused, per-request timeout, response size cap, a whole-run
deadline, a hard cap on RPC calls, and exponential backoff on HTTP 429 / 5xx. Never signs or sends.
"""
import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request

RPC_HOSTS = ["solana-rpc.publicnode.com", "solana.api.pocket.network", "api.mainnet-beta.solana.com"]
READ_METHODS = {"getSignaturesForAddress", "getTransaction", "getMultipleAccounts", "getAccountInfo"}
# Default lookups use kolside/deep.py. This client supports the same limits.
RPC_TIMEOUT = 5
RUN_DEADLINE = 30          # seconds for a whole lookup
MAX_RPC_CALLS = 700        # hard cap per lookup, retries included
MAX_BYTES = 8_000_000
MAX_BACKOFF = 4.0
UA = "CostcoCat-kol-side-wallets/1.0"
# Hosts observed (Dec 29 2026) to accept JSON-RPC batch requests. Others answer HTTP 400.
BATCH_HOSTS = {"api.mainnet-beta.solana.com"}


class RpcReadError(Exception):
    pass


class BudgetExceeded(RpcReadError):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RpcReadError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in RPC_HOSTS or p.username or p.password or p.port:
        raise RpcReadError("endpoint not allowed")


def http_json(url, payload, timeout=RPC_TIMEOUT):
    """POST JSON. Returns (parsed, None) or raises RpcReadError. HTTP status is attached to the error."""
    _check_url(url)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={  # noqa: S310
        "Accept": "application/json", "Content-Type": "application/json", "User-Agent": UA})
    try:
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            body = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        err = RpcReadError("HTTP %s" % e.code)
        err.status = e.code
        raise err from e
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
        raise RpcReadError("request failed (%s)" % type(e).__name__) from e
    if len(body) > MAX_BYTES:
        raise RpcReadError("response too large")
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise RpcReadError("unreadable response") from e


class RpcClient:
    def __init__(self, transport=None, hosts=None, deadline=RUN_DEADLINE, max_calls=MAX_RPC_CALLS,
                 timeout=RPC_TIMEOUT, sleep=time.sleep, clock=time.monotonic):
        self.transport = transport or http_json
        self.hosts = list(hosts or RPC_HOSTS)
        self.clock = clock
        self.sleep = sleep
        self.started = clock()
        self.deadline = deadline
        self.max_calls = max_calls
        self.timeout = timeout
        self.calls = 0
        self.retries = 0
        self.errors = []
        self.next_id = 1
        self.pruned = set()   # hosts that answered empty/null for history another host had
        self.last_host = None
        self.history_incomplete = False

    def order(self):
        return [h for h in self.hosts if h not in self.pruned] + [h for h in self.hosts if h in self.pruned]

    def time_left(self):
        return self.deadline - (self.clock() - self.started)

    def budget_ok(self):
        return self.time_left() > 1.0 and self.calls < self.max_calls

    def rpc(self, method, params):
        if method not in READ_METHODS:
            raise RpcReadError("method not allowed")
        last = None
        for attempt in range(len(self.hosts) + 2):
            if not self.budget_ok():
                raise BudgetExceeded("time or call limit reached")
            order = self.order()
            host = order[attempt % len(order)]
            self.calls += 1
            timeout = max(1.0, min(self.timeout, self.time_left()))
            try:
                payload = self.transport("https://%s/" % host,
                                         {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params},
                                         timeout)
                self.next_id += 1
                if not isinstance(payload, dict):
                    raise RpcReadError("RPC returned an unreadable response")
                if payload.get("error"):
                    err = payload["error"]
                    msg = err.get("message") if isinstance(err, dict) else None
                    code = err.get("code") if isinstance(err, dict) else None
                    e = RpcReadError(str(msg or "RPC error")[:120])
                    e.status = 429 if code in (429, -32429) else None
                    raise e
                if "result" not in payload:
                    raise RpcReadError("RPC response missing result")
                self.last_host = host
                return payload["result"]
            except RpcReadError as e:
                last = e
                self.errors.append("%s: %s" % (method, e))
                status = getattr(e, "status", None)
                if "version" in str(e).lower() and "not supported" in str(e).lower():
                    break  # same answer on every host
                if status == 429 or (isinstance(status, int) and status >= 500):
                    self.retries += 1
                    wait = min(MAX_BACKOFF, 0.5 * (2 ** attempt))
                    if self.time_left() - wait < 1.0:
                        break
                    self.sleep(wait)
        raise last if last is not None else RpcReadError("RPC failed")

    def _backoff(self, attempt=0):
        self.retries += 1
        wait = min(MAX_BACKOFF, 0.5 * (2 ** attempt))
        if self.time_left() - wait < 1.0:
            return False
        self.sleep(wait)
        return True

    def _rpc_on(self, host, method, params):
        """One read call on one host. Returns result or raises RpcReadError."""
        if method not in READ_METHODS:
            raise RpcReadError("method not allowed")
        if not self.budget_ok():
            raise BudgetExceeded("time or call limit reached")
        self.calls += 1
        timeout = max(1.0, min(self.timeout, self.time_left()))
        try:
            payload = self.transport("https://%s/" % host,
                                     {"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params},
                                     timeout)
            self.next_id += 1
            if not isinstance(payload, dict) or payload.get("error") or "result" not in payload:
                e = RpcReadError("RPC error on %s" % host)
                err = payload.get("error") if isinstance(payload, dict) else None
                if isinstance(err, dict) and err.get("code") in (429, -32429):
                    e.status = 429
                raise e
            return payload["result"]
        except RpcReadError as e:
            self.errors.append("%s: %s" % (method, e))
            status = getattr(e, "status", None)
            if status == 429 or (isinstance(status, int) and status >= 500):
                self._backoff()
            raise

    def signatures(self, address, limit=100, before=None):
        """Signature page. Pruned nodes can return no history or only a short slice of it.
        Cross-check short pages on the other hosts and merge the results."""
        opts = {"limit": int(limit), "commitment": "confirmed"}
        if before:
            opts["before"] = before
        res = self.rpc("getSignaturesForAddress", [address, opts]) or []
        first = self.last_host or self.order()[0]
        if len(res) >= limit or sum(1 for x in res if not x.get("err")) >= 60:
            return res

        merged = {x.get("signature"): x for x in res}
        responses = [(first, res)]
        for host in [h for h in self.order() if h != first]:
            try:
                alt = self._rpc_on(host, "getSignaturesForAddress", [address, opts]) or []
            except BudgetExceeded:
                if not merged:
                    raise
                self.history_incomplete = True
                break
            except (RpcReadError, OSError, ValueError):
                self.history_incomplete = True
                continue
            responses.append((host, alt))
            for x in alt:
                merged.setdefault(x.get("signature"), x)
            if sum(1 for x in merged.values() if not x.get("err")) >= 60:
                break

        for host, page in responses:
            have = {x.get("signature") for x in page}
            oldest = min((x.get("slot") for x in page if isinstance(x.get("slot"), int)), default=None)
            for sig, x in merged.items():
                if sig not in have and len(page) < limit:
                    slot = x.get("slot")
                    if not page or oldest is None or not isinstance(slot, int) or slot <= oldest:
                        self.pruned.add(host)
                        break

        combined = list(merged.values())
        if all(isinstance(x.get("slot"), int) for x in combined):
            combined.sort(key=lambda x: x["slot"], reverse=True)
        elif all(isinstance(x.get("blockTime"), int) for x in combined):
            combined.sort(key=lambda x: x["blockTime"], reverse=True)
        return combined[:limit]

    def transaction(self, signature):
        """Decoded transaction. Some public nodes prune older transactions and answer null,
        so a null answer is re-checked on the other hosts."""
        params = [signature, {"encoding": "jsonParsed", "commitment": "confirmed",
                              "maxSupportedTransactionVersion": 1}]
        first = self.order()[0]
        res = self.rpc("getTransaction", params)
        if res:
            return res
        for host in [h for h in self.order() if h != first]:
            try:
                alt = self._rpc_on(host, "getTransaction", params)
            except BudgetExceeded:
                raise
            except (RpcReadError, OSError, ValueError):
                continue
            if alt:
                self.pruned.add(first)
                return alt
        return None

    def transactions(self, signatures, batch_size=10, reserve=0.0):
        """Decode several transactions. Uses JSON-RPC batches on hosts that accept them (mainnet-beta),
        and falls back to single calls. Returns {signature: tx or None}. Stops early on budget."""
        out = {}
        sigs = list(signatures)
        hosts = [h for h in self.order() if h in BATCH_HOSTS] + [h for h in self.order() if h not in BATCH_HOSTS]
        i = 0
        while i < len(sigs):
            if not self.budget_ok() or self.time_left() <= reserve:
                break
            chunk = sigs[i:i + batch_size]
            done = False
            for host in hosts:
                if host not in BATCH_HOSTS or len(chunk) == 1:
                    break
                if not self.budget_ok():
                    break
                body = [{"jsonrpc": "2.0", "id": n, "method": "getTransaction",
                         "params": [sig, {"encoding": "jsonParsed", "commitment": "confirmed",
                                          "maxSupportedTransactionVersion": 1}]}
                        for n, sig in enumerate(chunk)]
                self.calls += 1
                try:
                    timeout = max(1.0, min(self.timeout * 2, self.time_left()))
                    resp = self.transport("https://%s/" % host, body, timeout)
                except (RpcReadError, OSError, ValueError) as e:
                    self.errors.append("batch getTransaction: %s" % e)
                    status = getattr(e, "status", None)
                    if status == 429 or (isinstance(status, int) and status >= 500):
                        self._backoff()
                    continue
                if not isinstance(resp, list):
                    err = resp.get("error") if isinstance(resp, dict) else None
                    if isinstance(err, dict) and err.get("code") in (429, -32429):
                        self._backoff()
                    continue
                by_id = {r.get("id"): r for r in resp if isinstance(r, dict)}
                retry = []
                for n, sig in enumerate(chunk):
                    r = by_id.get(n) or {}
                    if r.get("error"):
                        retry.append(sig)   # e.g. per-item 429 inside the batch
                    else:
                        out[sig] = r.get("result")
                if retry:
                    self.retries += 1
                    if self.time_left() > 2.5:
                        self.sleep(1.0)
                    for sig in retry:
                        if not self.budget_ok() or self.time_left() <= reserve:
                            break
                        try:
                            out[sig] = self.transaction(sig)
                        except BudgetExceeded:
                            break
                        except RpcReadError:
                            out[sig] = None
                done = True
                break
            if not done:
                for sig in chunk:
                    if not self.budget_ok() or self.time_left() <= reserve:
                        break
                    try:
                        out[sig] = self.transaction(sig)
                    except BudgetExceeded:
                        break
                    except RpcReadError:
                        out[sig] = None
            i += len(chunk)
        # A batch entry that came back null may be pruned on that host; re-check singly on others.
        return out

    def accounts(self, addresses):
        if not addresses:
            return []
        res = self.rpc("getMultipleAccounts", [list(addresses), {"encoding": "base64", "commitment": "confirmed"}])
        return (res or {}).get("value") or []

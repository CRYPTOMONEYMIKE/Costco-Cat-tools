"""Read-only network client for Stake Check (port of stake-check web v3 src/lib/rpc.ts and price.ts).

Solana RPC read methods only: getAccountInfo, getEpochInfo, getVoteAccounts, and getProgramAccounts (used only to list
the native stake accounts of a pasted PUBLIC wallet). CoinGecko simple price for SOL/USD.
https only, fixed host allow-list, redirects refused, per-request timeout, total deadline, response size cap. No keys.

Web v3 fixes kept: per-endpoint RPC timeout falls through to the backup RPC (v1 fix 3); CoinGecko has a 3.5 s timeout
and silently returns None (v1 fix 2).
Wallet listing: publicnode refuses getProgramAccounts without a token and pocket excludes the Stake program, so the
wallet lookup uses the endpoints that allow it (mainnet-beta first). If none answer, the wallet result says the stake
list could not be loaded instead of claiming the wallet has no stake.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

PUBLICNODE_RPC = "solana-rpc.publicnode.com"
POCKET_RPC = "solana.api.pocket.network"
MAINNET_RPC = "api.mainnet-beta.solana.com"
RPC_ENDPOINTS = [PUBLICNODE_RPC, POCKET_RPC, MAINNET_RPC]
GPA_ENDPOINTS = [MAINNET_RPC, POCKET_RPC, PUBLICNODE_RPC]
COINGECKO_HOST = "api.coingecko.com"
COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd"
ALLOWED_HOSTS = set(RPC_ENDPOINTS) | {COINGECKO_HOST}
TIMEOUT = 8
GPA_TIMEOUT = 15
PRICE_TIMEOUT = 3.5
TOTAL_DEADLINE = 25
MAX_BYTES = 8_000_000
UA = "CostcoCat-stake-check/1.0"
READ_METHODS = {"getAccountInfo", "getEpochInfo", "getVoteAccounts", "getProgramAccounts"}
STAKE_PROGRAM_ID = "Stake11111111111111111111111111111111111111"


class NetworkUnavailableError(Exception):
    pass


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise NetworkUnavailableError("redirect refused")


_opener = urllib.request.build_opener(_NoRedirect)


def _check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or p.hostname not in ALLOWED_HOSTS or p.username or p.password or p.port:
        raise NetworkUnavailableError("endpoint not allowed")


def _read_limited(r, started):
    chunks, size = [], 0
    reader = getattr(r, "read1", r.read)
    while True:
        if time.monotonic() - started > TOTAL_DEADLINE:
            raise NetworkUnavailableError("response too slow")
        part = reader(65536)
        if not part:
            break
        size += len(part)
        if size > MAX_BYTES:
            raise NetworkUnavailableError("response too large")
        chunks.append(part)
    return b"".join(chunks)


def http_json(url, payload=None, timeout=TIMEOUT):
    _check_url(url)
    headers = {"Accept": "application/json", "User-Agent": UA}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method="POST" if data is not None else "GET",  # noqa: S310
                                 headers=headers)
    try:
        started = time.monotonic()
        with _opener.open(req, timeout=timeout) as r:  # nosec B310 - https + allow-listed host checked above
            body = _read_limited(r, started)
    except urllib.error.HTTPError as e:
        raise NetworkUnavailableError("HTTP %s" % e.code) from e
    except NetworkUnavailableError:
        raise
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise NetworkUnavailableError("request failed (%s)" % type(e).__name__) from e
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise NetworkUnavailableError("unreadable response") from e


class StakeClient:
    def __init__(self, fetch=None, endpoints=None, gpa_endpoints=None, timeout=TIMEOUT):
        self.fetch = fetch or http_json
        self.endpoints = list(endpoints or RPC_ENDPOINTS)
        self.gpa_endpoints = list(gpa_endpoints or GPA_ENDPOINTS)
        self.timeout = timeout
        self.calls = []   # (method, host) for tests; only validated public addresses reach here

    def rpc(self, method, params, endpoints=None, timeout=None):
        if method not in READ_METHODS:
            raise NetworkUnavailableError("method not allowed")
        last = None
        for host in (endpoints or self.endpoints):
            self.calls.append((method, host))
            try:
                payload = self.fetch("https://" + host, {"jsonrpc": "2.0", "id": 1, "method": method,
                                                          "params": params}, timeout or self.timeout)
            except NetworkUnavailableError as e:
                last = e
                continue
            except (OSError, ValueError) as e:
                last = NetworkUnavailableError(type(e).__name__)
                continue
            if not isinstance(payload, dict):
                last = NetworkUnavailableError("RPC payload malformed")
                continue
            if "error" in payload:
                # e.g. "Indexed requests require a personal token": try the next endpoint.
                last = NetworkUnavailableError("RPC error")
                continue
            if "result" not in payload:
                last = NetworkUnavailableError("RPC payload malformed")
                continue
            return payload["result"]
        raise last if last is not None else NetworkUnavailableError()

    def get_account(self, address):
        result = self.rpc("getAccountInfo", [address, {"encoding": "jsonParsed", "commitment": "finalized"}])
        if not isinstance(result, dict) or "value" not in result:
            raise NetworkUnavailableError("RPC account response malformed")
        value = result["value"]
        if value is not None and not isinstance(value, dict):
            raise NetworkUnavailableError("RPC account response malformed")
        return value

    def get_epoch(self):
        result = self.rpc("getEpochInfo", [{"commitment": "finalized"}])
        if not isinstance(result, dict) or not isinstance(result.get("epoch"), int):
            raise NetworkUnavailableError("RPC epoch response malformed")
        return result["epoch"]

    def get_vote_accounts(self, vote_pubkey=None):
        opts = {"commitment": "finalized"}
        if vote_pubkey:
            opts["votePubkey"] = vote_pubkey
        result = self.rpc("getVoteAccounts", [opts])
        if not isinstance(result, dict) or not isinstance(result.get("current"), list) \
                or not isinstance(result.get("delinquent"), list):
            raise NetworkUnavailableError("RPC vote accounts malformed")
        return result

    def get_wallet_stake_accounts(self, wallet):
        """Native stake accounts where the wallet is the stake authority (offset 12) or withdraw authority (offset 44).
        Returns a list of {"pubkey", "account"} deduplicated, or raises NetworkUnavailableError."""
        found = {}
        for offset in (12, 44):
            result = self.rpc("getProgramAccounts", [STAKE_PROGRAM_ID, {
                "encoding": "jsonParsed", "commitment": "finalized",
                "filters": [{"memcmp": {"offset": offset, "bytes": wallet}}]}],
                endpoints=self.gpa_endpoints, timeout=GPA_TIMEOUT)
            if not isinstance(result, list):
                raise NetworkUnavailableError("RPC program accounts malformed")
            for row in result:
                if isinstance(row, dict) and isinstance(row.get("pubkey"), str) and isinstance(row.get("account"), dict):
                    found.setdefault(row["pubkey"], row["account"])
        return [{"pubkey": k, "account": v} for k, v in found.items()]

    def get_sol_usd(self):
        self.calls.append(("price", COINGECKO_HOST))
        try:
            payload = self.fetch(COINGECKO_URL, None, PRICE_TIMEOUT)
        except (NetworkUnavailableError, OSError, ValueError):
            return None
        if not isinstance(payload, dict) or not isinstance(payload.get("solana"), dict):
            return None
        usd = payload["solana"].get("usd")
        if isinstance(usd, (int, float)) and not isinstance(usd, bool) and usd == usd and usd > 0:
            return float(usd)
        return None

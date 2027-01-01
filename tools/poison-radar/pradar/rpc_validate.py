"""Port of lib/rpcValidate.ts and lib/rateLimit.ts (Poison Radar web app)."""
import math
import time

from .addresses import is_solana_address
from .base58 import decode_base58, is_base58

ALLOWED_RPC_METHODS = ("getSignaturesForAddress", "getTransaction")


def is_allowed_method(method):
    return method in ALLOWED_RPC_METHODS


def _is_signature(value):
    if not isinstance(value, str):
        return False
    if len(value) < 64 or len(value) > 90:
        return False
    if not is_base58(value):
        return False
    decoded = decode_base58(value)
    return decoded is not None and len(decoded) == 64


def _is_object(v):
    return isinstance(v, (dict, list))


def validate_rpc_call(call):
    if call is None or not isinstance(call, (dict, list)):
        return "Invalid JSON-RPC payload"
    jr = call.get("jsonrpc") if isinstance(call, dict) else None
    if jr and jr != "2.0":
        return "Only JSON-RPC 2.0 is allowed"
    method = call.get("method") if isinstance(call, dict) else None
    if not isinstance(method, str) or not is_allowed_method(method):
        return "Method is not on the read-only whitelist"
    params = call.get("params") if isinstance(call, dict) else None
    params = params if isinstance(params, list) else []

    if method == "getSignaturesForAddress":
        address = params[0] if params else None
        if not isinstance(address, str) or not is_solana_address(address):
            return "getSignaturesForAddress requires a valid public Solana address"
        if len(params) > 1:
            opts = params[1]
            if not opts or not _is_object(opts) or isinstance(opts, list):
                return "Invalid getSignaturesForAddress options"
            if isinstance(opts, dict) and "limit" in opts:
                limit = opts["limit"]
                if not isinstance(limit, (int, float)) or isinstance(limit, bool) or not math.isfinite(limit) \
                        or not float(limit).is_integer() or limit < 1 or limit > 40:
                    return "Signature limit must be an integer from 1 to 40"
        return None

    signature = params[0] if params else None
    if not _is_signature(signature):
        return "getTransaction requires a valid transaction signature"
    if len(params) > 1:
        opts = params[1]
        if not opts or not _is_object(opts) or isinstance(opts, list):
            return "Invalid getTransaction options"
        if isinstance(opts, dict):
            if "encoding" in opts and opts["encoding"] != "jsonParsed":
                return "Only jsonParsed encoding is allowed"
            if "maxSupportedTransactionVersion" in opts and opts["maxSupportedTransactionVersion"] not in (0, 1):
                return "maxSupportedTransactionVersion must be 0 or 1"
            if "maxSupportedTransactionVersion" in opts and isinstance(opts["maxSupportedTransactionVersion"], bool):
                return "maxSupportedTransactionVersion must be 0 or 1"
    return None


def validate_rpc_body(body):
    if isinstance(body, list):
        if len(body) == 0 or len(body) > 20:
            return {"ok": False, "error": "Batch size must be between 1 and 20"}
        for item in body:
            error = validate_rpc_call(item)
            if error:
                return {"ok": False, "error": error}
        return {"ok": True, "calls": body, "batch": True}
    error = validate_rpc_call(body)
    if error:
        return {"ok": False, "error": error}
    return {"ok": True, "calls": [body], "batch": False}


_BUCKETS = {}


def rate_limit(key, limit=40, window_ms=60_000, now=None):
    if now is None:
        now = time.time() * 1000
    current = _BUCKETS.get(key)
    if current is None or current["resetAt"] <= now:
        _BUCKETS[key] = {"count": 1, "resetAt": now + window_ms}
        return {"allowed": True, "remaining": limit - 1, "retryAfterSec": math.ceil(window_ms / 1000)}
    if current["count"] >= limit:
        return {"allowed": False, "remaining": 0,
                "retryAfterSec": max(1, math.ceil((current["resetAt"] - now) / 1000))}
    current["count"] += 1
    return {"allowed": True, "remaining": limit - current["count"],
            "retryAfterSec": max(1, math.ceil((current["resetAt"] - now) / 1000))}


def reset_rate_limit_for_tests():
    _BUCKETS.clear()

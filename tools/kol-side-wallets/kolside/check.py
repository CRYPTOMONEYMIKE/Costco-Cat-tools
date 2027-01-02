"""Resolve the input and run the side-wallet lookup."""
import threading

from . import deep, labels, registry
from .analyze import find_links
from .inputs import SECRET_STOP_MESSAGE, parse_input
from .net import RpcReadError


def _new_client():
    return deep.DeepRPC()


def run(text, client=None, reg=None, **limits):
    p = parse_input(text)
    if p["kind"] == "secret":
        return {"ok": False, "kind": "secret", "message": SECRET_STOP_MESSAGE}
    if p["kind"] == "empty":
        return {"ok": False, "kind": "empty"}
    if p["kind"] == "invalid":
        return {"ok": False, "kind": "invalid",
                "message": "That is not a caller handle or a Solana wallet. Try a handle like gake, or a public wallet address."}
    reg = reg if reg is not None else registry.load_registry()
    known = registry.known_wallets(reg)
    targets = []
    if p["kind"] == "handle":
        hits = registry.find_by_handle(reg, p["value"])
        if not hits:
            return {"ok": False, "kind": "unknown_handle", "handle": p["value"],
                    "message": "No recorded wallet for %s in our caller wallet list (%d wallets). "
                               "If you know the public wallet, paste that instead." % (p["value"], len(known))}
        for e in hits:
            targets.append((e["wallet"], e))
    else:
        targets.append((p["value"], registry.find_by_wallet(reg, p["value"])))

    show_spam = bool(limits.pop("show_spam", False))
    cache_dir = limits.pop("cache_dir", None)
    use_cache = bool(limits.pop("use_cache", True))

    if client is None:
        client = _new_client()
    if not isinstance(client, deep.DeepRPC):
        # Custom clients that implement the original scanner interface.
        return _legacy(p, targets, client, known, limits)

    cache = deep.Cache(cache_dir, enabled=use_cache)
    exchanges = labels.load_exchanges()
    lock = threading.Lock()
    slots = []
    for wallet, entry in targets[:3]:
        slots.append({"wallet": wallet, "entry": entry,
                      "progress": deep.Progress(wallet, exchanges, known, show_spam)})
    state = {"error": None}

    def worker():
        try:
            for slot in slots:
                if client.cancelled.is_set():
                    break
                try:
                    found = deep.find_links(slot["wallet"], client, cache=cache, exchanges=exchanges,
                                            known=known, show_spam=show_spam, progress=slot["progress"], **limits)
                    result = {"wallet": slot["wallet"], "entry": slot["entry"], "leads": found["leads"],
                              "hidden_unsolicited": found["hidden_unsolicited"], "stats": found["stats"]}
                except RpcReadError as e:
                    result = {"wallet": slot["wallet"], "entry": slot["entry"],
                              "error": "Couldn't read this wallet right now (%s). Try again later." % e}
                with lock:
                    slot["result"] = result
        except Exception as e:  # propagate unexpected worker errors to the caller
            state["error"] = e

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(max(0.0, client.deadline - (deep.time.monotonic() - client.started)))
    timed_out = thread.is_alive()
    if timed_out:
        client.cancelled.set()
        for slot in slots:
            prog = slot["progress"]
            if prog.lock.acquire(timeout=0.1):
                try:
                    pending = [s for s in prog.pending if s["signature"] not in prog.entries]
                    cache.save(slot["wallet"], dict(prog.entries), pending=pending, window=prog.window)
                finally:
                    prog.lock.release()
    if state["error"] is not None:
        raise state["error"]

    results = []
    with lock:
        for slot in slots:
            if "result" in slot:
                results.append(slot["result"])
            else:
                found = slot["progress"].result(client, timeout=True)
                if found["stats"]["transactions_read"] or found["stats"]["signatures_seen"]:
                    results.append({"wallet": slot["wallet"], "entry": slot["entry"], "leads": found["leads"],
                                    "hidden_unsolicited": found["hidden_unsolicited"], "stats": found["stats"]})
                else:
                    results.append({"wallet": slot["wallet"], "entry": slot["entry"],
                                    "error": "Couldn't read this wallet right now (time limit reached). Try again later."})
    return {"ok": True, "kind": p["kind"], "query": p["value"], "results": results,
            "registry_size": len(known)}


def _legacy(p, targets, client, known, limits):
    results = []
    for wallet, entry in targets[:3]:
        try:
            found = find_links(wallet, client, known=known, **limits)
        except RpcReadError as e:
            results.append({"wallet": wallet, "entry": entry,
                            "error": "Couldn't read this wallet right now (%s). Try again later." % e})
            continue
        results.append({"wallet": wallet, "entry": entry, "leads": found["leads"], "stats": found["stats"]})
    return {"ok": True, "kind": p["kind"], "query": p["value"], "results": results,
            "registry_size": len(known)}

"""Run Sign Decoder end to end: classify input, decode offline, look up / simulate read-only when useful."""
from . import net
from .analyze import (account_keys_from_rpc, analyze_raw_bytes, analyze_rpc_transaction,
                      inner_instructions_from_simulation)
from .inputs import classify_user_input
from .risk import VERDICT_TITLES, analyze_risk
from .scenarios import load_scenario
from . import render as R

_RANK = {"standard": 0, "caution": 1, "stop": 2}


def _err_text(err):
    if err is None:
        return ""
    if isinstance(err, str):
        return err
    if isinstance(err, dict):
        if "InstructionError" in err:
            ie = err["InstructionError"]
            if isinstance(ie, list) and len(ie) == 2:
                return "instruction %s failed: %s" % (int(ie[0]) + 1 if isinstance(ie[0], int) else ie[0], ie[1])
        return ", ".join("%s: %s" % (k, v) for k, v in err.items())
    return str(err)


def run(rest, transport=None, simulate=True):
    """Return {"status": ..., "text": ..., "analysis": ...}. Never raises for bad input."""
    c = classify_user_input(rest)
    t = c["type"]
    if t == "empty":
        return {"status": "usage", "text": R.usage()}
    if t == "demo-list":
        return {"status": "usage", "text": R.demo_list()}
    if t == "secret":
        return {"status": "blocked", "text": R.blocked(c["warning"])}
    if t == "error":
        return {"status": "error", "text": R.error(c["message"])}
    if t == "scenario":
        loaded = load_scenario(c["id"])
        a = loaded["analysis"]
        return {"status": "ok", "text": R.render_analysis(a), "analysis": a}

    if t == "raw":
        a = analyze_raw_bytes(c["bytes"], {"source": "raw"})
        simulation = None
        notes = []
        if simulate:
            try:
                sim = net.simulate_raw_transaction(a["rawBase64"], transport)
                simulation = {"ok": sim["ok"], "errText": _err_text(sim["err"]), "unitsConsumed": sim["unitsConsumed"]}
                inner_groups = sim.get("innerInstructions")
                if inner_groups:
                    accounts = a["accounts"]
                    inner = inner_instructions_from_simulation({"innerInstructions": inner_groups}, accounts)
                    if inner:
                        combined = list(a["instructions"]) + inner
                        risk = analyze_risk(combined, a["v1Config"])
                        known = {f["id"] for f in a["flags"]}
                        hidden = [f for f in risk["flags"] if f["id"] not in known]
                        if hidden and _RANK[risk["verdict"]] > _RANK[a["verdict"]]:
                            a = dict(a)
                            a["instructions"] = combined
                            a["flags"] = risk["flags"]
                            a["verdict"] = risk["verdict"]
                            a["verdictTitle"] = VERDICT_TITLES[risk["verdict"]]
                            a["kidSummary"] = risk["kidSummary"]
                            a["technicalSummary"] = risk["technicalSummary"]
                            simulation["hiddenFlags"] = hidden
                        elif inner:
                            a = dict(a)
                            a["instructions"] = combined
            except net.LookupError_ as e:
                notes.append("Live simulation was skipped because %s. The offline decode above still applies." %
                             net.friendly_error(e))
            except Exception:
                notes.append("Live simulation was skipped. The offline decode above still applies.")
        return {"status": "ok", "text": R.render_analysis(a, simulation, notes), "analysis": a}

    if t == "signature":
        try:
            result = net.fetch_transaction(c["signature"], transport)
        except net.LookupError_ as e:
            return {"status": "lookup-error",
                    "text": R.error("Could not look up that transaction because %s. Please try again shortly." %
                                    net.friendly_error(e))}
        except Exception:
            return {"status": "lookup-error",
                    "text": R.error("Could not look up that transaction right now. Please try again shortly.")}
        if not isinstance(result, dict) or not isinstance(result.get("transaction"), dict):
            return {"status": "not-found",
                    "text": R.error("That transaction signature was not found. It may be too old for the public "
                                    "lookup, not confirmed yet, or mistyped.")}
        try:
            a = analyze_rpc_transaction(c["signature"], result)
        except Exception:
            return {"status": "error", "text": R.error("That transaction was found but could not be decoded.")}
        notes = []
        if a.get("success") is False:
            notes.append("This transaction failed on-chain, so its balance changes may only show the fee.")
        return {"status": "ok", "text": R.render_analysis(a, None, notes), "analysis": a}

    return {"status": "error", "text": R.error("Could not read that input.")}


__all__ = ["run", "account_keys_from_rpc"]

"""Program analysis (port of program-guard web v2 src/lib/analyze.ts).

Verdicts: immutable, upgradeable-program, upgradeable-wallet, not-program, not-found, rpc-unavailable,
invalid-input, secret-blocked. A failed RPC check is NEVER reported as Immutable.
"""
from .classify import (classify_authority_account, classify_loader, describe_non_program,
                       extract_program_data_address, extract_program_data_header, is_non_upgradeable_loader)
from .guard import inspect_program_input
from .rpc import RpcUnavailableError


def rpc_failure(program_id, detail=None):
    return {"ok": False, "verdict": "rpc-unavailable", "title": "Couldn't Check (RPC Unavailable)",
            "kidSummary": ("The public Solana servers did not answer in time, so this tool cannot say whether the "
                           "program is frozen or upgradeable. Try again in a minute. A failed check is never "
                           "treated as Immutable."),
            "programId": program_id,
            "notes": [detail] if detail else ["All public RPC endpoints failed or timed out."]}


def _base(program_id, label, **kw):
    res = {"ok": True, "programId": program_id, "programLabel": label, "executable": None, "bpfLoader": None,
           "loaderKind": None, "programData": None, "upgradeAuthority": None, "authority": None,
           "lastUpgradedSlot": None, "lastUpgradedUnix": None, "notes": []}
    res.update(kw)
    return res


def analyze_program(raw_input, rpc):
    g = inspect_program_input(raw_input)
    if not g["ok"]:
        if g["refused_private"]:
            return {"ok": False, "verdict": "secret-blocked", "title": "Secret blocked",
                    "kidSummary": g["reason"], "programId": None, "notes": ["No network request was made."],
                    "refused_private": True}
        return {"ok": False, "verdict": "invalid-input", "title": "That is not a Program ID",
                "kidSummary": g["reason"], "programId": None, "usage": g.get("usage", False),
                "notes": ["Base58 validation failed, so no RPC call was made."]}

    program_id = g["program_id"]
    label = g.get("label")
    try:
        acct = rpc.get_account_info(program_id)
        if acct is None:
            return _base(program_id, label, verdict="not-found", title="No account found",
                         kidSummary=("Nothing is stored at this address on Solana mainnet. Double-check the "
                                     "Program ID. An unused address is not a frozen program."),
                         notes=["getAccountInfo returned null."])

        if not acct.get("executable"):
            return _base(program_id, label, verdict="not-program", title="Not a Solana program",
                         kidSummary=describe_non_program(acct), executable=False, bpfLoader=acct.get("owner"),
                         loaderKind=classify_loader(acct.get("owner")),
                         notes=["The account exists, but executable is false."])

        loader_kind = classify_loader(acct.get("owner"))
        if is_non_upgradeable_loader(loader_kind) or loader_kind == "other":
            frozen = is_non_upgradeable_loader(loader_kind)
            return _base(program_id, label,
                         verdict="immutable" if frozen else "not-program",
                         title="Immutable (Frozen Forever)" if frozen else "Not a standard upgradeable program",
                         kidSummary=("This program is locked by a non-upgradeable loader. Nobody can swap in new "
                                     "code later. The rules you see now are the rules that stay.") if frozen else
                         ("This account is executable, but it is not owned by the usual Solana program loaders. "
                          "Treat the result carefully and check the owner program in the details below."),
                         executable=True, bpfLoader=acct.get("owner"), loaderKind=loader_kind,
                         notes=["Owner is a non-upgradeable loader, so there is no upgrade authority."] if frozen
                         else ["Unexpected executable owner: %s" % acct.get("owner")])

        pd_addr = extract_program_data_address(acct)
        if not pd_addr:
            return rpc_failure(program_id, "The program account did not include a programData address.")
        pd_acct = rpc.get_account_info(pd_addr, {"offset": 0, "length": 45})
        if pd_acct is None:
            return rpc_failure(program_id, "The programData account could not be loaded.")
        header = extract_program_data_header(pd_acct)
        if not header:
            return rpc_failure(program_id, "The programData account could not be parsed.")
        last_unix = rpc.get_block_time(header["slot"])

        if header["authority"] is None:
            return _base(program_id, label, verdict="immutable", title="Immutable (Frozen Forever)",
                         kidSummary=("The upgrade authority was removed. Nobody can rewrite this program later, "
                                     "not a developer, not a company, not a wallet. The code is frozen forever."),
                         executable=True, bpfLoader=acct.get("owner"), loaderKind=loader_kind,
                         programData=pd_addr, lastUpgradedSlot=header["slot"], lastUpgradedUnix=last_unix,
                         notes=["programData.authority is null."])

        auth_acct = rpc.get_account_info(header["authority"])
        authority = classify_authority_account(header["authority"], auth_acct)
        wallet_admin = authority["kind"] == "single-wallet"
        if wallet_admin:
            note = "Admin is an on-curve address owned by the System Program, or an unfunded on-curve address."
        elif authority["kind"] == "off-curve-pda":
            note = "Admin is an off-curve PDA with no private key."
        else:
            note = "Admin account is owned by another on-chain program."
        return _base(program_id, label,
                     verdict="upgradeable-wallet" if wallet_admin else "upgradeable-program",
                     title=("Upgradeable (Single Wallet Admin, Caution)" if wallet_admin
                            else "Upgradeable (Program-Controlled Admin)"),
                     kidSummary=("This program can still be changed, and one wallet holds the admin key. That "
                                 "wallet could rewrite the app tomorrow. Only use it if you trust that key holder "
                                 "and you understand the risk.") if wallet_admin else authority["summary"],
                     executable=True, bpfLoader=acct.get("owner"), loaderKind=loader_kind,
                     programData=pd_addr, upgradeAuthority=header["authority"], authority=authority,
                     lastUpgradedSlot=header["slot"], lastUpgradedUnix=last_unix,
                     notes=["The program is still upgradeable.", note])
    except RpcUnavailableError as e:
        return rpc_failure(program_id, str(e)[:120] or "RPC unavailable")

"""Loader, ProgramData and upgrade-authority classification (port of program-guard web v2 src/lib/classify.ts).

Includes the Kepler #2 v1 BLOCKER fix: when the authority account is missing or owned by the System Program,
the Ed25519 curve check decides between an off-curve PDA (program-controlled) and an on-curve single wallet.
"""
import base64
import binascii

from .base58 import encode_base58
from .ed25519 import is_on_curve_address

BPF_LOADER_UPGRADEABLE = "BPFLoaderUpgradeab1e11111111111111111111111"
BPF_LOADER_2 = "BPFLoader2111111111111111111111111111111111"
BPF_LOADER_1 = "BPFLoader1111111111111111111111111111111111"
NATIVE_LOADER = "NativeLoader1111111111111111111111111111111"
SYSTEM_PROGRAM = "11111111111111111111111111111111"
SQUADS_V4 = "SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf"
SQUADS_V3 = "SMPLecH534NA9acpos4G6x7uf3LWbCAwZQE9e8ZekMu"
SPL_GOVERNANCE = "GovER5Lthms3bLBqWub97yVrMmEogzX7xNjdXpPPCVZw"


def classify_loader(owner):
    if owner == BPF_LOADER_UPGRADEABLE:
        return "upgradeable"
    if owner == BPF_LOADER_2:
        return "bpf-loader-2"
    if owner == BPF_LOADER_1:
        return "bpf-loader-1"
    if owner == NATIVE_LOADER:
        return "native"
    return "other"


def is_non_upgradeable_loader(kind):
    return kind in ("bpf-loader-2", "bpf-loader-1", "native")


def _parsed_info(data):
    if not isinstance(data, dict):
        return None, None
    parsed = data.get("parsed")
    if not isinstance(parsed, dict):
        return None, None
    t = parsed.get("type") if isinstance(parsed.get("type"), str) else None
    info = parsed.get("info") if isinstance(parsed.get("info"), dict) else None
    return t, info


def _raw_bytes(data):
    if isinstance(data, list) and data and isinstance(data[0], str):
        try:
            return base64.b64decode(data[0], validate=True)
        except (binascii.Error, ValueError):
            return None
    if isinstance(data, dict) and isinstance(data.get("data"), list):
        return _raw_bytes(data["data"])
    return None


def extract_program_data_address(account):
    t, info = _parsed_info(account.get("data"))
    if t == "program" and info and isinstance(info.get("programData"), str):
        return info["programData"]
    b = _raw_bytes(account.get("data"))
    if not b or len(b) < 36:
        return None
    if int.from_bytes(b[0:4], "little") != 2:
        return None
    return encode_base58(b[4:36])


def extract_program_data_header(account):
    """Return {"slot": int, "authority": str|None} or None."""
    t, info = _parsed_info(account.get("data"))
    if t == "programData" and info:
        try:
            slot = int(info.get("slot"))
        except (TypeError, ValueError):
            return None
        a = info.get("authority")
        return {"slot": slot, "authority": a if isinstance(a, str) else None}
    b = _raw_bytes(account.get("data"))
    if not b or len(b) < 13:
        return None
    if int.from_bytes(b[0:4], "little") != 3:
        return None
    slot = int.from_bytes(b[4:12], "little")
    option = b[12]
    if option == 0:
        return {"slot": slot, "authority": None}
    if option != 1 or len(b) < 45:
        return None
    return {"slot": slot, "authority": encode_base58(b[13:45])}


def describe_non_program(account):
    t, _ = _parsed_info(account.get("data"))
    if t == "mint":
        return ("This address is a token mint, not an executable Solana program. Token mints hold supply rules, "
                "but they are not the app code itself. Paste the Program ID of the app you want to inspect.")
    if t == "account":
        return ("This address is a token account, not an executable Solana program. Paste the Program ID of the "
                "app or vault you want to inspect.")
    if account.get("owner") == SYSTEM_PROGRAM:
        return ("This address looks like a wallet, not an executable Solana program. Wallets hold SOL. Programs "
                "hold app code. Paste the Program ID of the app you want to inspect.")
    return ("This address is a Solana account, but it is not an executable program. Beginners often paste a wallet "
            "or token mint by mistake. Look for the Program ID in the app docs or explorer, then try again.")


PDA_SUMMARY = ("This upgrade authority is an off-curve Program Derived Address (PDA). A PDA has no private key, so "
               "it is not a single wallet. PDAs are commonly a multisig vault or governance treasury. You should "
               "still verify which program or multisig controls it.")


def _classify_system_or_missing(authority, account):
    if not is_on_curve_address(authority):
        return {"address": authority, "kind": "off-curve-pda",
                "ownerProgram": account.get("owner") if account else None,
                "accountExists": account is not None, "recognizedName": None, "summary": PDA_SUMMARY}
    if account is None:
        return {"address": authority, "kind": "single-wallet", "ownerProgram": None, "accountExists": False,
                "recognizedName": None,
                "summary": ("This upgrade authority address has no on-chain account yet. That often means a single "
                            "wallet that has not been funded. Treat it as one-key risk until you verify who holds "
                            "the key.")}
    return {"address": authority, "kind": "single-wallet", "ownerProgram": SYSTEM_PROGRAM, "accountExists": True,
            "recognizedName": None, "summary": "One wallet can rewrite this program's code."}


def recognized_authority_program(owner):
    if owner == SQUADS_V4:
        return "recognized-squads-v4", "Squads v4"
    if owner == SQUADS_V3:
        return "recognized-squads-v3", "Squads v3"
    if owner == SPL_GOVERNANCE:
        return "recognized-spl-governance", "SPL Governance"
    return None


def classify_authority_account(authority, account):
    if account is None or account.get("owner") == SYSTEM_PROGRAM:
        return _classify_system_or_missing(authority, account)
    rec = recognized_authority_program(account.get("owner"))
    if rec:
        return {"address": authority, "kind": rec[0], "ownerProgram": account.get("owner"), "accountExists": True,
                "recognizedName": rec[1],
                "summary": ("This upgrade authority is owned by %s, a recognized on-chain admin program. That is "
                            "stronger than a single wallet, but you should still verify who controls that program."
                            % rec[1])}
    return {"address": authority, "kind": "program-controlled", "ownerProgram": account.get("owner"),
            "accountExists": True, "recognizedName": None,
            "summary": ("Controlled by an on-chain program (often a multisig or governance), not a single wallet, "
                        "though you should still verify who controls that program.")}


def loader_label(kind, owner):
    return {"upgradeable": "Upgradeable BPF Loader",
            "bpf-loader-2": "BPF Loader 2 (non-upgradeable)",
            "bpf-loader-1": "BPF Loader 1 (non-upgradeable)",
            "native": "Native Loader (built-in, non-upgradeable)"}.get(kind, owner)

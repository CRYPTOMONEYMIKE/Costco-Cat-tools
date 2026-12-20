"""Phase 11B — Before-You-Sign Solana Transaction Decoder (/presign <unsigned tx>).

Pure stdlib Python binary decoder for Solana legacy and versioned (v0) transactions.
Zero API keys, read-only, non-custodial.
"""

import base64
from dataclasses import dataclass, field
import re
import struct

from .rpc import DEFAULT_RPC_URL, RpcError, SolanaRpcClient
from .safety import (
    NFA_LINE,
    SECRET_WARNING,
    b58decode,
    b58encode,
    looks_like_secret,
    mask_banned_words,
    now_pt_str,
    sanitize_untrusted_text,
    short,
)

MAX_INPUT_BYTES = 16 * 1024  # 16 KB hard input cap
LAMPORTS_PER_SOL = 1_000_000_000

SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_CLASSIC = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
COMPUTE_BUDGET = "ComputeBudget111111111111111111111111111111"
ATA_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
MEMO_V2 = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
MEMO_V1 = "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo"

KNOWN_MINTS = {
    "So11111111111111111111111111111111111111112": "WSOL",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT",
    "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH": "$CCAT",
}

SPL_AUTHORITY_TYPES = {
    0: "MintTokens",
    1: "FreezeAccount",
    2: "AccountOwner",
    3: "CloseAccount",
}

USAGE_TEXT = (
    "🔎 Before-You-Sign Solana Transaction Decoder 🛡️\n\n"
    "Paste an unsigned (or signed) Solana transaction in base64 or base58 to see what it actually asks your wallet to do — BEFORE you click Sign.\n\n"
    "👉 How to use it:\n"
    "• /presign <base64 or base58 transaction>\n\n"
    "🔒 Read-only — NEVER paste a seed phrase or private key.\n\n"
    + NFA_LINE
)


class DecodeError(ValueError):
    """Raised when a serialized Solana transaction cannot be safely decoded."""


@dataclass
class AddressLookupTableRef:
    table_key: str
    writable_indexes: list = field(default_factory=list)
    readonly_indexes: list = field(default_factory=list)


@dataclass
class DecodedInstruction:
    index: int
    program_id: str
    program_name: str
    action: str
    risk: str  # "high" | "caution" | "routine"
    plain_english: str
    technical: str
    accounts: list = field(default_factory=list)
    raw_data_len: int = 0


@dataclass
class DecodedTransaction:
    tx_version: str  # "legacy" | "v0"
    encoding: str  # "base64" | "base58"
    raw_bytes_len: int
    num_signatures: int
    num_required_signatures: int
    num_readonly_signed: int
    num_readonly_unsigned: int
    fee_payer: str
    signers: list = field(default_factory=list)
    writable_accounts: list = field(default_factory=list)
    static_account_keys: list = field(default_factory=list)
    recent_blockhash: str = ""
    address_table_lookups: list = field(default_factory=list)
    instructions: list = field(default_factory=list)


@dataclass
class PresignResult:
    verdict: str  # "high_risk" | "caution" | "routine" | "error" | "secret"
    tx: DecodedTransaction | None = None
    red_flags: list = field(default_factory=list)
    caution_flags: list = field(default_factory=list)
    routine_notes: list = field(default_factory=list)
    simulation: dict | None = None
    simulation_note: str | None = None
    error_message: str | None = None
    checked_at: str = field(default_factory=now_pt_str)


class _Reader:
    """Bounds-checked binary reader for Solana wire format."""

    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.length = len(data)

    def remaining(self) -> int:
        return self.length - self.pos

    def peek_u8(self) -> int:
        if self.pos >= self.length:
            raise DecodeError("Transaction ended unexpectedly while reading version byte.")
        return self.data[self.pos]

    def read_u8(self) -> int:
        if self.pos >= self.length:
            raise DecodeError("Transaction ended unexpectedly while reading a byte.")
        b = self.data[self.pos]
        self.pos += 1
        return b

    def read_bytes(self, n: int) -> bytes:
        if n < 0 or self.pos + n > self.length:
            raise DecodeError("Transaction ended unexpectedly (truncated payload).")
        chunk = self.data[self.pos : self.pos + n]
        self.pos += n
        return chunk

    def read_compact_u16(self) -> int:
        """Decode Solana shortvec compact-u16 (1-3 bytes, canonical)."""
        val = 0
        shift = 0
        for i in range(3):
            b = self.read_u8()
            if i == 2 and (b & 0xFC):
                raise DecodeError("Invalid compact-u16 length (exceeds u16 range).")
            val |= (b & 0x7F) << shift
            if (b & 0x80) == 0:
                if i > 0 and b == 0:
                    raise DecodeError("Non-canonical compact-u16 encoding.")
                if val > 65535:
                    raise DecodeError("compact-u16 overflow.")
                return val
            shift += 7
        raise DecodeError("Invalid compact-u16 length (more than 3 bytes).")


def _strip_command(raw_text: str) -> str:
    s = str(raw_text or "").strip()
    if s.startswith("/"):
        parts = s.split(None, 1)
        s = parts[1].strip() if len(parts) > 1 else ""
    fence = "\x60" * 3
    if s.startswith(fence):
        s = re.sub(r"^" + fence + r"[a-zA-Z0-9_-]*\s*", "", s)
    if s.endswith(fence):
        s = re.sub(r"\s*" + fence + r"$", "", s)
    return s.strip().strip("\x60").strip()


def _decode_raw_payload(payload: str) -> tuple[bytes, str]:
    """Decode base64 or base58 serialized transaction bytes.

    Returns (raw_bytes, encoding_name). Raises DecodeError if invalid.
    """
    compact = re.sub(r"\s+", "", payload)
    if not compact:
        raise DecodeError("No transaction data provided.")
    if len(compact.encode("utf-8")) > MAX_INPUT_BYTES:
        raise DecodeError("Input is over the 16 KB safety limit.")

    has_b64_only_chars = bool(re.search(r"[+/=_\-0OIl]", compact))

    def _try_b64(s: str):
        if not re.fullmatch(r"[A-Za-z0-9+/=_-]+", s):
            return None
        norm = s.replace("-", "+").replace("_", "/")
        pad = (4 - len(norm) % 4) % 4
        if pad == 3:
            return None
        try:
            raw = base64.b64decode(norm + ("=" * pad), validate=True)
            return raw if len(raw) > 0 else None
        except Exception:
            return None

    def _try_b58(s: str):
        try:
            raw = b58decode(s)
            return raw if len(raw) > 0 else None
        except ValueError:
            return None

    if has_b64_only_chars:
        raw = _try_b64(compact)
        if raw is not None:
            return raw, "base64"
        raise DecodeError("Could not decode that as a valid base64 or base58 Solana transaction.")

    b64_raw = _try_b64(compact)
    b58_raw = _try_b58(compact)
    if b64_raw is not None:
        try:
            _parse_wire_tx(b64_raw, "base64")
            return b64_raw, "base64"
        except DecodeError:
            pass
    if b58_raw is not None:
        try:
            _parse_wire_tx(b58_raw, "base58")
            return b58_raw, "base58"
        except DecodeError:
            pass
    if b64_raw is not None:
        return b64_raw, "base64"
    if b58_raw is not None:
        return b58_raw, "base58"
    raise DecodeError("Could not decode that as a valid base64 or base58 Solana transaction.")


def _fmt_sol(lamports: int) -> str:
    sol = lamports / LAMPORTS_PER_SOL
    if sol >= 1:
        return f"{sol:,.4f}".rstrip("0").rstrip(".") + " SOL"
    return f"{sol:.6f}".rstrip("0").rstrip(".") + " SOL"


def _fmt_token_amount(amount: int, decimals: int | None = None) -> str:
    if decimals is not None and 0 <= decimals <= 18:
        val = amount / (10 ** decimals)
        if val >= 1:
            return f"{val:,.4f}".rstrip("0").rstrip(".")
        return f"{val:.6f}".rstrip("0").rstrip(".")
    return f"{amount:,} raw units"


def _resolve_acct(idx: int, static_keys: list, alt_writable_count: int, alt_readonly_count: int) -> str:
    if 0 <= idx < len(static_keys):
        return static_keys[idx]
    alt_offset = idx - len(static_keys)
    if 0 <= alt_offset < alt_writable_count:
        return f"ALT_WRITABLE#{alt_offset}"
    if alt_writable_count <= alt_offset < alt_writable_count + alt_readonly_count:
        return f"ALT_READONLY#{alt_offset - alt_writable_count}"
    return f"UNKNOWN_ACCOUNT#{idx}"


def _acct_label(addr: str) -> str:
    if addr.startswith("ALT_") or addr.startswith("UNKNOWN_"):
        return addr
    if addr in KNOWN_MINTS:
        return KNOWN_MINTS[addr]
    return short(addr, 4)


def _decode_system_ix(index: int, acct_addrs: list, data: bytes) -> DecodedInstruction:
    if len(data) < 4:
        return DecodedInstruction(
            index=index,
            program_id=SYSTEM_PROGRAM,
            program_name="SystemProgram",
            action="UnknownSystem",
            risk="caution",
            plain_english="Calls SystemProgram with an unrecognized instruction format.",
            technical=f"SystemProgram unknown ({len(data)} bytes)",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )
    disc = struct.unpack_from("<I", data, 0)[0]

    # 0: CreateAccount
    if disc == 0 and len(data) >= 52:
        lamports, space = struct.unpack_from("<QQ", data, 4)
        owner = b58encode(data[20:52])
        funder = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        new_acct = _acct_label(acct_addrs[1]) if len(acct_addrs) > 1 else "?"
        return DecodedInstruction(
            index=index,
            program_id=SYSTEM_PROGRAM,
            program_name="SystemProgram",
            action="CreateAccount",
            risk="routine",
            plain_english=f"Creates a new account ({new_acct}) funded with {_fmt_sol(lamports)} from {funder} (owned by {_acct_label(owner)}).",
            technical=f"SystemProgram.CreateAccount lamports={lamports} space={space} owner={short(owner, 4)}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 1: Assign — MAJOR ACCOUNT TAKEOVER DRAINER!
    if disc == 1 and len(data) >= 36:
        new_owner = b58encode(data[4:36])
        target = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        return DecodedInstruction(
            index=index,
            program_id=SYSTEM_PROGRAM,
            program_name="SystemProgram",
            action="Assign",
            risk="high",
            plain_english=(
                f"HANDS FULL OWNERSHIP of account {target} to program {_acct_label(new_owner)}! "
                "This is a classic wallet-takeover drainer trick — once assigned, you can lose control of your SOL."
            ),
            technical=f"SystemProgram.Assign target={short(acct_addrs[0], 4) if acct_addrs else '?'} new_owner={short(new_owner, 4)}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 2: Transfer
    if disc == 2 and len(data) >= 12:
        lamports = struct.unpack_from("<Q", data, 4)[0]
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        dst = _acct_label(acct_addrs[1]) if len(acct_addrs) > 1 else "?"
        return DecodedInstruction(
            index=index,
            program_id=SYSTEM_PROGRAM,
            program_name="SystemProgram",
            action="Transfer",
            risk="routine",
            plain_english=f"Sends {_fmt_sol(lamports)} from {src} to {dst}.",
            technical=f"SystemProgram.Transfer {_fmt_sol(lamports)} ({src} -> {dst})",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 7: AuthorizeNonceAccount — High risk
    if disc == 7 and len(data) >= 36:
        new_auth = b58encode(data[4:36])
        nonce = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        return DecodedInstruction(
            index=index,
            program_id=SYSTEM_PROGRAM,
            program_name="SystemProgram",
            action="AuthorizeNonceAccount",
            risk="high",
            plain_english=f"Hands authority over durable nonce account {nonce} to {_acct_label(new_auth)}.",
            technical=f"SystemProgram.AuthorizeNonceAccount nonce={nonce} new_auth={short(new_auth, 4)}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 8: Allocate
    if disc == 8 and len(data) >= 12:
        space = struct.unpack_from("<Q", data, 4)[0]
        target = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        return DecodedInstruction(
            index=index,
            program_id=SYSTEM_PROGRAM,
            program_name="SystemProgram",
            action="Allocate",
            risk="routine",
            plain_english=f"Allocates {space:,} bytes of storage space on account {target}.",
            technical=f"SystemProgram.Allocate target={target} space={space}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 10: AssignWithSeed — MAJOR ACCOUNT TAKEOVER DRAINER!
    if disc == 10 and len(data) >= 44:
        seed_len = struct.unpack_from("<Q", data, 36)[0]
        owner_off = 44 + seed_len
        new_owner = b58encode(data[owner_off : owner_off + 32]) if owner_off + 32 <= len(data) else "?"
        target = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        return DecodedInstruction(
            index=index,
            program_id=SYSTEM_PROGRAM,
            program_name="SystemProgram",
            action="AssignWithSeed",
            risk="high",
            plain_english=(
                f"HANDS FULL OWNERSHIP of account {target} (via seed) to program {_acct_label(new_owner)}! "
                "This is a dangerous account-takeover instruction."
            ),
            technical=f"SystemProgram.AssignWithSeed target={target} new_owner={short(new_owner, 4)}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 11: TransferWithSeed
    if disc == 11 and len(data) >= 12:
        lamports = struct.unpack_from("<Q", data, 4)[0]
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        dst = _acct_label(acct_addrs[2]) if len(acct_addrs) > 2 else "?"
        return DecodedInstruction(
            index=index,
            program_id=SYSTEM_PROGRAM,
            program_name="SystemProgram",
            action="TransferWithSeed",
            risk="routine",
            plain_english=f"Sends {_fmt_sol(lamports)} (using a seed account) from {src} to {dst}.",
            technical=f"SystemProgram.TransferWithSeed {_fmt_sol(lamports)} ({src} -> {dst})",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    return DecodedInstruction(
        index=index,
        program_id=SYSTEM_PROGRAM,
        program_name="SystemProgram",
        action=f"SystemIx#{disc}",
        risk="caution",
        plain_english=f"Calls SystemProgram instruction #{disc} (less common — double-check what you're signing).",
        technical=f"SystemProgram disc={disc} ({len(data)} bytes)",
        accounts=acct_addrs,
        raw_data_len=len(data),
    )


def _decode_spl_token_ix(index: int, program_id: str, acct_addrs: list, data: bytes, fee_payer: str) -> DecodedInstruction:
    prog_name = "Token-2022" if program_id == TOKEN_2022 else "SPL Token"
    if len(data) < 1:
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="UnknownTokenIx",
            risk="caution",
            plain_english=f"Calls {prog_name} with empty instruction data.",
            technical=f"{prog_name} empty data",
            accounts=acct_addrs,
            raw_data_len=0,
        )
    disc = data[0]

    # 3: Transfer
    if disc == 3 and len(data) >= 9:
        amount = struct.unpack_from("<Q", data, 1)[0]
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        dst = _acct_label(acct_addrs[1]) if len(acct_addrs) > 1 else "?"
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="Transfer",
            risk="routine",
            plain_english=f"Transfers {_fmt_token_amount(amount)} of a token from {src} to {dst}.",
            technical=f"{prog_name}.Transfer amount={amount} ({src} -> {dst})",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 12: TransferChecked
    if disc == 12 and len(data) >= 10:
        amount, decimals = struct.unpack_from("<QB", data, 1)
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        mint = _acct_label(acct_addrs[1]) if len(acct_addrs) > 1 else "?"
        dst = _acct_label(acct_addrs[2]) if len(acct_addrs) > 2 else "?"
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="TransferChecked",
            risk="routine",
            plain_english=f"Transfers {_fmt_token_amount(amount, decimals)} {mint} from {src} to {dst}.",
            technical=f"{prog_name}.TransferChecked amount={amount} decimals={decimals} mint={mint}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 4: Approve — HIGH RISK!
    if disc == 4 and len(data) >= 9:
        amount = struct.unpack_from("<Q", data, 1)[0]
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        delegate = _acct_label(acct_addrs[1]) if len(acct_addrs) > 1 else "?"
        unlimited = amount >= (1 << 60)
        amt_txt = "an UNLIMITED / huge amount of" if unlimited else _fmt_token_amount(amount)
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="Approve",
            risk="high",
            plain_english=(
                f"Grants wallet/contract {delegate} permission to spend {amt_txt} tokens from your account {src} LATER without asking again! "
                "Drainers use token approvals to empty wallets silently."
            ),
            technical=f"{prog_name}.Approve source={src} delegate={delegate} amount={amount}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 13: ApproveChecked — HIGH RISK!
    if disc == 13 and len(data) >= 10:
        amount, decimals = struct.unpack_from("<QB", data, 1)
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        mint = _acct_label(acct_addrs[1]) if len(acct_addrs) > 1 else "?"
        delegate = _acct_label(acct_addrs[2]) if len(acct_addrs) > 2 else "?"
        unlimited = amount >= (1 << 60)
        amt_txt = "an UNLIMITED / huge amount of" if unlimited else _fmt_token_amount(amount, decimals)
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="ApproveChecked",
            risk="high",
            plain_english=(
                f"Grants {delegate} permission to spend {amt_txt} {mint} from your account {src} without another pop-up! "
                "Be extra careful — this is a common wallet-drainer permission."
            ),
            technical=f"{prog_name}.ApproveChecked source={src} mint={mint} delegate={delegate} amount={amount} decimals={decimals}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 5: Revoke — protective / routine
    if disc == 5:
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="Revoke",
            risk="routine",
            plain_english=f"Removes (revokes) any delegate spending approval on token account {src}.",
            technical=f"{prog_name}.Revoke source={src}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 6: SetAuthority — MAJOR DRAINER!
    if disc == 6 and len(data) >= 3:
        auth_type_id = data[1]
        auth_type = SPL_AUTHORITY_TYPES.get(auth_type_id, f"Type#{auth_type_id}")
        has_new = data[2]
        new_auth = b58encode(data[3:35]) if has_new == 1 and len(data) >= 35 else None
        target = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        if new_auth:
            plain = (
                f"CHANGES {auth_type} AUTHORITY on {target} to {_acct_label(new_auth)}! "
                "This hands permanent control of your token account or mint to another address — classic drainer move."
            )
            risk = "high"
        else:
            plain = f"Permanently removes (sets to None) the {auth_type} authority on {target}."
            risk = "caution"
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action=f"SetAuthority({auth_type})",
            risk=risk,
            plain_english=plain,
            technical=f"{prog_name}.SetAuthority type={auth_type} target={target} new_auth={short(new_auth, 4) if new_auth else 'None'}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 8: Burn / 15: BurnChecked
    if disc == 8 and len(data) >= 9:
        amount = struct.unpack_from("<Q", data, 1)[0]
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="Burn",
            risk="caution",
            plain_english=f"Permanently destroys (burns) {_fmt_token_amount(amount)} tokens from account {src}.",
            technical=f"{prog_name}.Burn source={src} amount={amount}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )
    if disc == 15 and len(data) >= 10:
        amount, decimals = struct.unpack_from("<QB", data, 1)
        src = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        mint = _acct_label(acct_addrs[1]) if len(acct_addrs) > 1 else "?"
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="BurnChecked",
            risk="caution",
            plain_english=f"Permanently destroys (burns) {_fmt_token_amount(amount, decimals)} {mint} from account {src}.",
            technical=f"{prog_name}.BurnChecked source={src} mint={mint} amount={amount} decimals={decimals}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 9: CloseAccount
    if disc == 9:
        acct = _acct_label(acct_addrs[0]) if len(acct_addrs) > 0 else "?"
        dest_raw = acct_addrs[1] if len(acct_addrs) > 1 else "?"
        dest = _acct_label(dest_raw)
        other_dest = bool(dest_raw and fee_payer and dest_raw != fee_payer)
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="CloseAccount",
            risk="high" if other_dest else "caution",
            plain_english=(
                f"Closes token account {acct} and sends its SOL rent deposit to {dest}"
                + (" (a DIFFERENT wallet than your fee payer!)." if other_dest else ".")
            ),
            technical=f"{prog_name}.CloseAccount account={acct} dest={dest}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # 17: SyncNative
    if disc == 17:
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name=prog_name,
            action="SyncNative",
            risk="routine",
            plain_english="Syncs a Wrapped SOL (WSOL) account balance.",
            technical=f"{prog_name}.SyncNative",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    return DecodedInstruction(
        index=index,
        program_id=program_id,
        program_name=prog_name,
        action=f"TokenIx#{disc}",
        risk="caution",
        plain_english=f"Calls {prog_name} instruction #{disc} (less common — verify before signing).",
        technical=f"{prog_name} disc={disc} ({len(data)} bytes)",
        accounts=acct_addrs,
        raw_data_len=len(data),
    )


def _decode_compute_budget_ix(index: int, acct_addrs: list, data: bytes) -> DecodedInstruction:
    if len(data) < 1:
        return DecodedInstruction(
            index=index,
            program_id=COMPUTE_BUDGET,
            program_name="ComputeBudget",
            action="Unknown",
            risk="routine",
            plain_english="Sets Solana compute budget options.",
            technical="ComputeBudget (0 bytes)",
            accounts=acct_addrs,
            raw_data_len=0,
        )
    disc = data[0]
    if disc == 2 and len(data) >= 5:
        units = struct.unpack_from("<I", data, 1)[0]
        return DecodedInstruction(
            index=index,
            program_id=COMPUTE_BUDGET,
            program_name="ComputeBudget",
            action="SetComputeUnitLimit",
            risk="routine",
            plain_english=f"Sets the transaction compute limit to {units:,} units.",
            technical=f"ComputeBudget.SetComputeUnitLimit units={units}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )
    if disc == 3 and len(data) >= 9:
        micro_lamports = struct.unpack_from("<Q", data, 1)[0]
        high_fee = micro_lamports >= 10_000_000
        return DecodedInstruction(
            index=index,
            program_id=COMPUTE_BUDGET,
            program_name="ComputeBudget",
            action="SetComputeUnitPrice",
            risk="caution" if high_fee else "routine",
            plain_english=(
                f"Sets an unusually HIGH priority fee price ({micro_lamports:,} micro-lamports/CU — check the fee cost!)."
                if high_fee
                else f"Sets a priority fee price of {micro_lamports:,} micro-lamports per compute unit."
            ),
            technical=f"ComputeBudget.SetComputeUnitPrice microLamports={micro_lamports}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )
    return DecodedInstruction(
        index=index,
        program_id=COMPUTE_BUDGET,
        program_name="ComputeBudget",
        action=f"ComputeBudget#{disc}",
        risk="routine",
        plain_english="Configures Solana compute budget settings.",
        technical=f"ComputeBudget disc={disc} ({len(data)} bytes)",
        accounts=acct_addrs,
        raw_data_len=len(data),
    )


def _decode_instruction(
    index: int,
    program_id: str,
    acct_addrs: list,
    data: bytes,
    fee_payer: str,
) -> DecodedInstruction:
    if program_id == SYSTEM_PROGRAM:
        return _decode_system_ix(index, acct_addrs, data)
    if program_id in (TOKEN_CLASSIC, TOKEN_2022):
        return _decode_spl_token_ix(index, program_id, acct_addrs, data, fee_payer)
    if program_id == COMPUTE_BUDGET:
        return _decode_compute_budget_ix(index, acct_addrs, data)
    if program_id == ATA_PROGRAM:
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name="AssociatedTokenAccount",
            action="CreateATA",
            risk="routine",
            plain_english="Creates a standard token sub-account (ATA) if it doesn't exist yet.",
            technical=f"AssociatedTokenAccount ({len(data)} bytes)",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )
    if program_id in (MEMO_V2, MEMO_V1):
        try:
            memo_txt = sanitize_untrusted_text(data.decode("utf-8", errors="replace"), max_len=60)
        except Exception:
            memo_txt = "(binary memo)"
        return DecodedInstruction(
            index=index,
            program_id=program_id,
            program_name="Memo",
            action="Memo",
            risk="routine",
            plain_english=f"Attaches a short text note (Memo): \"{memo_txt}\".",
            technical=f"Memo len={len(data)}",
            accounts=acct_addrs,
            raw_data_len=len(data),
        )

    # Unknown / unparsed program — NEVER labeled safe!
    return DecodedInstruction(
        index=index,
        program_id=program_id,
        program_name="Unverified Program",
        action="UnverifiedCall",
        risk="caution",
        plain_english=(
            f"Unverified program ({_acct_label(program_id)}) — cannot confirm what it does. "
            "Custom programs can move SOL or tokens behind the scenes if you sign."
        ),
        technical=f"Unverified program={short(program_id, 6)} accounts={len(acct_addrs)} data_len={len(data)}",
        accounts=acct_addrs,
        raw_data_len=len(data),
    )


def _parse_wire_tx(raw: bytes, encoding: str) -> DecodedTransaction:
    if len(raw) > MAX_INPUT_BYTES:
        raise DecodeError("Decoded transaction exceeds 16 KB safety cap.")
    if len(raw) < 70:
        raise DecodeError("Payload is too short to be a valid Solana transaction.")

    r = _Reader(raw)
    num_sigs = r.read_compact_u16()
    if num_sigs > 64:
        raise DecodeError("Unreasonable signature count in transaction.")
    for _ in range(num_sigs):
        r.read_bytes(64)

    first_byte = r.peek_u8()
    if first_byte & 0x80:
        version_num = first_byte & 0x7F
        r.read_u8()
        if version_num != 0:
            raise DecodeError(f"Unsupported Solana transaction version v{version_num} (only legacy and v0 are supported).")
        tx_version = "v0"
    else:
        tx_version = "legacy"

    num_req_sigs = r.read_u8()
    num_ro_signed = r.read_u8()
    num_ro_unsigned = r.read_u8()

    if num_ro_signed > num_req_sigs:
        raise DecodeError("Invalid header: readonly signed accounts exceed required signatures.")

    num_keys = r.read_compact_u16()
    if num_keys == 0 or num_keys > 256:
        raise DecodeError("Invalid account key count in transaction.")
    if num_req_sigs > num_keys:
        raise DecodeError("Invalid header: required signatures exceed account count.")
    if num_ro_unsigned > (num_keys - num_req_sigs):
        raise DecodeError("Invalid header: readonly unsigned accounts exceed unsigned account count.")

    static_keys = [b58encode(r.read_bytes(32)) for _ in range(num_keys)]
    recent_blockhash = b58encode(r.read_bytes(32))

    signers = static_keys[:num_req_sigs]
    fee_payer = static_keys[0] if num_req_sigs >= 1 else ""

    writable_accounts = []
    writable_signed_end = num_req_sigs - num_ro_signed
    writable_unsigned_end = num_keys - num_ro_unsigned
    for i, k in enumerate(static_keys):
        if i < num_req_sigs:
            if i < writable_signed_end:
                writable_accounts.append(k)
        else:
            if i < writable_unsigned_end:
                writable_accounts.append(k)

    num_ixs = r.read_compact_u16()
    if num_ixs > 128:
        raise DecodeError("Too many instructions in transaction.")
    raw_ixs = []
    for _ in range(num_ixs):
        prog_idx = r.read_u8()
        acct_count = r.read_compact_u16()
        acct_indices = list(r.read_bytes(acct_count))
        data_len = r.read_compact_u16()
        ix_data = r.read_bytes(data_len)
        raw_ixs.append((prog_idx, acct_indices, ix_data))

    alts = []
    alt_writable_total = 0
    alt_readonly_total = 0
    if tx_version == "v0":
        num_alts = r.read_compact_u16()
        if num_alts > 64:
            raise DecodeError("Too many address lookup tables in v0 transaction.")
        for _ in range(num_alts):
            table_key = b58encode(r.read_bytes(32))
            w_len = r.read_compact_u16()
            w_idx = list(r.read_bytes(w_len))
            ro_len = r.read_compact_u16()
            ro_idx = list(r.read_bytes(ro_len))
            alt_writable_total += w_len
            alt_readonly_total += ro_len
            alts.append(AddressLookupTableRef(table_key=table_key, writable_indexes=w_idx, readonly_indexes=ro_idx))

    if r.remaining() != 0:
        raise DecodeError(f"Unexpected trailing bytes ({r.remaining()} extra bytes) at end of transaction.")

    decoded_ixs = []
    for idx, (prog_idx, acct_indices, ix_data) in enumerate(raw_ixs, start=1):
        prog_id = _resolve_acct(prog_idx, static_keys, alt_writable_total, alt_readonly_total)
        acct_addrs = [_resolve_acct(ai, static_keys, alt_writable_total, alt_readonly_total) for ai in acct_indices]
        decoded_ixs.append(_decode_instruction(idx, prog_id, acct_addrs, ix_data, fee_payer))

    return DecodedTransaction(
        tx_version=tx_version,
        encoding=encoding,
        raw_bytes_len=len(raw),
        num_signatures=num_sigs,
        num_required_signatures=num_req_sigs,
        num_readonly_signed=num_ro_signed,
        num_readonly_unsigned=num_ro_unsigned,
        fee_payer=fee_payer,
        signers=signers,
        writable_accounts=writable_accounts,
        static_account_keys=static_keys,
        recent_blockhash=recent_blockhash,
        address_table_lookups=alts,
        instructions=decoded_ixs,
    )


def decode_solana_transaction(raw_text: str) -> DecodedTransaction:
    """Decode a base64 or base58 Solana legacy or v0 transaction."""
    cleaned = _strip_command(raw_text)
    raw_bytes, encoding = _decode_raw_payload(cleaned)
    return _parse_wire_tx(raw_bytes, encoding)


def _run_simulation(tx_b64: str, rpc_url: str = DEFAULT_RPC_URL, timeout: float = 10.0) -> tuple[dict | None, str]:
    """Run read-only simulateTransaction (sigVerify: false, replaceRecentBlockhash: true)."""
    try:
        client = SolanaRpcClient(rpc_url=rpc_url, timeout=timeout, max_calls=1)
        res = client.call(
            "simulateTransaction",
            [
                tx_b64,
                {
                    "encoding": "base64",
                    "sigVerify": False,
                    "replaceRecentBlockhash": True,
                    "commitment": "processed",
                },
            ],
        )
    except RpcError as e:
        return None, f"Simulation skipped ({e.kind}: {e.message})"

    if not isinstance(res, dict) or not isinstance(res.get("value"), dict):
        return None, "Simulation returned an unexpected response."

    val = res["value"]
    err = val.get("err")
    units = val.get("unitsConsumed")
    logs = val.get("logs") or []
    sim_info = {
        "err": err,
        "units_consumed": units,
        "log_count": len(logs),
    }
    if err is not None:
        return sim_info, f"Dry-run simulation failed on-chain (err={sanitize_untrusted_text(str(err), 60)})."
    return sim_info, f"Dry-run simulation passed ({units:,} compute units)." if isinstance(units, int) else "Dry-run simulation passed."


def analyze_presign(
    raw_text: str,
    simulate: bool = False,
    rpc_url: str = DEFAULT_RPC_URL,
    timeout: float = 10.0,
) -> PresignResult:
    """Decode and risk-score an unsigned Solana transaction before signing."""
    if looks_like_secret(raw_text, context="presign"):
        return PresignResult(verdict="secret", error_message=SECRET_WARNING)

    cleaned = _strip_command(raw_text)
    if not cleaned:
        return PresignResult(verdict="error", error_message=USAGE_TEXT)

    try:
        raw_bytes, encoding = _decode_raw_payload(cleaned)
        tx = _parse_wire_tx(raw_bytes, encoding)
    except DecodeError as e:
        return PresignResult(verdict="error", error_message=str(e))

    red_flags = []
    caution_flags = []
    routine_notes = []

    for ix in tx.instructions:
        if ix.risk == "high":
            red_flags.append(ix.plain_english)
        elif ix.risk == "caution":
            caution_flags.append(ix.plain_english)
        else:
            routine_notes.append(ix.plain_english)

    if tx.address_table_lookups:
        total_alt_refs = sum(len(a.writable_indexes) + len(a.readonly_indexes) for a in tx.address_table_lookups)
        caution_flags.append(
            f"Uses {len(tx.address_table_lookups)} v0 Address Lookup Table(s) ({total_alt_refs} extra account reference(s)) "
            "that are NOT resolved offline — full account visibility is incomplete."
        )

    if len(tx.instructions) == 0:
        caution_flags.append("Transaction has 0 instructions — unusual payload.")

    sim_data = None
    sim_note = None
    if simulate:
        tx_b64 = base64.b64encode(raw_bytes).decode("ascii")
        sim_data, sim_note = _run_simulation(tx_b64, rpc_url=rpc_url, timeout=timeout)
        if sim_data is None:
            caution_flags.append(sim_note)
        elif sim_data.get("err") is not None:
            caution_flags.append(sim_note)

    if red_flags:
        verdict = "high_risk"
    elif caution_flags:
        verdict = "caution"
    else:
        verdict = "routine"

    return PresignResult(
        verdict=verdict,
        tx=tx,
        red_flags=red_flags,
        caution_flags=caution_flags,
        routine_notes=routine_notes,
        simulation=sim_data,
        simulation_note=sim_note,
    )


def format_presign_report(res: PresignResult) -> str:
    """Format a PresignResult into a plain-English, Mike-voiced Telegram report."""
    if res.verdict == "secret":
        return SECRET_WARNING
    if res.verdict == "error":
        if res.error_message == USAGE_TEXT:
            return USAGE_TEXT
        return (
            "🟡 Couldn't Read That Transaction 🔎\n\n"
            f"⚠️ {mask_banned_words(res.error_message or 'Invalid transaction payload.')}\n"
            "💡 Make sure you copied the full base64 or base58 unsigned transaction (under 16 KB) — and never paste a seed phrase or private key.\n\n"
            + NFA_LINE
        )

    tx = res.tx
    lines = []

    if res.verdict == "high_risk":
        lines.append("🚩 HIGH-RISK TRANSACTION — STOP BEFORE YOU SIGN! 🛑🚨")
        lines.append("Whoa — hold off on clicking Sign! This transaction asks for dangerous permissions that wallet drainers use.")
    elif res.verdict == "caution":
        lines.append("🟡 CAUTION — DOUBLE-CHECK BEFORE YOU SIGN 👀🛡️")
        lines.append("Heads up! Something in here couldn't be fully verified or needs an extra look before you approve it.")
    else:
        lines.append("🟢 LOOKS ROUTINE — STILL DOUBLE-CHECK THE AMOUNTS 👀✅")
        lines.append("No classic drainer tricks popped up in the decoded instructions, though no decoder can guarantee safety 100%.")

    lines.append("")
    lines.append("📋 What this transaction asks you to do:")
    for item in res.red_flags[:5]:
        lines.append(f"• 🚩 {item}")
    for item in res.caution_flags[:5]:
        lines.append(f"• 🟡 {item}")
    for item in res.routine_notes[:5]:
        lines.append(f"• ✅ {item}")

    if res.verdict == "high_risk":
        lines.append("")
        lines.append("👉 If you didn't specifically ask for an approval, authority change, or account takeover, close the pop-up right now.")

    lines.append("")
    lines.append("── Technical Details ──")
    lines.append(f"• Format: Solana {tx.tx_version} ({tx.encoding}, {tx.raw_bytes_len:,} bytes)")
    lines.append(f"• Fee Payer: {short(tx.fee_payer, 5) if tx.fee_payer else 'none'}")
    lines.append(f"• Required Signers ({tx.num_required_signatures}): {', '.join(short(s, 4) for s in tx.signers[:4]) or 'none'}")
    lines.append(f"• Writable Static Accounts: {len(tx.writable_accounts)} of {len(tx.static_account_keys)}")
    if tx.address_table_lookups:
        alt_list = ", ".join(short(a.table_key, 4) for a in tx.address_table_lookups[:3])
        lines.append(f"• v0 Address Lookup Tables: {len(tx.address_table_lookups)} unresolved ({alt_list})")
    lines.append(f"• Instructions ({len(tx.instructions)}):")
    for ix in tx.instructions[:8]:
        lines.append(f"  {ix.index}. [{ix.risk.upper()}] {ix.technical}")
    if len(tx.instructions) > 8:
        lines.append(f"  … +{len(tx.instructions) - 8} more instruction(s)")
    if res.simulation_note:
        lines.append(f"• RPC Simulation: {res.simulation_note}")
    lines.append(f"• Checked: {res.checked_at}")
    lines.append("")
    lines.append(NFA_LINE)

    return mask_banned_words("\n".join(lines))[:4000]


def presign_reply(
    raw_text: str,
    simulate: bool = False,
    rpc_url: str = DEFAULT_RPC_URL,
    timeout: float = 10.0,
) -> str:
    """One-call Telegram handler for /presign <unsigned tx>."""
    return format_presign_report(analyze_presign(raw_text, simulate=simulate, rpc_url=rpc_url, timeout=timeout))

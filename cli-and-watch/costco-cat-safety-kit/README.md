# Costco Cat Safety Kit

Offline safety checks for crypto links, meeting invites, wallet addresses, EVM transaction data and leaked secrets.

- **Works offline.** Nothing is uploaded, opened or followed.
- **Zero dependencies.** Pure Python 3.10+ standard library.
- **Never repeats secrets.** If you paste a seed phrase or private key, it says **Stop!** and does not print it.
- Free guides and more tools: **https://costcocat.com**

Part of the [Costco Cat tools](https://github.com/CRYPTOMONEYMIKE/Costco-Cat-tools).

## Install (1 command)

```bash
pip install "git+https://github.com/CRYPTOMONEYMIKE/Costco-Cat-tools.git#subdirectory=costco-cat-safety-kit"
```

Or just run it from a checkout, no install needed:

```bash
cd costco-cat-safety-kit
python3 -m ccat_safety link zoom.us
```

## Quick start (plain English)

**1. Is this link fake?**

```bash
ccat-safety link https://zoom-meeting-update.com
```

It looks for copycat names (like a fake Zoom or Phantom site), look-alike letters from other alphabets, hidden redirects, and disguised number addresses.

**2. Is this meeting invite a trap?**

```bash
ccat-safety meet "Your Zoom audio is out of date. Press Windows + R and paste this command"
```

Fake meeting invites sometimes tell you to "update" Zoom/Teams or to paste a command. Real meeting apps never ask that.

**3. Is this wallet address the right one?**

```bash
ccat-safety address 0xAbC1234567890123456789012345678901234567 --vs 0xabc9999999999999999999999999999999999567
```

Address poisoning = a scammer sends you a tiny transaction from an address that starts and ends like yours, hoping you copy the wrong one. This shows a side-by-side compare with every different letter marked.

**4. What does this transaction let someone do?**

```bash
ccat-safety calldata 0x095ea7b3...
```

It reads the transaction data and warns about **unlimited approve**, **setApprovalForAll** (all your NFTs), **permit**, **transferFrom**, **increaseAllowance** and bad actions hidden inside a **multicall**.

**5. Did I leave a secret in a file?**

```bash
ccat-safety secret-check ./my-project --recursive
cat notes.txt | ccat-safety secret-check
```

It lists the file, line and kind of each possible secret. **It never prints the secret itself.** It only reads; it never changes files.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | OK / nothing suspicious found |
| 1 | CAUTION: needs a closer look |
| 2 | DANGER: strong warning signs (or secrets found by secret-check) |
| 3 | Usage or input error |
| 4 | STOP: the input looked like a seed phrase or private key |

## JSON output

Add --json to any command:

```bash
ccat-safety link phantom-wallet-login.xyz --json
```

## Technical reference

| Command | What it checks |
|---|---|
| link <url-or-text> | Meeting + crypto brand lookalikes (meeting_brands.json from Phase 13B + crypto brand list), embedded official domains (zoom.us.evil.com), dash-for-dot (zoom-us.live), typos, punycode / IDN and mixed-script confusables (skeleton: NFKC/NFKD, Cyrillic/Greek map, leet, rn->m), userinfo @ trick, shorteners, open redirects, shared-hosting roots, risky TLDs, executable downloads, javascript:/data: links, IP literals incl. non-canonical IPv4 (0x7f000001, 127.1, 2130706433, 0177.0.0.1). |
| meet <url-or-text> | Everything link checks, plus message lures: ClickFix (Win+R, paste-and-run, PowerShell/mshta/curl-pipe-sh), fake "update/installer" prompts, download pushes, screen-share asks, seed requests, remote-access tools, podcast/interview setup. |
| address <addr> [--vs <addr2>] | EVM (0x + 40 hex) and Solana (base58, 32 bytes) format, burn/system addresses, known programs, poisoning diff (prefix and suffix match >= 3 with a different middle), visual ^ markers. |
| calldata <0xHex> | ABI decoding of approve, setApprovalForAll, permit (EIP-2612, Permit2, ERC-4494), transferFrom, safeTransferFrom, increaseAllowance, transfer, multicall(bytes[]) and deadline variants (inner calls decoded recursively up to depth 4). Unlimited = amount >= 2^255. |
| secret-check <path-or-stdin> | BIP39 runs (12+ words), 32/64-byte hex keys, base58/base64 64-byte Solana keys, JSON keypair arrays, PEM private keys, xprv, WIF, AWS key ids, Telegram bot tokens, generic key=value secrets. Read-only. |

Links are printed defanged (hxxps://evil[.]com) so they cannot be clicked by accident.

Limits: an offline check cannot know if a brand-new domain is malicious, and "OK" never proves something is safe. Always double-check with the official site.

Not financial advice. Costco Cat is not affiliated with Costco.

## License

MIT

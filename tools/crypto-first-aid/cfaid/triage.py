"""Triage plans (faithful port of crypto-first-aid web src/triage.ts)."""
from .copy import CHAIN_LABEL, INCIDENT_LABEL

CHAINS = ("solana", "ethereum", "base")
INCIDENTS = ("clicked", "signed", "draining", "seed")

REVOKE_CASH = {"label": "Open revoke.cash", "href": "https://revoke.cash"}
PHANTOM = {"label": "Phantom", "href": "https://phantom.com"}
SOLFLARE = {"label": "Solflare", "href": "https://solflare.com"}
CHAINABUSE = {"label": "Chainabuse", "href": "https://www.chainabuse.com"}
IC3 = {"label": "IC3", "href": "https://www.ic3.gov"}


def evidence_step(sid):
    return {
        "id": sid,
        "title": "Save evidence, then report",
        "detail": ("Copy transaction hashes, the scammer address, and the site URL into the incident log below. Use "
                   "that report for an exchange ticket, Chainabuse, IC3, or your own records. Never paste a seed "
                   "phrase or private key."),
        "links": [dict(CHAINABUSE), dict(IC3)],
    }


def scam_step(sid):
    return {
        "id": sid,
        "title": "Ignore paid recovery offers",
        "detail": ("Nobody in DMs can reverse a blockchain transaction. Anyone offering paid recovery, a \u201csync\u201d, "
                   "or a refund after you share a seed is running a second scam."),
    }


def solana_disconnect(sid):
    return {
        "id": sid,
        "title": "Disconnect dApps and revoke delegates",
        "detail": ("In Phantom or Solflare, open Connected Apps and disconnect every site you do not fully trust. Then "
                   "revoke token delegates so a leftover approval cannot keep moving funds."),
        "links": [dict(PHANTOM), dict(SOLFLARE)],
    }


def evm_revoke(sid, chain):
    if chain == "base":
        explorer = ("On Base, confirm the same wallet on revoke.cash (switch the network to Base) and revoke token, "
                    "NFT, and Permit2 allowances.")
    else:
        explorer = ("On Ethereum, open revoke.cash with this wallet and revoke token, NFT, and Permit2 allowances you "
                    "do not recognize.")
    return {
        "id": sid,
        "title": "Revoke malicious approvals on revoke.cash",
        "detail": explorer + " Use only the official site. This kit never connects a wallet for you.",
        "links": [dict(REVOKE_CASH)],
    }


def new_wallet_step(sid, urgent):
    return {
        "id": sid,
        "title": ("Move untouched assets to a brand-new wallet now" if urgent
                  else "Move remaining assets to a brand-new wallet"),
        "detail": ("Create a new wallet on a clean device with a new seed. Send remaining tokens and native coin "
                   "there. NEVER reuse a compromised seed, and never import the old seed into the new wallet."),
    }


def sweeper_step(sid, chain):
    if chain == "solana":
        extra = ("On Solana, a sweeper often empties SOL the moment it arrives, which also blocks later rescue "
                 "transfers.")
    else:
        extra = ("On EVM chains, watch for EIP-7702 delegations or a bot that forwards every incoming transfer in the "
                 "next block.")
    return {
        "id": sid,
        "title": "Check for sweeper bots",
        "detail": "If a small test deposit disappears immediately, stop sending anything else to the old wallet. " + extra,
    }


def clicked_plan(chain):
    if chain == "solana":
        steps = [
            {"id": "c1", "title": "Leave the site and disconnect",
             "detail": "Close the suspicious tab. Do not sign anything else, even a \u201ccancel\u201d or \u201cverify\u201d prompt."},
            solana_disconnect("c2"),
            new_wallet_step("c3", False),
            sweeper_step("c4", chain),
            evidence_step("c5"),
            scam_step("c6"),
        ]
    else:
        steps = [
            {"id": "c1", "title": "Leave the site and disconnect",
             "detail": ("Close the suspicious tab. In your wallet, disconnect the site. Do not sign another prompt, "
                        "including \u201crevoke\u201d pages you reached from the same link.")},
            evm_revoke("c2", chain),
            new_wallet_step("c3", False),
            sweeper_step("c4", chain),
            evidence_step("c5"),
            scam_step("c6"),
        ]
    return {"chain": chain, "incident": "clicked",
            "headline": "%s: suspicious link or wallet connect" % CHAIN_LABEL[chain],
            "urgency": "Slow down. Disconnect first, then revoke, then move funds if anything still looks live.",
            "steps": steps}


def signed_plan(chain):
    if chain == "solana":
        steps = [
            {"id": "s1", "title": "Stop signing",
             "detail": "Reject any further wallet prompts. A second signature will not undo the first one."},
            solana_disconnect("s2"),
            {"id": "s3", "title": "Check recent activity",
             "detail": ("Look at the wallet\u2019s recent transactions. If tokens already moved, treat this as an active "
                        "drain and continue with the rescue steps.")},
            new_wallet_step("s4", False),
            sweeper_step("s5", chain),
            evidence_step("s6"),
            scam_step("s7"),
        ]
    else:
        steps = [
            {"id": "s1", "title": "Stop signing",
             "detail": ("Reject any further wallet prompts. An unknown approval, Permit, or Permit2 signature can be "
                        "used later.")},
            evm_revoke("s2", chain),
            {"id": "s3", "title": "Check recent activity",
             "detail": ("Review token transfers and NFT movements. If assets already left, switch to rescue mode and "
                        "move what remains.")},
            new_wallet_step("s4", False),
            sweeper_step("s5", chain),
            evidence_step("s6"),
            scam_step("s7"),
        ]
    return {"chain": chain, "incident": "signed",
            "headline": "%s: unknown approval or signature" % CHAIN_LABEL[chain],
            "urgency": "Revoke first. Then move remaining assets if the approval already started a drain.",
            "steps": steps}


def draining_plan(chain):
    revoke = solana_disconnect("d3") if chain == "solana" else evm_revoke("d3", chain)
    return {
        "chain": chain,
        "incident": "draining",
        "headline": "%s: funds are leaving right now" % CHAIN_LABEL[chain],
        "urgency": "Act in this order. Rescue remaining assets first, then cut off the drain path.",
        "steps": [
            {"id": "d1", "title": "Use a clean device if you can",
             "detail": ("If this phone or computer opened the scam link, switch to a different device before creating "
                        "the rescue wallet.")},
            new_wallet_step("d2", True),
            revoke,
            {"id": "d4", "title": "Do not top up the old wallet",
             "detail": ("Do not send more SOL, ETH, or tokens to the draining wallet to \u201cpay fees\u201d unless you "
                        "already confirmed a sweeper is not taking every deposit.")},
            sweeper_step("d5", chain),
            evidence_step("d6"),
            scam_step("d7"),
        ],
    }


def seed_plan(chain):
    return {
        "chain": chain,
        "incident": "seed",
        "headline": "%s: seed phrase or private key exposed" % CHAIN_LABEL[chain],
        "urgency": ("Treat the wallet as fully compromised. Revoking approvals is not enough once the seed or key is "
                    "known."),
        "steps": [
            {"id": "k1", "title": "Stop typing the secret anywhere",
             "detail": ("Do not paste the seed or key into this page, a support chat, a \u201crecovery\u201d form, or a "
                        "second wallet import on the same compromised device.")},
            {"id": "k2", "title": "Create a brand-new wallet on a clean device",
             "detail": ("Use a clean device that never saw the exposed seed. Write down the new seed offline. NEVER "
                        "reuse the compromised seed.")},
            {"id": "k3", "title": "Move every remaining asset to the new public address",
             "detail": ("From a wallet app that still holds the old keys, send tokens and native coin to the new "
                        "address as quickly as you can. Then abandon the old wallet.")},
            sweeper_step("k4", chain),
            {"id": "k5", "title": "Assume later deposits will be swept",
             "detail": ("Airdrops, refunds, or exchange withdrawals sent back to the old address can still be taken. "
                        "Update every saved address to the new wallet.")},
            evidence_step("k6"),
            scam_step("k7"),
        ],
    }


def get_triage_plan(chain, incident):
    if incident == "clicked":
        return clicked_plan(chain)
    if incident == "signed":
        return signed_plan(chain)
    if incident == "draining":
        return draining_plan(chain)
    if incident == "seed":
        return seed_plan(chain)
    return None


def all_triage_plans():
    plans = []
    for chain in CHAINS:
        for incident in INCIDENTS:
            plans.append(get_triage_plan(chain, incident))
    return plans


def incident_title(incident):
    return INCIDENT_LABEL[incident]


def progress_label(done, total):
    return "Completed %d of %d" % (done, total)


def progress_percent(done, total):
    if total <= 0:
        return 0
    import math
    # JS Math.round rounds halves up.
    return int(math.floor(min(done, total) / total * 100 + 0.5))

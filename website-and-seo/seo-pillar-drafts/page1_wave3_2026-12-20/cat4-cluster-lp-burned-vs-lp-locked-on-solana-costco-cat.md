---
title: "LP Burned vs LP Locked on Solana: Costco Cat ($CCAT)"
seo_title: "LP Burned vs LP Locked on Solana: Costco Cat ($CCAT)"
meta_description: "Understand the difference between LP burned and LP locked on Solana meme coins, how to verify both on-chain, and why neither guarantees a token is safe. NFA."
focus_keyword: "lp burned vs lp locked"
secondary_keywords: ["is locked liquidity good", "liquidity locked meme coin", "lp burned meaning crypto", "check if liquidity is locked solana"]
slug: lp-burned-vs-lp-locked-on-solana-costco-cat
status: draft
publish: false
wix_status: UNPUBLISHED
excerpt: "Understand the difference between LP burned and LP locked on Solana meme coins, how to verify both on-chain, and why neither guarantees a token is safe. NFA."
canonical: https://www.costcocat.com/post/lp-burned-vs-lp-locked-on-solana-costco-cat
cover_image: 9d1798_19910a3fb3484c078bf6d13975accb01~mv2.jpg
cover_alt: "Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, with gold coins and confetti"
category: "Page 1 push, category 4 (Liquidity locked / LP locked meaning and checks)"
prepared: "Sun Dec 20, 2026, awaiting approval. NOT PUBLISHED."
---

![Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, with gold coins and confetti](https://static.wixstatic.com/media/9d1798_19910a3fb3484c078bf6d13975accb01~mv2.jpg)

# LP Burned vs LP Locked on Solana: Costco Cat ($CCAT)

Before buying a Solana meme coin, one of the first things people check is whether the liquidity pool (LP) is **burned** or **locked**. Both sound reassuring, and scammers love putting "LP LOCKED" or "LP BURNED" in big letters across their website and Telegram group.

Knowing the exact difference between burning LP tokens and locking LP tokens — and knowing what *neither* one protects you from — takes two minutes and can save you from a classic liquidity rug.

Costco Cat ($CCAT) is a community meme coin on Solana and is not affiliated with Costco Wholesale.

## The simple version: burned vs. locked in plain English

Think of a liquidity pool like the cash register at a store. When traders buy or sell a token on a Solana DEX like Raydium, they trade against the SOL and tokens sitting inside that pool. Whoever created the pool gets special receipt tokens called **LP tokens** that act like the key to open the register and pull all the SOL back out.

- **LP Burned** means the creator permanently destroyed the key. The LP tokens were sent to a dead burn address (or burned on-chain) so nobody — not the developer, not an exchange, not anyone — can ever pull that liquidity out.
- **LP Locked** means the creator put the key inside a time-locked vault (a smart contract locker). Nobody can open the vault until the countdown timer expires. Once the timer hits zero, the owner can withdraw the LP tokens and pull the liquidity.

For a beginner-friendly walkthrough of checking pool status first, read [How to Check if Liquidity Is Locked](https://www.costcocat.com/post/how-to-check-if-liquidity-is-locked-costco-cat) and [How to Check Liquidity on Solana](https://www.costcocat.com/post/how-to-check-liquidity-solana-costco-cat).

## Side-by-side comparison

| Feature | LP Burned | LP Locked |
|---|---|---|
| Can the dev withdraw the pool later? | **No — permanent** | **Yes, after the unlock date** |
| Expiration timer to watch? | **None** | **Yes (could be 24 hours or 2 years)** |
| Can a locker contract have fine print? | **No locker involved** | **Yes — always verify the locker and unlock date** |
| Common on Solana meme coins? | **Yes (standard on graduated Pump.fun & Raydium pools)** | **Yes (often used on custom launches or concentrated pools)** |
| Does it stop insider token dumps? | **No** | **No** |

In general, **100% LP burned** is cleaner and simpler for meme coins because there is no future unlock date to worry about. **LP locked** can still be legitimate — especially when a project locks liquidity for a long period or uses a reputable protocol — as long as you verify the actual percentage locked and the real unlock date on-chain.

## 4 traps people miss when they see "LP Burned" or "LP Locked"

A burned or locked liquidity pool only prevents **one** specific scam: the developer pulling the SOL straight out of the liquidity pool. It does **not** make a coin safe by itself. Watch out for these four common traps:

### 1. Only a tiny slice of LP is burned or locked
A scammer can burn 10% of the LP tokens, screenshot the burn transaction, and post "LP BURNED" in Telegram while keeping the other 90% unlocked in their wallet. Always verify that **95% to 100%** of the LP supply is burned or locked, not just a token amount.

### 2. Short lock timers (24 hours to 7 days)
"LP Locked" sounds great until you check the timer and realize it unlocks tomorrow afternoon. A 24-hour or 3-day lock gives a scammer just enough time to show a green padlock icon on trackers while attracting buyers, then pull the pool as soon as the clock runs out.

### 3. Active Mint Authority or Freeze Authority
Even if 100% of the LP is burned forever, an active **Mint Authority** lets the creator print a billion new tokens and sell them into the pool to drain every drop of SOL anyway. An active **Freeze Authority** lets them freeze buyers' wallets so nobody can sell. Always run a [Mint and Freeze Authority Check](https://www.costcocat.com/post/mint-freeze-authority-check-costco-cat-ccat) alongside every LP check.

### 4. Heavy insider supply (bundled or concentrated holders)
If insiders control 40% of the token supply across hidden wallets, they do not need to touch the LP tokens at all. They can simply market-sell their tokens into the pool until the price collapses. That is why you should always pair LP checks with [How to Check Top Holders on Solana](https://www.costcocat.com/post/how-to-check-top-holders-solana-costco-cat) and [How to Spot a Rug Pull on Solana](https://www.costcocat.com/post/how-to-spot-a-rug-pull-solana).

## Technical details: how to verify LP burned vs. LP locked on Solana

Never rely on a screenshot in Telegram or X. Check the live on-chain data yourself:

1. **Check a scanner report first.** Paste the exact Solana mint address into a trusted scanner and inspect the Liquidity section. Our [Solana Rug Checker Guide](https://www.costcocat.com/post/solana-rug-checker-guide-how-to-check-a-token-before-you-buy-costco-cat) walks through how to read scanner flags and spot partial locks before buying.
2. **Verify the LP token holders on Solscan.** For standard Raydium AMM pools, the pool has its own LP mint address. Open the LP mint's **Holders** tab on Solscan. If the LP was truly burned, the circulating LP supply will be near zero (burned via SPL `Burn`) or held by a known burn address. If it is locked, the top holder should be a verified locker program address — not a normal personal wallet.
3. **Check whether the pool is a CLMM (concentrated liquidity) or standard AMM pool.** On Solana, some newer pools use concentrated liquidity NFTs instead of traditional fungible LP tokens. In those pools, burning or locking works differently (the position NFT itself is burned or locked in a locker). Make sure the scanner you use supports that pool type before assuming "0% burned" or "100% locked" is accurate.
4. **Confirm pool depth, not just lock status.** A 100% burned pool that only holds $800 worth of SOL is still extremely fragile — a single modest sell will crash the price. Check both the dollar liquidity depth and the lock/burn status together.
5. **Look for full transparency from the team.** Legitimate projects make verification easy and show their on-chain receipts openly, the way Costco Cat ($CCAT) documents its setup in the [Costco Cat ($CCAT) Transparency Report](https://www.costcocat.com/post/costco-cat-transparency-report-on-chain).

## Quick pre-buy LP checklist

- Is **95%–100%** of the LP burned or locked (not just a small fraction)?
- If locked, is the **unlock date** far enough out and held by a real locker contract?
- Are **Mint Authority** and **Freeze Authority** both revoked?
- Is the **dollar liquidity depth** healthy enough for the token's market cap?
- Did I check **top holders and early bundles** so insiders cannot dump into the pool?

Always verify the exact Solana mint address before you trade. The official Costco Cat ($CCAT) mint address is `EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`.

---

Costco Cat ($CCAT) is a community meme coin on Solana and is not affiliated with Costco Wholesale. Official Telegram: [https://t.me/costcopussycat](https://t.me/costcopussycat).

**NFA:** This guide is for educational and safety purposes only and is not financial advice. Always do your own research and never risk more than you can afford to lose.

---
title: "How to Find the Creator Wallet on Solscan: Costco Cat ($CCAT)"
seo_title: "Find the Creator Wallet on Solscan: Costco Cat ($CCAT)"
meta_description: "Step-by-step guide to finding a Solana token's creator wallet on Solscan, checking their past launches, and spotting red flags before you buy. NFA."
focus_keyword: "how to find creator wallet on solscan"
secondary_keywords: ["find dev wallet solscan", "check token creator solana", "solscan creator address", "how to check dev wallet solana token"]
slug: how-to-find-the-creator-wallet-on-solscan-costco-cat
status: draft
publish: false
wix_status: UNPUBLISHED
excerpt: "Step-by-step guide to finding a Solana token's creator wallet on Solscan, checking their past launches, and spotting red flags before you buy. NFA."
canonical: https://www.costcocat.com/post/how-to-find-the-creator-wallet-on-solscan-costco-cat
cover_image: 9d1798_19910a3fb3484c078bf6d13975accb01~mv2.jpg
cover_alt: "Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, with gold coins and confetti"
category: "Page 1 push, category 5 (Dev wallet checks on Solana meme coins)"
prepared: "Sun Dec 20, 2026, awaiting approval. NOT PUBLISHED."
---

![Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, with gold coins and confetti](https://static.wixstatic.com/media/9d1798_19910a3fb3484c078bf6d13975accb01~mv2.jpg)

# How to Find the Creator Wallet on Solscan: Costco Cat ($CCAT)

Before you buy any Solana meme coin, finding the **creator wallet** (also called the deployer or dev wallet) on Solscan is one of the smartest 60-second checks you can run. The creator wallet's public history shows whether the developer is a repeat rugger who launched twenty dead coins this week, whether they still hold tokens, and where their funding came from.

You do not need any paid subscription or special software to do this. Everything is public on Solscan if you know where to click.

Costco Cat ($CCAT) is a community meme coin on Solana and is not affiliated with Costco Wholesale.

## The simple version: 5 steps to find the creator wallet on Solscan

Follow these five steps in order:

1. **Copy the token's exact Solana mint address.** Do not search Solscan by ticker name alone, because scammers launch fake tokens with the exact same name and logo. If you are unsure, check [How to Confirm You Copied the Full Mint Address](https://www.costcocat.com/post/how-to-confirm-you-copied-the-full-mint-costco-cat).
2. **Paste the mint address into Solscan's search bar** and open the Token page. If the layout looks unfamiliar, our walkthrough on [How to Read a Solscan Token Page](https://www.costcocat.com/post/how-to-read-solscan-token-page-costco-cat) breaks down every box.
3. **Check the "Creator" field in the Overview card.** On most Solana tokens (including Pump.fun and standard SPL launches), Solscan displays a **Creator** address right in the top overview panel. Click that address to open the creator wallet.
4. **If "Creator" is blank or shows a program/launchpad address, check the oldest transaction.** Scroll to the token's **Transactions** or **Transfers** tab, jump to the very first (oldest) transaction when the mint was created, and look at the **Signer / Fee Payer** wallet. That wallet paid to deploy the token.
5. **Inspect the creator wallet's history.** Once you are on the creator's wallet page, check its **Transactions**, **SPL Transfers**, and **Portfolio** tabs to see what else it launched and whether it funded other buyer wallets.

## What to look for once you open the creator wallet

Finding the address is only step one. Here are the five quickest signals to check on the creator wallet page:

### 1. Serial token deployer pattern
Look at the **Transactions** and **Token Accounts** tabs. If this wallet created 10, 30, or 100 different meme coins over the past few weeks and sold all of them within minutes of launch, you are looking at a serial rugger. Walk away immediately.

### 2. Wallet age and funding source
Check the oldest SOL transfer into the creator wallet. A brand-new wallet created ten minutes before launch and funded with a tiny amount of SOL from a mixer or a throwaway address is a common burner setup. Pair this with [How to Check Token Age on Solana](https://www.costcocat.com/post/how-to-check-token-age-on-solana-costco-cat) to see whether the wallet and token were spun up together.

### 3. Does the dev still hold, or did they dump already?
Open the **Portfolio** or **SPL Transfers** tab for the token you are researching. You can see whether the creator wallet bought tokens at launch, still holds a reasonable share, or dumped 100% of their stack on early buyers. For deeper context on interpreting dev holdings and sells, read our full pillar guide: [How to Check a Meme Coin Dev Wallet on Solana](https://www.costcocat.com/post/how-to-check-a-meme-coin-dev-wallet-on-solana-costco-cat).

### 4. Outbound transfers to side wallets
Sometimes a creator sells their visible dev bag (so trackers say "Dev Sold 100%") while quietly sending tokens or SOL to three or five hidden side wallets right before or after launch. Look at **SOL Transfers** and **SPL Transfers** around the launch timestamp to see if the creator funded wallets that now sit in the top holders list. Cross-check with [How to Check Top Holders on Solana](https://www.costcocat.com/post/how-to-check-top-holders-solana-costco-cat).

### 5. Publicly named (doxxed) vs. anonymous developer
An anonymous burner wallet leaves you with zero accountability if things go wrong. A publicly named, accountable developer puts their real reputation on the line. Learn what to verify in [What Does Doxxed Dev Mean in Crypto](https://www.costcocat.com/post/what-does-doxxed-dev-mean-in-crypto) and see an example of public transparency in [Meet the Doxxed Dev Behind Costco Cat ($CCAT)](https://www.costcocat.com/post/meet-the-doxxed-dev-behind-costco-cat).

## Technical details: edge cases on Solscan

Solana launches do not all look identical on a block explorer. Keep these four technical details in mind so you do not misread a wallet:

- **Update Authority vs. Creator:** In Metaplex token metadata, the **Update Authority** can be changed or revoked after launch. The **Creator** or the **Fee Payer** of the `InitializeMint` transaction tells you who actually deployed the token originally.
- **Launchpad factory addresses:** On platforms like Pump.fun or Moonshot, a shared program address handles part of the token creation instruction. Always look at the **Fee Payer / Signer** on the creation transaction — that is the human (or bot) wallet that initiated the launch, not the shared platform program.
- **Multiple creators in metadata:** Some tokens list more than one address in metadata, or set the creator share to 0%. Rely on the actual on-chain creation transaction signer as ground truth.
- **Hop-2 funding trails:** Experienced scammers rarely fund side wallets directly from the deployer anymore. Click the wallet that *funded* the creator wallet (one hop back) and check whether that parent wallet also funded 10 other wallets in the exact same 15-minute window.

## Quick 60-second Solscan creator checklist

- Copied the **exact mint address** (never searched by ticker alone)?
- Found the true **Creator / Fee Payer** from the token overview or oldest transaction?
- Checked for **serial launches** in the creator's history?
- Checked **SOL and SPL transfers** around launch time for hidden side wallets?
- Checked whether the wallet is a **fresh burner** or tied to a transparent, accountable team?

Always double-check the exact contract address before swapping. The official Costco Cat ($CCAT) Solana mint address is `EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`.

---

Costco Cat ($CCAT) is a community meme coin on Solana and is not affiliated with Costco Wholesale. Official Telegram: [https://t.me/costcopussycat](https://t.me/costcopussycat).

**NFA:** This guide is for educational and safety purposes only and is not financial advice. Always do your own research and never risk more than you can afford to lose.

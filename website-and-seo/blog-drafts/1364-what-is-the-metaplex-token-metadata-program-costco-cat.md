---
title: "What Is the Metaplex Token Metadata Program? Costco Cat"
seo_title: "What Is the Metaplex Token Metadata Program? Costco Cat"
meta_description: "The Metaplex Token Metadata program stores names, symbols and links for Solana tokens and NFTs. Learn what it is and why update authority matters. NFA."
focus_keyword: "token metadata program"
slug: what-is-the-metaplex-token-metadata-program-costco-cat
status: draft
publish: false
wix_status: UNPUBLISHED
excerpt: "The Metaplex Token Metadata program stores names, symbols and links for Solana tokens and NFTs. Learn what it is and why update authority matters. NFA."
canonical: https://www.costcocat.com/post/what-is-the-metaplex-token-metadata-program-costco-cat
cover_image: 9d1798_19910a3fb3484c078bf6d13975accb01~mv2.jpg
cover_alt: "Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, with gold coins and confetti"
batch: 2026-11-30 batch 14
---

![Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, with gold coins and confetti](https://static.wixstatic.com/media/9d1798_19910a3fb3484c078bf6d13975accb01~mv2.jpg)

On Solana, a token's mint account holds supply and authorities, but not its name or image. For many tokens and NFTs, that information lives in a separate metadata account managed by the Metaplex Token Metadata program. This guide explains what the Metaplex Token Metadata program is, what it stores, and why update authority matters, with Costco Cat ($CCAT) as the example. Check current docs for details.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

## What it stores

- Name and symbol.
- A URI pointing to off-chain data, such as the image and description.
- Creator information and royalty settings for NFTs.
- An update authority that can change the metadata.
- A flag showing whether the metadata is mutable.

## How it links to a token

The metadata account is a program derived address calculated from the token's mint. Wallets and explorers look it up to show names and images.

## Why update authority matters

If metadata is mutable and an update authority exists, the name, symbol, or image link can be changed later. That is normal for some projects, but it is worth knowing.

## Token-2022 alternative

Token-2022 offers a metadata pointer extension that can store metadata differently. Some newer tokens use that instead.

## For users

1. Names and images can be copied by fake tokens; the mint address is what counts.
2. Check whether metadata is mutable on an explorer.

[Which CCAT Is Costco Cat? How to Verify the Real Contract](https://www.costcocat.com/post/which-ccat-is-costco-cat-verify-contract) shows how to confirm the real token.

## Why token metadata program matters for everyday users

You do not need to be a developer to benefit from knowing how Solana works under the hood. Understanding token metadata program helps you read wallet prompts, make sense of explorer pages, and spot when something looks off. That knowledge makes every swap and transfer calmer.

## How this ties to Costco Cat ($CCAT)

Wallets show the Costco Cat ($CCAT) name from metadata, but the mint address is what matters: **EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH**. [Mint and Freeze Authority Check for Costco Cat ($CCAT)](https://www.costcocat.com/post/mint-freeze-authority-check-costco-cat-ccat) covers authority checks.

Official Costco Cat ($CCAT) updates are posted on costcocat.com and in the [Costco Cat ($CCAT) Telegram](https://t.me/costcopussycat).

**Related guides:** [Why You Need SOL in Your Wallet](https://www.costcocat.com/post/why-you-need-sol-in-your-wallet-costco-cat); [How to Recognize Official Costco Cat ($CCAT) Links](https://www.costcocat.com/post/how-to-recognize-official-costco-cat-links); [Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide](https://www.costcocat.com/post/stay-safe-costco-cat-scam-wallet-safety-guide).

## FAQ

### What does the Token Metadata program store?

Names, symbols, image links, creators, and update authority.

### Can metadata change?

Yes, if it is mutable and an update authority exists.

### Is the name enough to identify a token?

No. Check the mint address.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

**This is not financial advice (NFA). Always do your own research.**

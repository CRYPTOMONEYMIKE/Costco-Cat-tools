---
title: "Metadata Pointer Extension on Solana: Costco Cat ($CCAT)"
seo_title: "Metadata Pointer Extension on Solana: Costco Cat ($CCAT)"
meta_description: "Metadata pointer extension guide: a Token-2022 feature that says where a token's name and symbol data live. How to check it. Costco Cat ($CCAT) guide. NFA."
focus_keyword: "metadata pointer extension"
slug: what-is-the-metadata-pointer-extension-costco-cat
status: draft
publish: false
wix_status: UNPUBLISHED
excerpt: "Metadata pointer extension guide: a Token-2022 feature that says where a token's name and symbol data live. How to check it. Costco Cat ($CCAT) guide. NFA."
canonical: https://www.costcocat.com/post/what-is-the-metadata-pointer-extension-costco-cat
cover_image: 9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg
cover_alt: "Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, surrounded by gold coins"
batch: 2026-11-29 batch 11
---

![Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, surrounded by gold coins](https://static.wixstatic.com/media/9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg)

The metadata pointer extension is a Token-2022 feature that tells wallets and apps which account holds a token's metadata, such as its name, symbol, and image link. Often it points back to the mint itself. This guide explains the metadata pointer extension, why it matters, and how to check it, with Costco Cat ($CCAT) as the example.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

## The basic idea

Older SPL tokens usually stored metadata in a separate Metaplex account. Token-2022 added extensions so metadata can be handled inside the token program:

- **Metadata pointer:** says where the metadata lives.
- **Token metadata:** stores the name, symbol, and URI directly in the mint.

## Why it matters

1. Wallets read it to show the right name and image.
2. Whoever controls the pointer or metadata can change what users see.
3. A token's display name is never proof of identity.

## What to check

- Is the token using Token-2022?
- Where does the pointer point?
- Who holds the metadata update authority?

## Scam angle

Changeable names and images can be used to make a fake token look like a real one, or to rename a token after launch. Always check the mint address, not the name.

## Explorer tips

Explorers show extensions on the token's page; layouts change, so look for an extensions or token info section. [Which CCAT Is Costco Cat? How to Verify the Real Contract](https://www.costcocat.com/post/which-ccat-is-costco-cat-verify-contract) explains why the address matters more than the name.

## Check it yourself

Open a block explorer, paste your own public wallet address, and look for the parts described above. Reading your own activity is safe, needs no connection, and turns the idea into something you can see.

## How this ties to Costco Cat ($CCAT)

Costco Cat ($CCAT) runs on Solana, so these network mechanics sit underneath every $CCAT transfer. You can look up the official contract address, **EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH**, on any Solana explorer.

Official Costco Cat ($CCAT) updates are posted on costcocat.com and in the [Costco Cat ($CCAT) Telegram](https://t.me/costcopussycat).

**Related guides:** [Why You Need SOL in Your Wallet](https://www.costcocat.com/post/why-you-need-sol-in-your-wallet-costco-cat); [How to Recognize Official Costco Cat ($CCAT) Links](https://www.costcocat.com/post/how-to-recognize-official-costco-cat-links); [Stay Safe: Costco Cat ($CCAT) Scam and Wallet Safety Guide](https://www.costcocat.com/post/stay-safe-costco-cat-scam-wallet-safety-guide).

## FAQ

### What is the metadata pointer extension?

A Token-2022 feature showing where metadata lives.

### Can metadata be changed?

Yes, if an update authority exists.

### Does a token name prove identity?

No. Check the mint address.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

**This is not financial advice (NFA). Always do your own research.**

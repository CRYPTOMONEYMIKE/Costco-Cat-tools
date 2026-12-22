# costcocat.com Page 1 SEO Batch 5: 5 New Blog Post Candidates

Prepared by Kepler #2 for Kepler #1 & Mike's review. Drafted Sat Dec 19, 2026 (PT).
Status: DRAFT ONLY. Nothing published, nothing emailed.

## Duplicate check

- Source: https://costcocat.com/sitemap.xml (sitemap index) -> https://www.costcocat.com/blog-posts-sitemap.xml
- Published blog posts in the sitemap on Dec 19, 2026: **102**
- Extra check: the 75 unpublished Wix drafts in /workspace/ccat/unpublished-drafts-inventory-nov21.md (Nov 21, 2026), so a candidate doesn't collide with a draft that hasn't gone live yet.
- Result: none of the 5 proposed slugs or topics below match any of the 102 published slugs or the 75 unpublished draft slugs. Keyword searches for depeg / stablecoin / peg, funding rate, sandwich / MEV, market cap, and honeypot returned 0 hits across both lists.

| # | Proposed slug | In sitemap (102)? | In unpublished drafts (75)? |
|---|---|---|---|
| 1 | what-is-a-stablecoin-depeg-costco-cat | No | No |
| 2 | what-is-a-funding-rate-in-crypto-costco-cat | No | No |
| 3 | what-is-a-sandwich-attack-on-solana-costco-cat | No | No |
| 4 | market-cap-vs-price-meme-coins-costco-cat | No | No |
| 5 | what-is-a-honeypot-token-costco-cat | No | No |

Rules followed: Mike's casual voice, more than 1-2 emojis per post, simple 13-year-old-friendly section up top with the technical detail below, the restricted dev-identity word is not used, rewards rule written as the top 2,000 wallets holding at least 0.005% of supply, no NFT count. The official CA appears in the drafts the same way the live costcocat.com posts use it; remove it if Kepler #1 prefers.

---

## Post 1

- **Target Keyword:** stablecoin depeg (secondary: what is a stablecoin depeg, stablecoin lost peg, USDC depeg)
- **SEO Title:** What Is a Stablecoin Depeg? Costco Cat ($CCAT)
- **Meta Description:** What a stablecoin depeg is, why a coin meant to stay at $1 can slip, and how to check peg health before you trust a "stable" balance. NFA.
- **Proposed URL Slug:** what-is-a-stablecoin-depeg-costco-cat

### Blog post draft

# What Is a Stablecoin Depeg? 💵

Stablecoins are supposed to be the boring part of crypto. One dollar in, one dollar out. Most days that's true. Some days it isn't 😬

This guide explains what a depeg is in plain words first, then gets into the details for anyone who wants them.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

## The simple version 🧒

💵 A stablecoin is a crypto token that tries to stay worth $1.

📉 A **depeg** is when that token stops being worth $1. It might trade at $0.97, or $0.90, or lower.

⚠️ "Stable" means it tries to hold a price. It does not mean it can't lose value.

👀 If you keep money in stablecoins, it pays to know how to check if the peg is holding.

## Why should a meme coin holder care? 🐱

Lots of people park profits in stablecoins between trades. If the stablecoin slips while you're parked there, you lose money without buying anything risky. That's a rude surprise 😕

## The deeper details 🔧

### How stablecoins try to hold $1

Different stablecoins hold their peg in different ways:

- **Fiat-backed:** a company says it holds cash or short-term government debt for each token. Holders trust that they can redeem for real dollars.
- **Crypto-backed:** the token is backed by other crypto locked as collateral, usually more than $1 worth per token, to absorb price swings.
- **Algorithmic or synthetic:** the peg depends on a design, incentives, or hedging strategy instead of plain reserves. These have historically been the most fragile.

### What causes a depeg

- Doubt about the reserves, or news that a big chunk of reserves is stuck somewhere.
- A bank, custodian, or bridge problem that makes redemption harder.
- A design failure in an algorithmic model.
- Thin liquidity on a particular exchange or pool, where one big sell pushes the local price away from $1 even if the wider market is fine.
- A hack or exploit affecting the issuer or a connected protocol.

### Warning vs real depeg

A tiny wobble, like a few tenths of a percent, happens all the time and usually corrects. A bigger gap that lasts, especially alongside bad news, is the thing to take seriously. Our Telegram bot has a read-only command, /pegs, that checks live prices for major stablecoins and flags drift of 0.5% or more as a warning and 1% or more as a depeg alert.

### How to check peg health yourself

1. Look up the stablecoin on a price tracker and compare it to $1.
2. Check more than one venue. A depeg on one pool can be local.
3. Read the issuer's own reserve or attestation page, not a screenshot from a stranger.
4. Look at the date. Old reserve reports don't tell you about today's problem.

### Watch for fake "rescue" offers 🚨

When a stablecoin depegs, fake sites pop up offering to "swap your depegged coins safely" or "protect your funds." Those are a common trick. Never connect your wallet to a rescue site from a DM or an ad, and never share your seed phrase. Official Costco Cat ($CCAT) info lives on costcocat.com.

## FAQ

**Is a stablecoin guaranteed to stay at $1?**
No. It's designed to stay near $1, but depegs have happened before.

**Does a small dip under $1 mean the stablecoin failed?**
Not always. Small, short wobbles are common. A bigger gap that lasts is more serious.

**Can I lose money holding stablecoins?**
Yes. If the peg breaks, or if the issuer has trouble honoring redemptions, the value can drop.

**Where can I ask questions?**
In the official Costco Cat ($CCAT) Telegram.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.
This is not financial advice (NFA). Always do your own research. 🙏

---

## Post 2

- **Target Keyword:** funding rate crypto (secondary: what is a funding rate, perpetual futures funding, negative funding rate)
- **SEO Title:** What Is a Funding Rate in Crypto? Costco Cat ($CCAT)
- **Meta Description:** What a crypto funding rate is, why perpetual futures charge it, what positive or negative funding tells you about crowded trades, and the liquidation risk. NFA.
- **Proposed URL Slug:** what-is-a-funding-rate-in-crypto-costco-cat

### Blog post draft

# What Is a Funding Rate in Crypto? 📊

If you've ever watched crypto Twitter during a big move, you've probably seen someone post "funding is crazy right now" 🤯 Here's what that actually means, simple first, then the nerdy part.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

## The simple version 🧒

📈 Some traders bet on price with **perpetual futures**. These are contracts that let you bet long (price goes up) or short (price goes down), often with leverage.

⚖️ The **funding rate** is a small payment that goes back and forth between the longs and the shorts, so the futures price stays close to the real price.

➕ **Positive funding:** longs pay shorts. More people are betting up, or they're paying more to do it.
➖ **Negative funding:** shorts pay longs. More people are betting down.

🔥 When funding gets very high in one direction, that trade is "crowded." Crowded trades can unwind fast.

## Why should you care if you don't trade futures? 🐱

Because crowded leverage can move prices for everyone. When too many traders are leaning the same way with borrowed money, a small move can force them to close, and that can make the move bigger. Spot holders feel it too 🌊

## The deeper details 🔧

### Why perpetuals need funding

A normal futures contract has an expiry date, and as it gets close the futures price naturally meets the spot price. A perpetual future never expires. Without something to tie it to spot, its price could drift away. Funding is that something.

### How it works

- If the perpetual trades above the spot price, funding is usually positive, and longs pay shorts. That makes holding a long more expensive and encourages selling.
- If the perpetual trades below spot, funding is usually negative, and shorts pay longs.
- Payments happen on a schedule set by each exchange, often every hour or every 8 hours.
- Funding is exchanged between traders. It's not usually a fee the exchange keeps, though check each venue's rules.

### Funding plus open interest

Funding on its own is only half the picture. **Open interest** is the total size of open futures positions. High funding plus rising open interest means a lot of leveraged money is piling into one side. That's the "overcrowded trade" setup.

Our Telegram bot has a read-only command, /funding, that shows live perpetual funding, open interest, and 24h volume from Hyperliquid, either as an overview or for one coin, to help spot overcrowded longs or shorts.

### Liquidations 💥

Leverage means a trader puts up a smaller amount (margin) to control a bigger position. If price moves against them far enough, the exchange closes the position automatically. That's a liquidation. A wave of liquidations on one side can push price hard in the other direction, which is how "short squeezes" and "long flushes" happen.

### What funding does not tell you

- It doesn't predict the next move. Crowded trades can stay crowded for a long time.
- It isn't the same across every exchange.
- It's not a buy or sell signal by itself.

Costco Cat ($CCAT) itself is a spot meme coin on Solana. This guide is general education about how futures markets work.

## FAQ

**Who pays the funding rate?**
When funding is positive, longs pay shorts. When it's negative, shorts pay longs.

**Is high funding bullish or bearish?**
Neither on its own. It shows which side is more crowded and paying more, not what happens next.

**Can funding cost me money if I only hold spot?**
No, spot holders don't pay funding. But leverage unwinds can still move spot prices.

**Where can I ask questions?**
In the official Costco Cat ($CCAT) Telegram.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.
This is not financial advice (NFA). Always do your own research. 🙏

---

## Post 3

- **Target Keyword:** sandwich attack Solana (secondary: what is a sandwich attack crypto, MEV sandwich, slippage sandwich bot)
- **SEO Title:** What Is a Sandwich Attack on Solana? Costco Cat ($CCAT)
- **Meta Description:** What a sandwich attack is on Solana, how bots trade right before and after your swap, why high slippage makes it worse, and how to check if it happened. NFA.
- **Proposed URL Slug:** what-is-a-sandwich-attack-on-solana-costco-cat

### Blog post draft

# What Is a Sandwich Attack on Solana? 🥪

Ever hit swap and got noticeably fewer tokens than the quote showed, even though nothing looked broken? Sometimes the answer is a sandwich 😬

Simple version first, then the technical breakdown.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

## The simple version 🧒

🥪 A **sandwich attack** is when a bot sees your swap coming and trades right before you and right after you.

1️⃣ The bot buys just before your buy. That pushes the price up a little.
2️⃣ Your buy goes through at the slightly worse price.
3️⃣ The bot sells right after you, keeping the difference.

💸 You still get your tokens, just fewer of them than you should have. The bot pockets the gap.

## Why does slippage matter? 🎚️

Slippage is how much worse than the quote you're willing to accept. If your slippage is set high, the bot has more room to push the price against you and still have your trade go through. High slippage is basically an open invitation 🚪

For the basics, see our guides on slippage and price impact:
- What Is Slippage on Solana?
- What Is Price Impact on a Solana Swap?

## The deeper details 🔧

### Where sandwich attacks come from

Sandwich attacks are a type of **MEV** (maximal extractable value): profit made by choosing the order of transactions. On Solana, transactions are ordered by the leader producing each block, and some infrastructure lets searchers submit bundles of transactions in a chosen order. A sandwich bot tries to place its buy right before your swap and its sell right after, in the same block or slot.

### Why some swaps get targeted more

- **High slippage tolerance.** The bigger the allowed price move, the more the bot can extract.
- **Thin liquidity.** Small pools move more on each trade, so the bot's buy moves price more.
- **Large swap size relative to the pool.** Bigger trades create more price impact to exploit.
- **Public visibility of pending trades.** Bots watch for swaps they can profit from.

### How to make yourself a harder target

- Use the lowest slippage that still lets your swap go through, and raise it only if needed.
- Split very large swaps into smaller ones when the pool is thin.
- Some wallets and swap apps offer MEV protection or private transaction routing. Check what your app actually offers.
- Check the pool's liquidity before swapping. See How to Check Liquidity on Solana.

### How to tell if you got sandwiched

1. Find your swap's transaction signature. See How to Find a Transaction Signature.
2. Open it on a Solana explorer and look at the transactions right before and after yours in the same block.
3. Look for the same wallet (or a linked bot wallet) buying the same token just before you and selling just after.
4. Compare the tokens you received with the quote you were shown.

Our Telegram bot has a read-only command, /sandwich, that helps look for this pattern around a swap.

### Sandwich vs other "bad fill" causes

Not every worse-than-expected fill is a sandwich. Price can move normally between quote and execution, price impact can be higher than you thought, or a token's own transfer fee can reduce what arrives. Check those first.

## FAQ

**Does a sandwich attack steal my tokens?**
No. You still receive tokens. You just get fewer than you should have because the price was pushed against you.

**Is a sandwich attack the same as a failed transaction?**
No. A sandwich swap usually succeeds. It just fills at a worse price.

**Does low slippage stop every sandwich?**
It reduces the room a bot has, but it doesn't remove every risk, and slippage set too low can cause failed swaps.

**Where can I ask questions?**
In the official Costco Cat ($CCAT) Telegram.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.
This is not financial advice (NFA). Always do your own research. 🙏

---

## Post 4

- **Target Keyword:** market cap vs price (secondary: market cap vs price crypto, why market cap matters more than price, meme coin market cap)
- **SEO Title:** Market Cap vs Price for Meme Coins: Costco Cat ($CCAT)
- **Meta Description:** Market cap vs price explained simply: why a token priced at a fraction of a cent can be "bigger" than one priced at $1, and how to compare fairly. NFA.
- **Proposed URL Slug:** market-cap-vs-price-meme-coins-costco-cat

### Blog post draft

# Market Cap vs Price: Why a Cheap Coin Isn't Always Cheap 💰

"It's only $0.0001, it can easily go to $1!" 🚀

You've seen that line. We've all seen that line. Here's why it usually doesn't mean what people think 👇

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

## The simple version 🧒

🏷️ **Price** is what one token costs.

🧮 **Market cap** is the price of one token multiplied by how many tokens exist.

🍕 Think of pizza. One pizza cut into 4 slices vs one pizza cut into 1,000 slices. The 1,000-slice pizza has cheaper slices, but it's still one pizza.

So a token at $0.0001 isn't automatically "cheap," and a token at $1 isn't automatically "expensive." You have to look at supply too 👀

## A quick example 🔢

- Coin A costs $1 each, with 1,000,000 tokens. Market cap = $1,000,000.
- Coin B costs $0.0001 each, with 100,000,000,000 tokens. Market cap = $10,000,000.

Coin B's price looks tiny, but Coin B is actually 10 times bigger than Coin A 🤯

## The deeper details 🔧

### The formula

Market cap = token price × circulating supply

Some trackers also show **fully diluted valuation (FDV)**, which uses the total or maximum supply instead of the circulating supply. If a lot of tokens are locked or not yet released, FDV can be much higher than market cap.

### Circulating vs total supply

- **Circulating supply:** tokens currently available in the market.
- **Total supply:** all tokens that exist now, including locked ones.
- **Max supply:** the most that can ever exist, if there's a cap.

Related reading, once published: "What Is Circulating vs Total Supply?" and "What Is Token Supply on Solana?"

### Why "it can go to $1" is misleading

For Coin B above to reach $1, its market cap would need to be $100 billion, because 100 billion tokens × $1 = $100 billion. That's bigger than almost every crypto in existence. The price target sounds small, but the market cap it implies is huge.

A better question is: what market cap would that price mean, and is that realistic?

### Market cap is not the same as money invested

Market cap is the last traded price times supply. It doesn't mean that much money actually went in. A small buy can move the price of a thin pool and make market cap jump, which is why tiny meme coins can show wild market caps for a moment.

### Market cap vs liquidity

Liquidity is how much is actually in the trading pool. A token can show a big market cap with very little liquidity, which makes it hard to sell without crashing the price. Always check both. See How to Check Liquidity on Solana and What Is a Meme Coin Chart guides on costcocat.com.

### How to compare two meme coins fairly

1. Check the market cap, not just the price.
2. Check circulating vs total supply.
3. Check liquidity.
4. Check holder concentration. See How to Check Top Holders on Solana.
5. Verify the contract address before trusting any numbers.

## FAQ

**Is a lower token price better?**
No. Price per token depends on supply. Compare market caps instead.

**Can a coin priced at $0.0001 reach $1?**
Only if its market cap grows to supply × $1, which for very large supplies can be unrealistically huge.

**Is market cap the amount of money in a coin?**
No. It's price × supply based on the last trade, not the total money invested.

**Where can I ask questions?**
In the official Costco Cat ($CCAT) Telegram.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.
This is not financial advice (NFA). Always do your own research. 🙏

---

> Note for Kepler #1: the two supply posts named under "Related reading" in Post 4 are unpublished Wix drafts (both URLs return 404 today), so add those links only after they go live.

## Post 5

- **Target Keyword:** honeypot token (secondary: what is a honeypot in crypto, honeypot scam Solana, can't sell token)
- **SEO Title:** What Is a Honeypot Token in Crypto? Costco Cat ($CCAT)
- **Meta Description:** What a honeypot token is, how a token can let you buy but block you from selling, the warning signs on Solana, and how to check before you buy. NFA.
- **Proposed URL Slug:** what-is-a-honeypot-token-costco-cat

### Blog post draft

# What Is a Honeypot Token in Crypto? 🍯

You buy a token. The chart looks great. You go to sell... and it won't let you 😳

That's the honeypot. Simple version first, then the technical stuff.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.

## The simple version 🧒

🍯 A **honeypot** is a token that lets you buy but stops you from selling, or makes selling so expensive you get almost nothing back.

🪤 It looks sweet. The chart goes up. People post gains. But those gains are stuck.

🚪 The exit is the trap. If you can't sell, the price on the chart doesn't matter.

## Warning signs 🚩

🔒 Selling fails again and again while buys go through fine.
💸 A sell "tax" so high that selling gives back almost nothing.
🧊 Your wallet can't move the token, and others report the same thing.
📣 Heavy hype pushing you to buy fast, before you check anything.

## The deeper details 🔧

### How honeypots work on Solana

Solana honeypots don't all work the same way, but common tricks include:

- **Freeze authority still active.** If the creator kept freeze authority, they can freeze token accounts. A frozen account can't transfer or sell. See Mint & Freeze Authority Check.
- **Transfer hooks or restrictions (Token-2022).** Some Token-2022 extensions let a token program run extra rules on transfers, which can be abused to block sells.
- **Extreme transfer fees.** A token can charge a fee on transfers or sells so large that the seller gets almost nothing.
- **Blacklists or special rules in custom programs.** Less common, but possible when a token uses custom logic.
- **Liquidity tricks.** Liquidity can be pulled or made unusable so sells can't complete.

### How to check before you buy

1. **Verify the contract address** from an official source, character for character.
2. **Check mint and freeze authority** on a Solana explorer. Revoked is safer than active.
3. **Check the token program and extensions.** See if it's a Token-2022 token with transfer fees or hooks.
4. **Read a token safety report** from a checker tool and look for "cannot sell," "freeze," or "high fee" warnings. See How to Read a RugCheck Report and the Solana Rug Checker Guide.
5. **Look at recent sells** on the explorer or chart. If there are buys but almost no successful sells, that's a big warning.
6. **Try a tiny amount first** if you still decide to buy, and confirm you can sell a small piece before adding more.

Our Telegram bot's read-only /scan and /check commands look at authorities, fees, and other token risks, and the Safety Lab Deep Report pulls several checks into one page.

### Honeypot vs rug pull

A rug pull usually means the creators drain the liquidity or dump their supply, and the price collapses. A honeypot lets the price look fine but blocks holders from getting out. Both can cost you everything, but they work differently. See How to Spot a Rug Pull on Solana.

### If you think you're stuck in one

- Don't pay anyone who offers to "unlock" or "recover" your tokens. That's a common follow-up trick.
- Never share your seed phrase.
- Save the transaction signatures and token address for your records.

For Costco Cat ($CCAT), the official contract on Solana is EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH, and its mint and freeze authority are both disabled. Always compare the address character for character with costcocat.com. Under the published rewards rules, $COST rewards go to the top 2,000 wallets holding at least 0.005% of supply, proportional to holdings.

## FAQ

**Can I sell a honeypot token?**
Usually no, or only with a huge loss. That's the point of the trap.

**Does a rising chart mean a token is safe to sell?**
No. Honeypots can show rising charts built from buys while sells fail.

**Is freeze authority the only honeypot method?**
No. Transfer fees, hooks, custom rules, and liquidity tricks can also block or punish sells.

**Where can I ask questions?**
In the official Costco Cat ($CCAT) Telegram.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale.
This is not financial advice (NFA). Always do your own research. 🙏

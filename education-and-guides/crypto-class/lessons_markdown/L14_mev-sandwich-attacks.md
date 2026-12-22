# Lesson 14: 🥪 MEV & sandwich attacks

MEV (maximal extractable value) is profit bots squeeze out by ordering transactions around yours.

The sandwich:
1. A bot sees your swap coming.
2. It buys just before you, pushing the price up.
3. Your buy fills at the worse price, up to your slippage limit.
4. The bot sells right after you for a profit.

You end up paying more than you needed to.

Protect yourself:
• Keep slippage as low as practical.
• Use MEV-protection options when your swap app offers them.
• Avoid big swaps in thin pools.

## Try it

Look up one of your past swaps on Solscan and check the transactions right before and after yours in the same block.

## Quiz

1. In a sandwich attack the bot…
   - A) Buys after you only
   - B) Buys before you and sells after ✅
   - C) Sends you free tokens
   - D) Locks your wallet
   - Why: It wraps your trade: buy before, sell after.

2. What makes you an easier target?
   - A) Low slippage
   - B) High slippage on a thin pool ✅
   - C) A hardware wallet
   - D) Small trades
   - Why: High tolerance leaves room for the bot's profit.

3. A good defense is…
   - A) Max slippage
   - B) Low slippage + MEV protection ✅
   - C) Trading only at night
   - D) Posting your trades
   - Why: Tight slippage and MEV protection shrink the opportunity.

---
Education only. NFA, DYOR. Not affiliated with Costco Wholesale.

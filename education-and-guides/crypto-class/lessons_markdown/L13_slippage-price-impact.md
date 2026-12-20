# Lesson 13: 🎚️ Slippage & price impact

Price impact: how much your own trade moves the price because of the pool size. Bigger trade or smaller pool = bigger impact.

Slippage tolerance: the most extra you'll accept between the quote and the final fill. Set 1% and the swap fails rather than fill more than 1% worse.

• Too low: swaps fail when price moves fast.
• Too high: you can get a bad fill, and bots can take advantage (next lesson: MEV).

Tips: check the price impact before confirming, split big trades in thin pools, and don't leave slippage high by default.

## Try it

In your swap app, open settings and find the slippage setting. Note whether it's on auto or a fixed number.

## Quiz

1. Slippage tolerance is…
   - A) A fee to the dev
   - B) The max worse fill you'll accept ✅
   - C) Your profit target
   - D) The token's tax
   - Why: It caps how far the final price can move from your quote.

2. What causes big price impact?
   - A) Large trade vs a small pool ✅
   - B) Using SOL
   - C) Trading at night
   - D) Low fees
   - Why: The smaller the pool relative to your trade, the bigger the impact.

3. Risk of very high slippage settings?
   - A) Faster swaps only
   - B) Bad fills and bot sandwiches ✅
   - C) Free tokens
   - D) None
   - Why: High tolerance invites worse fills and MEV bots.

---
Education only. NFA, DYOR. Not affiliated with Costco Wholesale.

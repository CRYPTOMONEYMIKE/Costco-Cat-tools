# Lesson 15: 🔑 Mint & freeze authority

Solana tokens can keep special powers:

• Mint authority: can create new tokens out of thin air, diluting everyone.
• Freeze authority: can freeze token accounts so holders can't sell or move their tokens.

If these are revoked (disabled), nobody can ever use them. For a memecoin you usually want both revoked.

Token-2022 tokens can add extensions, like transfer fees or a permanent delegate that can move tokens. Worth checking too.

RugCheck shows these at a glance, and /check flags them for you.

## Try it

Run /check <CA> on any token and look for anything about mint or freeze authority in the result.

## Quiz

1. Mint authority lets someone…
   - A) Freeze wallets
   - B) Create new tokens ✅
   - C) Lock liquidity
   - D) Lower fees
   - Why: It can print more supply and dilute holders.

2. An active freeze authority could…
   - A) Stop holders from selling ✅
   - B) Make price go up
   - C) Refund fees
   - D) Nothing
   - Why: Frozen accounts can't transfer or sell.

3. For a memecoin, you usually want these…
   - A) Active
   - B) Revoked ✅
   - C) Hidden
   - D) Doubled
   - Why: Revoked means nobody can use them.

---
Education only. NFA, DYOR. Not affiliated with Costco Wholesale.

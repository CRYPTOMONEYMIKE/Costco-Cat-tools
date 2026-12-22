# Proposed (not live) How to Buy and FAQ notes

Drafted Wednesday, Nov 11, 2026, from `/workspace/wix/plan/seo_rampup_1030.md`. These are notes for Mike. No live pages were edited.

## How to Buy expansion (post already live)

Live post: https://www.costcocat.com/post/how-to-buy-costco-cat-ccat-on-solana (id `b0405108-5c57-4112-8908-5a0f1f54ddb9`). Backup first if this is ever applied. Re-check the EmberCurve page and mint/freeze at write time. Do not apply without Mike's approval.

Suggested adds, in the existing official-contract flow:

1. **Verify on Solscan before you swap.** After copying the contract `EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH` from costcocat.com, open the Solscan token page yourself and confirm the address character for character. Check mint authority and freeze authority (link the live mint/freeze guide). As of the Nov 11, 2026, about 6:30 PM America/Dawson_Creek (UTC-7) re-check, both were disabled (null). Re-check before publishing any update that states those facts.
2. **What you pay with on Ember.** Add a short "what you need in the wallet" step: SOL for the network fee, plus the token you are swapping from, as shown on the official EmberCurve page. Re-read the live Ember page at apply time and only state what it currently shows. Do not invent a payment-token list.
3. **Troubleshooting.** Wallet will not connect: confirm you are on Solana, you started the connection, and you are on the official site or official How to Buy path, not a DM link. Wrong token: stop and use the Which CCAT guide. Transaction failed: check SOL for the network fee (the new unpublished SOL-fee draft can be linked once Mike publishes it). Slippage: explain what it is and point to the unpublished slippage draft only after that draft is live; until then, do not recommend a slippage number.
4. **FAQ block** on the How to Buy post (proposed questions below, or a subset).
5. **Internal links** to Chart and Token Stats, Token Hub, Wallet Safety, Rug Pull, and Which CCAT if any of those are still missing at apply time.

## Homepage FAQ (Editor; do not publish the homepage from the Editor)

Propose text for Mike. If the homepage cannot be touched, these can be reused later as FAQPage JSON-LD on a blog or feature page via seoData, which would be a separate approved API edit.

**Is Costco Cat ($CCAT) on Binance?**
No. Costco Cat ($CCAT) is a community meme coin on Solana. It is not affiliated with Costco Wholesale, and this site does not list a centralized-exchange listing. Confirm official trading paths on costcocat.com. Re-check listings at apply time so this stays accurate.

**Has Costco Cat ($CCAT) been audited?**
Not yet. The project is open to an audit. An audit would still not make a meme coin risk-free. This is not financial advice (NFA).

**Who is the publicly named lead developer?**
The lead developer is publicly named. Use the official site and official socials to confirm, and do not trust a "dev support" account that DMs first. (Do not use "publicly named" or "KYC" in the public FAQ text.)

**How are rewards paid?**
Rewards are paid in $COST, funded by a 2% tax, and paid by balance. Eligible wallets are the top 2,000 wallets holding at least 0.005% of supply, per EmberCurve. The creator's bag is excluded. A 15% airdrop at graduation is part of the stated design. Rewards are not guaranteed. Do not use the word "snapshot."

**What is mint and freeze authority?**
Mint authority can create new tokens. Freeze authority can freeze tokens in a wallet so they cannot be moved. See the live guide: https://www.costcocat.com/post/mint-freeze-authority-check-costco-cat-ccat. Only state current mint/freeze status after a fresh Solana RPC check.

**How do I know I have the real Costco Cat ($CCAT)?**
The contract is EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH. Compare it character for character with costcocat.com. Guide: https://www.costcocat.com/post/which-ccat-is-costco-cat-verify-contract.

Costco Cat ($CCAT) is a community meme coin and is not affiliated with Costco Wholesale. This is not financial advice (NFA). Always do your own research.

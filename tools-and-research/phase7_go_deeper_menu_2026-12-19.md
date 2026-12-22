# Costco Cat Phase 7 "Go Deeper" menu (proposal only)
Prepared Saturday, Dec 19, 2026, about 4:30 PM PT (UTC-7). Research only: nothing built, posted or deployed.

Checked against BUILD_TRACKER.md (Phases 1–6), tool_ideas_2026-12-18.md and the live command list in /workspace/telegram.

Already live, not re-suggested: /dev, /twins, /check (Token-2022 traps), /link, /wallet v2, /bundle, /watch /unwatch /watchlist /watchset /watchdigest, /watchwallet /unwatchwallet (Phase 5, live), /scan (multi-chain + PNG card), /caller, paper trading, points, referrals, Safety Quiz.
Built, waiting on Mike: Safety Lab + Escape Room (costcocat.com), Kepler #2 audit fixes.

## A. Telegram bot power-ups
1. Dev Funding Trace (/fund <CA>): who sent the creator its SOL, when, and whether that funder also paid the first buyers. Builds on: public Solana RPC + RugCheck creator. Effort: Medium. Inspired by bopzop "Dev Funding" https://x.com/bopzopapp/status/2130101414294683931 and https://x.com/SolBellOrg/status/2130344857960919222
2. Stronger /link with Kepler #2's phishing list (~490k known fake domains, already delivered) + lookalike warning for fake Costco Cat sites. Effort: Quick.
3. Watch Bot dev-sell alerts: DM when the creator or a top holder sells a watched token. Builds on: RugCheck holders + public RPC. Effort: Medium. (Watch Bot v2 listed this as "not yet".)

## B. Viral / shareable community tools
4. Holder Cluster Map card (/map <CA>): cat-branded picture of the biggest holders and which ones are linked. Builds on: RugCheck topHolders + insiderNetworks, Pillow. Effort: Medium. Inspired by AutoCat mini bubblemap https://x.com/autocat_ai/status/2129032794680762486 and Bubblemaps (free) https://jumpbit.io/en/resources/best/holder-maps
5. Caller Receipt Cards: /caller result as a shareable PNG. Builds on: local caller logs + existing scan_card.py. Effort: Quick.
6. Paper-Trade PnL Cards: /paper result as a shareable PNG. Effort: Quick. Inspired by https://x.com/LaunchWithShip/status/2115742777241939986
7. Daily "Launch Check" report: how many of today's new Solana launches had bundled launches or repeat creators. Builds on: RugCheck new_tokens + /bundle + /dev. Effort: Medium. Inspired by @SolanaScann daily bundle report.

## C. Web / Mini App / extension
8. Telegram Mini App for Safety Lab + Escape Room: opens inside Telegram with one tap. Effort: Medium once pages are hosted.
9. Costco Cat Safety Browser Extension: warns on known fake sites and adds a one-click /scan on DexScreener/pump.fun pages. Needs: Chrome Web Store developer account (one-time US$5 fee, Mike's decision). Effort: Deeper. Inspired by GoPlus/Pocket Universe style extensions.

## D. Deeper on-chain intelligence
10. Address Poisoning Check (/poison <public wallet>): finds lookalike addresses that sent dust. Builds on: public Solana RPC. Effort: Medium. Inspired by Poison Check https://poisoncheck.fun/ and SolShield https://x.com/usesolshield/status/2131705637633745251
11. Sell & Exit Check (/exit <CA>): can it be sold, how much a sale moves the price, bonding-curve progress for launchpad coins. Builds on: Jupiter quote API (free), GeckoTerminal. Effort: Medium. Inspired by CoinLens sell simulation and Septim bonding-curve simulator https://septimlabs.com/tools/pumpfun-bonding/
12. Fresh-Wallet Radar (/fresh <CA>): how many top holders are brand-new wallets funded just before launch. Builds on: RugCheck topHolders + public RPC. Effort: Deeper (RPC rate limits). Inspired by https://x.com/Dan1ro0/status/2129315588657082676

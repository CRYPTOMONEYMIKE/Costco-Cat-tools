# Could this go into the Solana perps & prediction markets hackathon?

Source: Solana post https://x.com/solana/status/2127781103926952198 (Dec 1, 2026, 8:05 AM PT) and the official page
https://hackathons.solana.com/hackathons/perps-and-prediction-markets (checked Dec 1, 2026).

**Facts**: runs Dec 1 to Dec 8; **submissions close Tue Dec 8, 4:00 PM ET (2:00 PM PT)**; judging through Dec 15.
$50,000 main track (six places, $9,900 down to $7,100) + $1,000 PREDICT "best use of the pm-AMM" bounty. Phoenix, World and
Solflare are on the judging panel. Individuals or teams, one submission per team, work must be built during the hackathon
(a new feature on an existing project counts). Judges ask: could this be a real product people would use, with a working
end-to-end demo, a reason it belongs on Solana, and good execution. Prediction-market ideas listed: new market designs, AMMs,
resolution and oracles, tools for creating markets. At the time of reading: ~1,168 registered, 27 submissions.

**As built: not eligible.** It is off-chain (SQLite + Telegram), has no Solana program, no wallet, no tokens. That is deliberate
(points-only, Canada/BC rules). The PREDICT bounty needs a pm-AMM as the core and on-chain traction numbers, so it doesn't fit either.

**What an entry would need** (honest estimate: roughly 4 to 6 focused build days, and it needs a human who can run Solana tooling):
1. An on-chain program (Anchor/Rust): market account, outcome vaults, create/predict/close/resolve, parimutuel payout math
   (the `split_pool` logic ports directly), tests on a local validator. Deploy to **devnet only**.
2. A wallet-connect front end (Solflare etc.) or a Telegram mini app, plus a short demo video and a public repo.
3. A real resolution story (oracle or a committee with source links; the current "admin + source link + void" flow is the seed of this),
   and something that sets it apart: for example **Telegram-native market creation and resolution tooling for communities**.
4. Judges weight real users: get the Costco Cat group (and other groups) predicting on devnet during the week.
5. A clear "why Solana" paragraph and a submission written up by Dec 8, 2:00 PM PT.

**Blockers and guardrails**
- Mike's standing rules: no wallets, no tokens, never touch keys, safest option with money or crypto. An on-chain build needs a
  deploy keypair and wallets for testers. Only workable as devnet-only with worthless test funds, with a human holding any keys. The agent should not create or hold wallets.
- Canada/BC: nothing real-money, no mainnet, no prizes tied to user outcomes in the group. Anything beyond devnet play money needs legal review first.
- Tight timeline (7 days, deadline mid-afternoon Dec 8 PT) with >1,000 registered builders, so odds are low without a distinctive angle.
- Cost: a real build is much bigger than this bot (a large share of a weekly allowance).

**Recommendation:** don't enter on the current bot. If Mike wants a shot, the cheapest credible route is a devnet-only, community-
resolution tooling entry with a human handling keys, decided by about Dec 3 to leave time. Otherwise keep this as the engagement tool and
revisit for the next Solana hackathon.

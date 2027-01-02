# Costco Cat Exit Ladder

Interactive position-sizing, take-profit ladder, and rug-survival planner for memecoin trades.

The calculator is read-only. It does not connect a wallet, and the core math runs offline. Optional live lookup reads DexScreener and Jupiter from the browser.

## Scripts

```bash
npm install
npm test
npm run build
npm run dev
```

## What it calculates

- Position size from bankroll, risk percent or max-loss dollars, and either a stop-loss or 100% rug-zero mode
- Round-trip fee drag from bot fee, DEX slippage, and priority / Jito tips
- Take-profit rungs with net proceeds, cumulative cash back, and the house-money milestone
- Drawdown recovery and how many full rugs the bankroll can absorb at the current size

Planning tool only. Not financial advice. Not affiliated with Costco Wholesale.

import { useEffect, useMemo, useState } from "react";
import { compareSellVsUnstake } from "./lib/exitCalc";
import { formatBps, formatPct, formatSol, formatUsd, shortAddr, solscanAccount } from "./lib/format";
import { inspectCustomAddress, loadDashboard, type TokenCheck } from "./lib/inspect";
import { inspectSecretInput } from "./lib/secretGuard";

function badgeClass(kind: TokenCheck["verdict"]["kind"]): string {
  return `badge ${kind}`;
}

export default function App() {
  const [rows, setRows] = useState<TokenCheck[]>([]);
  const [selectedMint, setSelectedMint] = useState<string>("J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn");
  const [custom, setCustom] = useState<TokenCheck | null>(null);
  const [query, setQuery] = useState("");
  const [amount, setAmount] = useState("10");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);

  async function refresh() {
    setLoading(true);
    setError(null);
    try {
      const next = await loadDashboard();
      setRows(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load live LST data.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  const selected = useMemo(() => {
    if (custom && custom.mint === selectedMint) return custom;
    return rows.find((row) => row.mint === selectedMint) ?? custom ?? rows[0] ?? null;
  }, [rows, selectedMint, custom]);

  async function onLookup() {
    setLookupError(null);
    const guard = inspectSecretInput(query);
    if (guard.blocked) {
      setLookupError(guard.reason);
      return;
    }
    try {
      const result = await inspectCustomAddress(query);
      setCustom(result);
      setSelectedMint(result.mint);
    } catch (err) {
      setLookupError(err instanceof Error ? err.message : "Lookup failed.");
    }
  }

  const calc = useMemo(() => {
    if (!selected?.marketSolPerLst || !selected.fairSolPerLst || !selected.solUsd) return null;
    const parsed = Number(amount);
    if (!(parsed > 0)) return null;
    try {
      return compareSellVsUnstake({
        amount: parsed,
        marketSolPerLst: selected.marketSolPerLst,
        fairSolPerLst: selected.fairSolPerLst,
        solUsd: selected.solUsd,
        withdrawalFeeFraction: selected.withdrawalFeeFraction,
      });
    } catch {
      return null;
    }
  }, [amount, selected]);

  return (
    <div className="page">
      <header className="hero">
        <p className="kicker">Costco Cat community · read-only Solana helper</p>
        <h1>LST Depeg & Exit Check</h1>
        <p className="subtitle">Is My Staked SOL Token Worth What It Should Be?</p>
        <p>
          Friendly warehouse check for everyday holders. We compare the live market price of a liquid
          staking token with the SOL it can actually redeem on-chain. No wallet connect. No signing.
          Just public numbers.
        </p>
        <div className="pills">
          <span className="pill">Read-only</span>
          <span className="pill">No wallet buttons</span>
          <span className="pill">Secret-Input Guard on</span>
        </div>
      </header>

      <section className="card">
        <h2>The 13-year-old version</h2>
        <p className="kid">
          When you stake SOL, some apps give you a receipt token such as JitoSOL or bSOL. That receipt
          slowly becomes worth more SOL because staking pays rewards. The fair price is “how much SOL
          is sitting behind one receipt.” The market price is “what traders will pay right now.” If
          those two numbers drift far apart, people call it a depeg. This page shows both numbers and
          helps you choose between selling today or waiting about 2–3 days to unstake.
        </p>
      </section>

      <section className="card">
        <div className="toolbar">
          <div>
            <h2>Live LST dashboard</h2>
            <p className="muted">
              Fair value comes from the stake pool account. Market price comes from Jupiter. Tap a
              token for the deep check.
            </p>
          </div>
          <button type="button" onClick={() => void refresh()} disabled={loading}>
            {loading ? "Refreshing…" : "Refresh live data"}
          </button>
        </div>
        {error ? <p className="error">{error}</p> : null}
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Token</th>
                <th>Market</th>
                <th>Fair value</th>
                <th>Spread</th>
                <th>Verdict</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.mint}>
                  <td>
                    <button
                      type="button"
                      className="secondary"
                      onClick={() => {
                        setCustom(null);
                        setSelectedMint(row.mint);
                      }}
                    >
                      {row.symbol}
                    </button>
                    <div className="muted">{row.name}</div>
                  </td>
                  <td>{formatSol(row.marketSolPerLst, 6)}</td>
                  <td>{row.fairSolPerLst ? formatSol(row.fairSolPerLst, 6) : "Market only"}</td>
                  <td>{row.spread ? formatPct(row.spread.spreadPct) : "—"}</td>
                  <td>
                    <span className={badgeClass(row.verdict.kind)}>{row.verdict.badge}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card lookup">
        <h2>Check a custom mint or stake pool</h2>
        <p className="muted">
          Paste a public address only. Seed phrases and private keys are rejected before any network
          request.
        </p>
        <div className="lookup-row">
          <input
            type="text"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="SPL Stake Pool address or LST mint"
            autoComplete="off"
            spellCheck={false}
          />
          <button type="button" onClick={() => void onLookup()}>
            Inspect
          </button>
        </div>
        {lookupError ? <p className="error">{lookupError}</p> : null}
      </section>

      {selected ? (
        <section className="card">
          <h2>
            Deep check: {selected.symbol}
          </h2>
          <p>
            <span className={badgeClass(selected.verdict.kind)}>{selected.verdict.badge}</span>
          </p>
          <p className="kid">{selected.verdict.kidExplain}</p>
          <p>{selected.verdict.headline}</p>
          <p className="muted">{selected.notes}</p>

          <div className="grid-2">
            <div className="stat">
              Market price
              <strong>{formatSol(selected.marketSolPerLst, 6)}</strong>
              <span className="muted">{formatUsd(selected.lstUsd)} per token</span>
            </div>
            <div className="stat">
              On-chain fair value
              <strong>{selected.fairSolPerLst ? formatSol(selected.fairSolPerLst, 6) : "Not available"}</strong>
              <span className="muted">SOL per 1 LST</span>
            </div>
            <div className="stat">
              Spread
              <strong>{selected.spread ? formatPct(selected.spread.spreadPct) : "—"}</strong>
              <span className="muted">{selected.spread ? formatBps(selected.spread.spreadBps) : "No fair-value comparison"}</span>
            </div>
            <div className="stat">
              SOL USD
              <strong>{formatUsd(selected.solUsd)}</strong>
              <span className="muted">Checked {selected.checkedAtUtc}</span>
            </div>
          </div>

          {selected.fairSolPerLst && selected.marketSolPerLst ? (
            <div className="card">
              <h3>Sell now vs unstake</h3>
              <p className="muted">
                Type how many tokens you hold. Example: 10 {selected.symbol}. Instant swap uses the
                market price. Delayed unstake uses on-chain fair value and usually takes about 2–3
                days, or one epoch.
              </p>
              <div className="lookup-row">
                <input
                  type="number"
                  min="0"
                  step="any"
                  value={amount}
                  onChange={(event) => setAmount(event.target.value)}
                />
              </div>
              {calc ? (
                <div className="grid-2">
                  <div className="stat">
                    Sell now on a DEX
                    <strong>{formatSol(calc.sellSol, 6)}</strong>
                    <span className="muted">
                      About {formatUsd(calc.sellUsd)} today. Difference vs fair value:{" "}
                      {formatSol(calc.sellMinusFairSol, 6)} ({formatUsd(calc.sellMinusFairUsd)}).
                    </span>
                  </div>
                  <div className="stat">
                    Delayed unstake
                    <strong>{formatSol(calc.unstakeSol, 6)}</strong>
                    <span className="muted">
                      About {formatUsd(calc.unstakeUsd)} after the wait. {selected.withdrawalFeeLabel}
                    </span>
                  </div>
                </div>
              ) : (
                <p className="muted">Enter a token amount greater than zero.</p>
              )}
              {calc ? <p className="kid">{calc.takeaway}</p> : null}
            </div>
          ) : (
            <p className="muted">
              Sell vs unstake needs both a market price and an on-chain fair value. {selected.notes}
            </p>
          )}

          <h3>Technical Forensics</h3>
          <div className="forensics">
            <div>
              <span>Token</span>
              <span>
                {selected.symbol} · {selected.name}
              </span>
            </div>
            <div>
              <span>Mint</span>
              <span>
                <a href={solscanAccount(selected.mint)} target="_blank" rel="noreferrer">
                  {selected.mint}
                </a>
              </span>
            </div>
            <div>
              <span>Pool / state</span>
              <span>
                {selected.sourceAccount ? (
                  <a href={solscanAccount(selected.sourceAccount)} target="_blank" rel="noreferrer">
                    {selected.sourceAccount}
                  </a>
                ) : (
                  "No SPL Stake Pool account for this token"
                )}
              </span>
            </div>
            <div>
              <span>total_lamports</span>
              <span>{selected.totalLamports ?? "—"}</span>
            </div>
            <div>
              <span>pool_token_supply</span>
              <span>{selected.poolTokenSupply ?? selected.msolSupply ?? "—"}</span>
            </div>
            <div>
              <span>msol_price raw</span>
              <span>{selected.marinadePriceRaw ?? "—"}</span>
            </div>
            <div>
              <span>Market SOL ratio</span>
              <span>{selected.marketSolPerLst ?? "—"}</span>
            </div>
            <div>
              <span>Fair SOL ratio</span>
              <span>{selected.fairSolPerLst ?? "—"}</span>
            </div>
            <div>
              <span>Spread</span>
              <span>
                {selected.spread
                  ? `${selected.spread.spreadPct} % / ${selected.spread.spreadBps} bps`
                  : "—"}
              </span>
            </div>
            <div>
              <span>Epoch</span>
              <span>
                pool {selected.lastUpdateEpoch ?? "—"} · current {selected.currentEpoch ?? "—"}
              </span>
            </div>
            <div>
              <span>Timestamp UTC</span>
              <span>{selected.checkedAtUtc}</span>
            </div>
            <div>
              <span>Short mint</span>
              <span>{shortAddr(selected.mint)}</span>
            </div>
          </div>
        </section>
      ) : null}

      <p className="footer">
        Built for the Costco Cat community. This page reads public Solana and Jupiter data only. It
        cannot move funds, and it will refuse secret wallet material.
      </p>
    </div>
  );
}



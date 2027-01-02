"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { isSolanaPubkey } from "@/lib/base58";
import { downloadVerdictPng, drawVerdictCard } from "@/lib/card";
import { SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM } from "@/lib/constants";
import { DEMO_ORDER, DEMO_WALLETS, demoReport, type DemoId } from "@/lib/demos";
import { checkReclaimUrl, type UrlCheckResult } from "@/lib/phishing";
import { fetchMintPrices, fetchSolUsd, type SolPrice } from "@/lib/price";
import { buildRentReport, formatSol, formatUsd, parseRpcTokenAccounts, type RentReport } from "@/lib/rent";
import { scanWalletAccounts } from "@/lib/rpc";
import { detectSecret, SECRET_STOP_MESSAGE } from "@/lib/secret-guard";
import { buildSummary } from "@/lib/summary";

type Status = "idle" | "scanning" | "ready" | "error";

function shortAddr(value: string): string {
  if (value.length < 12) return value;
  return `${value.slice(0, 4)}…${value.slice(-4)}`;
}

export function RentApp() {
  const [walletInput, setWalletInput] = useState("");
  const [urlInput, setUrlInput] = useState("");
  const [secretStop, setSecretStop] = useState(false);
  const [status, setStatus] = useState<Status>("idle");
  const [statusText, setStatusText] = useState("Paste a public wallet address, or load a demo wallet.");
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<RentReport | null>(null);
  const [walletLabel, setWalletLabel] = useState("");
  const [demoId, setDemoId] = useState<DemoId | null>(null);
  const [solPrice, setSolPrice] = useState<SolPrice | null>(null);
  const [balanceSol, setBalanceSol] = useState<number | null>(null);
  const [token2022Note, setToken2022Note] = useState<string | null>(null);
  const [urlResult, setUrlResult] = useState<UrlCheckResult | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const summary = useMemo(() => {
    if (!report) return null;
    return buildSummary(report, demoId ? { demoName: DEMO_WALLETS[demoId].name } : undefined);
  }, [report, demoId]);

  useEffect(() => {
    if (!report || !canvasRef.current) return;
    drawVerdictCard(canvasRef.current, { report, walletLabel });
  }, [report, walletLabel]);

  function guardSecret(value: string, clear: () => void): boolean {
    const detection = detectSecret(value);
    if (!detection.secret) return false;
    clear();
    setSecretStop(true);
    setReport(null);
    setStatus("idle");
    setStatusText("Secret paste blocked. The field was cleared and nothing was sent.");
    return true;
  }

  function onWalletChange(value: string) {
    if (guardSecret(value, () => setWalletInput(""))) return;
    setWalletInput(value);
    setSecretStop(false);
  }

  function onUrlChange(value: string) {
    if (guardSecret(value, () => setUrlInput(""))) return;
    setUrlInput(value);
    setSecretStop(false);
  }

  async function loadDemo(id: DemoId) {
    abortRef.current?.abort();
    const demo = DEMO_WALLETS[id];
    setDemoId(id);
    setWalletInput(demo.address);
    setSecretStop(false);
    setError(null);
    setToken2022Note(null);
    setStatus("scanning");
    setStatusText(`Loading the ${demo.name} demo…`);
    const price = await fetchSolUsd();
    const next = demoReport(id, price.usd);
    setSolPrice(price);
    setReport(next);
    setWalletLabel(`${demo.name} (demo)`);
    setBalanceSol(demo.solBalanceLamports / 1_000_000_000);
    setStatus("ready");
    setStatusText(`${demo.name} demo loaded. No network scan was needed.`);
  }

  async function scanLive() {
    if (guardSecret(walletInput, () => setWalletInput(""))) return;
    const owner = walletInput.trim();
    if (!isSolanaPubkey(owner)) {
      setError("Enter a public Solana wallet address. Do not paste a seed phrase or private key.");
      setStatus("error");
      setStatusText("That is not a public wallet address.");
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setDemoId(null);
    setError(null);
    setToken2022Note(null);
    setStatus("scanning");
    setStatusText("Scanning SPL Token and Token-2022 accounts…");

    try {
      const [scan, price] = await Promise.all([
        scanWalletAccounts(owner, { signal: controller.signal }),
        fetchSolUsd(fetch, controller.signal),
      ]);
      const splValue = (scan.spl as { value?: unknown })?.value;
      const t22Value = (scan.token2022 as { value?: unknown })?.value;
      const accounts = [
        ...parseRpcTokenAccounts(splValue, SPL_TOKEN_PROGRAM),
        ...parseRpcTokenAccounts(t22Value, TOKEN_2022_PROGRAM),
      ];
      const pricedMints = accounts.filter((account) => account.amount !== "0").map((account) => account.mint);
      const mintPrices = await fetchMintPrices(pricedMints, fetch, controller.signal);
      const next = buildRentReport(accounts, price.usd, mintPrices);
      setSolPrice(price);
      setReport(next);
      setWalletLabel(shortAddr(owner));
      setBalanceSol(scan.balanceLamports / 1_000_000_000);
      setToken2022Note(scan.token2022Error);
      setStatus("ready");
      setStatusText("Scan finished. This page stayed read-only.");
    } catch (err) {
      if (controller.signal.aborted) return;
      const message = err instanceof Error ? err.message : "Scan failed.";
      setError(message);
      setStatus("error");
      setStatusText("The scan could not finish.");
    }
  }

  function checkUrl() {
    if (guardSecret(urlInput, () => setUrlInput(""))) return;
    setUrlResult(checkReclaimUrl(urlInput));
  }

  function exportCard() {
    if (!report || !canvasRef.current) return;
    drawVerdictCard(canvasRef.current, { report, walletLabel });
    downloadVerdictPng(canvasRef.current);
  }

  return (
    <>
      <header>
        <h1>Costco Cat Rent Reclaim</h1>
        <p>See empty Solana token accounts and locked rent from a public address.</p>
        <div className="badge">100% Read-Only • Never Connects Your Wallet</div>
      </header>
      <main>
        {secretStop ? (
          <div className="stop" role="alert">
            <strong>STOP</strong>
            {SECRET_STOP_MESSAGE}
          </div>
        ) : null}

        <p className="privacy">
          Paste only a public wallet address. If a seed phrase, JSON keypair, or private key is pasted, it is erased
          immediately and is not sent over the network.
        </p>

        <section className="panel" aria-labelledby="scan-heading">
          <h2 id="scan-heading">Wallet rent scanner</h2>
          <p className="hint">
            Scans SPL Token and Token-2022 accounts. Empty accounts can often be closed so the rent deposit returns to
            the wallet. Frozen accounts cannot be closed.
          </p>
          <label htmlFor="wallet">Public wallet address</label>
          <input
            id="wallet"
            type="text"
            autoComplete="off"
            spellCheck={false}
            value={walletInput}
            onChange={(event) => onWalletChange(event.target.value)}
            onPaste={(event) => {
              const text = event.clipboardData.getData("text");
              if (detectSecret(text).secret) {
                event.preventDefault();
                setWalletInput("");
                setSecretStop(true);
                setReport(null);
                setStatusText("Secret paste blocked. The field was cleared and nothing was sent.");
              }
            }}
            placeholder="Public Solana address"
          />
          <div className="actions">
            <button className="go" type="button" onClick={() => void scanLive()}>
              Scan wallet
            </button>
            <button
              type="button"
              onClick={() => {
                abortRef.current?.abort();
                setWalletInput("");
                setReport(null);
                setDemoId(null);
                setError(null);
                setStatus("idle");
                setStatusText("Cleared.");
              }}
            >
              Clear
            </button>
          </div>
          <div className="demos" role="group" aria-label="Demo wallets">
            {DEMO_ORDER.map((id) => (
              <button
                key={id}
                type="button"
                aria-pressed={demoId === id}
                onClick={() => void loadDemo(id)}
              >
                {DEMO_WALLETS[id].name}
              </button>
            ))}
          </div>
          <ul className="list">
            {DEMO_ORDER.map((id) => (
              <li key={id}>
                <b>{DEMO_WALLETS[id].name}.</b> {DEMO_WALLETS[id].blurb}
              </li>
            ))}
          </ul>
        </section>

        <p role="status">{statusText}</p>
        {error ? <p className="stop" role="alert">{error}</p> : null}
        {token2022Note ? (
          <p className="panel">Token-2022 scan note: {token2022Note}. SPL results are still shown.</p>
        ) : null}

        {report && summary ? (
          <section className="result" aria-labelledby="summary-heading">
            <h2 id="summary-heading">Top summary</h2>
            <p className="headline">{summary.headline}</p>
            <p className="detail">{summary.detail}</p>
            <div className="stats">
              <div className="stat">
                <b>{report.emptyCloseable.length}</b>
                <span>Empty accounts ready to close</span>
              </div>
              <div className="stat">
                <b>{formatSol(report.recoverableLamports, 6)} SOL</b>
                <span>Recoverable rent ({formatUsd(report.recoverableUsd)})</span>
              </div>
              <div className="stat">
                <b>
                  {report.splEmptyCloseable} / {report.token2022EmptyCloseable}
                </b>
                <span>SPL Token / Token-2022 empty</span>
              </div>
              <div className="stat">
                <b>{report.frozenCount}</b>
                <span>Frozen accounts that cannot be closed</span>
              </div>
              <div className="stat">
                <b>{report.dustCount}</b>
                <span>Dust accounts that need a burn first</span>
              </div>
              <div className="stat">
                <b>{balanceSol === null ? "—" : `${balanceSol.toFixed(4)} SOL`}</b>
                <span>
                  Wallet SOL balance
                  {solPrice
                    ? ` · SOL ${formatUsd(solPrice.usd)}${solPrice.source === "fallback" ? " (fallback price)" : ""}`
                    : ""}
                </span>
              </div>
            </div>

            {report.frozenEmpty.length > 0 ? (
              <div>
                <h2>Frozen empty accounts</h2>
                <p className="hint">
                  These accounts have a zero token balance, but the mint froze them. A close instruction will fail until
                  the freeze authority thaws the account. Do not trust a site that asks you to connect a wallet or pay a
                  fee to “unfreeze” it.
                </p>
                <ul className="list">
                  {report.frozenEmpty.slice(0, 8).map((account) => (
                    <li key={account.pubkey}>
                      {shortAddr(account.pubkey)} · mint {shortAddr(account.mint)} · {account.program}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {report.dust.length > 0 ? (
              <div>
                <h2>Dust accounts</h2>
                <p className="hint">
                  These accounts still hold a tiny balance, under $0.50 or a leftover crumb. They are not empty yet. A
                  burn is required before the account can be closed. Burning is permanent.
                </p>
                <ul className="list">
                  {report.dust.slice(0, 8).map((account) => (
                    <li key={account.pubkey}>
                      {shortAddr(account.pubkey)} · {account.uiAmount} tokens
                      {account.usdValue !== null ? ` · ${formatUsd(account.usdValue)}` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {report.held.length > 0 ? (
              <div>
                <h2>Accounts that still hold tokens</h2>
                <p className="hint">Do not close an account that still holds tokens you want to keep.</p>
                <ul className="list">
                  {report.held.slice(0, 6).map((account) => (
                    <li key={account.pubkey}>
                      {shortAddr(account.pubkey)} · {account.uiAmount} tokens
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            <details className="tech">
              <summary>Technical breakdown</summary>
              <pre>
                {JSON.stringify(
                  {
                    emptyCloseable: report.emptyCloseable.length,
                    splEmptyCloseable: report.splEmptyCloseable,
                    token2022EmptyCloseable: report.token2022EmptyCloseable,
                    frozenEmpty: report.frozenEmpty.length,
                    frozenWithBalance: report.frozenWithBalance.length,
                    dust: report.dustCount,
                    held: report.held.length,
                    recoverableLamports: report.recoverableLamports,
                    recoverableSol: report.recoverableSol,
                    solUsd: solPrice?.usd ?? null,
                    priceSource: solPrice?.source ?? null,
                  },
                  null,
                  2,
                )}
              </pre>
            </details>

            <div className="actions">
              <button className="go" type="button" onClick={exportCard}>
                Download verdict card PNG
              </button>
            </div>
            <canvas ref={canvasRef} className="card" width={1200} height={675} aria-label="Verdict card preview" />
          </section>
        ) : null}

        <section className="panel" aria-labelledby="url-heading">
          <h2 id="url-heading">Fake-incinerator URL checker</h2>
          <p className="hint">
            Paste a “reclaim SOL” or incinerator link from a Telegram DM, X reply, or ad. The checker looks for
            lookalike domains, punycode, homoglyphs, suspicious endings, and fake claim-rent subdomains.
          </p>
          <label htmlFor="reclaim-url">Reclaim or incinerator URL</label>
          <input
            id="reclaim-url"
            type="text"
            autoComplete="off"
            spellCheck={false}
            value={urlInput}
            onChange={(event) => onUrlChange(event.target.value)}
            onPaste={(event) => {
              const text = event.clipboardData.getData("text");
              if (detectSecret(text).secret) {
                event.preventDefault();
                setUrlInput("");
                setSecretStop(true);
              }
            }}
            placeholder="https://"
          />
          <div className="actions">
            <button className="go" type="button" onClick={checkUrl}>
              Check URL
            </button>
            <button type="button" onClick={() => { setUrlInput("https://sol-incinerator-claim.xyz/reclaim"); setUrlResult(checkReclaimUrl("https://sol-incinerator-claim.xyz/reclaim")); }}>
              Try a fake example
            </button>
            <button type="button" onClick={() => { setUrlInput("https://phantom.app"); setUrlResult(checkReclaimUrl("https://phantom.app")); }}>
              Try an official wallet site
            </button>
          </div>
          {urlResult ? (
            <div className={`result verdict-${urlResult.verdict}`}>
              <p className="headline">{urlResult.headline}</p>
              <ul className="list">
                {urlResult.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </section>

        <section className="panel" aria-labelledby="sign-heading">
          <h2 id="sign-heading">Before-you-sign checklist</h2>
          <div className="checks">
            <div className="check">A real rent-reclaim transaction ONLY contains CloseAccount instructions.</div>
            <div className="check">The SOL from those closed accounts should come into your wallet.</div>
            <div className="check">Reject the request if you see SystemProgram.Transfer sending SOL out.</div>
            <div className="check">Reject Assign, SetAuthority, or Approve. Those are not part of a normal empty-account close.</div>
            <div className="check">Never paste a seed phrase to reclaim rent. A public address is enough to estimate.</div>
            <div className="check">Frozen accounts cannot be closed. A stranger cannot safely “unfreeze” them for you.</div>
          </div>
        </section>
      </main>
      <footer>
        <p>Not financial advice. Costco Cat is not affiliated with Costco Wholesale.</p>
        <p>costcocat.com · rent-reclaim.apps.grok.bot</p>
      </footer>
    </>
  );
}

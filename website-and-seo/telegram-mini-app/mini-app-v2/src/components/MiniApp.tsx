"use client";

import { useEffect, useMemo, useState } from "react";
import bs58 from "bs58";
import { CCAT_MINT, SAFETY_FOOTER } from "@/lib/constants";

type Screen =
  | "hub"
  | "token"
  | "bitcoin"
  | "fear"
  | "stables"
  | "chains"
  | "etf"
  | "status"
  | "redflags"
  | "perks";

type TelegramWebApp = {
  ready: () => void;
  expand: () => void;
  initData: string;
  themeParams: Record<string, string>;
  colorScheme?: string;
  openLink?: (url: string) => void;
  BackButton?: { show: () => void; hide: () => void; onClick: (cb: () => void) => void; offClick: (cb: () => void) => void };
  onEvent?: (event: string, cb: () => void) => void;
};

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp };
    solana?: PhantomProvider;
    phantom?: { solana?: PhantomProvider };
  }
}

type PhantomProvider = {
  isPhantom?: boolean;
  publicKey?: { toString: () => string };
  connect: () => Promise<{ publicKey: { toString: () => string } }>;
  signMessage: (message: Uint8Array, display?: string) => Promise<{ signature: Uint8Array }>;
};

function applyTheme(tg?: TelegramWebApp) {
  if (!tg?.themeParams) return;
  const root = document.documentElement;
  const map: Record<string, string> = {
    bg_color: "--tg-theme-bg-color",
    text_color: "--tg-theme-text-color",
    hint_color: "--tg-theme-hint-color",
    link_color: "--tg-theme-link-color",
    button_color: "--tg-theme-button-color",
    button_text_color: "--tg-theme-button-text-color",
    secondary_bg_color: "--tg-theme-secondary-bg-color",
  };
  for (const [key, cssVar] of Object.entries(map)) {
    const value = tg.themeParams[key];
    if (value) root.style.setProperty(cssVar, value);
  }
}

function money(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (Math.abs(value) >= 1_000_000_000) return `$${(value / 1_000_000_000).toFixed(2)}B`;
  if (Math.abs(value) >= 1_000_000) return `$${(value / 1_000_000).toFixed(2)}M`;
  if (Math.abs(value) >= 1_000) return `$${(value / 1_000).toFixed(2)}K`;
  if (Math.abs(value) >= 1) return `$${value.toFixed(digits)}`;
  return `$${value.toPrecision(3)}`;
}

function pct(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(2)}%`;
}

function flow(value: number | "unknown" | null | undefined): string {
  if (value === "unknown") return "unknown";
  if (value === null || value === undefined) return "—";
  return `${value.toFixed(1)}`;
}

async function api<T>(path: string, initData: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (initData) headers.set("Authorization", `tma ${initData}`);
  if (init?.body && !headers.has("content-type")) headers.set("content-type", "application/json");
  const response = await fetch(path, { ...init, headers });
  const body = (await response.json()) as T & { ok?: boolean; error?: string; detail?: string };
  if (!response.ok || body.ok === false) {
    throw new Error(body.error === "Source unavailable" ? "Source unavailable" : body.error || "Request failed");
  }
  return body;
}

export function MiniApp() {
  const [screen, setScreen] = useState<Screen>("hub");
  const [initData, setInitData] = useState("");
  const [preview, setPreview] = useState(false);
  const [hello, setHello] = useState("Member");
  const [holder, setHolder] = useState(false);
  const [sessionReady, setSessionReady] = useState(false);
  const [sessionError, setSessionError] = useState("");

  useEffect(() => {
    const tg = window.Telegram?.WebApp;
    let data = "";
    if (tg) {
      tg.ready();
      tg.expand();
      applyTheme(tg);
      data = tg.initData || "";
      setInitData(data);
      tg.onEvent?.("themeChanged", () => applyTheme(tg));
    }
    api<{ preview: boolean; user: { firstName: string } | null }>("/api/session", data, { method: "POST" })
      .then((session) => {
        setPreview(session.preview);
        setSessionError("");
        if (session.user?.firstName) setHello(session.user.firstName);
      })
      .catch((err: unknown) => {
        setSessionError(err instanceof Error ? err.message : "Open this app from Telegram.");
      })
      .finally(() => setSessionReady(true));
  }, []);

  useEffect(() => {
    if (!sessionReady || sessionError) return;
    const saved = window.sessionStorage.getItem("ccat-holder-entitlement") ?? "";
    if (!saved) return;
    api<{ holder: boolean }>("/api/holder/status", initData, {
      method: "POST",
      body: JSON.stringify({ entitlement: saved }),
    })
      .then((body) => setHolder(body.holder))
      .catch(() => setHolder(false));
  }, [sessionReady, sessionError, initData]);

  useEffect(() => {
    const tg = window.Telegram?.WebApp;
    const back = tg?.BackButton;
    if (!back) return;
    const onBack = () => setScreen("hub");
    if (screen === "hub") back.hide();
    else {
      back.show();
      back.onClick(onBack);
    }
    return () => back.offClick(onBack);
  }, [screen]);

  const title = useMemo(() => {
    const titles: Record<Screen, string> = {
      hub: "Tools",
      token: "Token check",
      bitcoin: "Bitcoin fees",
      fear: "Fear & Greed",
      stables: "Stablecoin supply",
      chains: "Chain activity",
      etf: "ETF flows",
      status: "Is it down?",
      redflags: "Red Flags",
      perks: "Holder perks",
    };
    return titles[screen];
  }, [screen]);

  return (
    <div className="app">
      <div className="top">
        {screen !== "hub" ? (
          <button className="back" onClick={() => setScreen("hub")} type="button">
            Back
          </button>
        ) : (
          <div className="brand-mark">CC</div>
        )}
        <div className="brand">
          <h1>{screen === "hub" ? "Costco Cat" : title}</h1>
          <p>{screen === "hub" ? `$CCAT tools for ${hello}` : "Plain answer first. Details below."}</p>
        </div>
      </div>

      {preview ? (
        <div className="banner">Preview mode: Telegram bot token is not set yet. Open from the group after the owner adds TELEGRAM_BOT_TOKEN.</div>
      ) : null}
      {sessionError ? <div className="error">{sessionError}</div> : null}
      {!sessionReady ? <p className="muted">Checking Telegram session…</p> : null}

      {screen === "hub" ? <Hub holder={holder} onOpen={setScreen} /> : null}
      {sessionReady && !sessionError && screen === "token" ? <TokenScreen initData={initData} /> : null}
      {sessionReady && !sessionError && screen === "bitcoin" ? <BitcoinScreen initData={initData} /> : null}
      {sessionReady && !sessionError && screen === "fear" ? <FearScreen initData={initData} /> : null}
      {sessionReady && !sessionError && screen === "stables" ? <StablesScreen initData={initData} /> : null}
      {sessionReady && !sessionError && screen === "chains" ? <ChainsScreen initData={initData} /> : null}
      {sessionReady && !sessionError && screen === "etf" ? <EtfScreen initData={initData} /> : null}
      {sessionReady && !sessionError && screen === "status" ? <StatusScreen initData={initData} /> : null}
      {sessionReady && !sessionError && screen === "redflags" ? <RedFlagsScreen initData={initData} /> : null}
      {sessionReady && !sessionError && screen === "perks" ? (
        <PerksScreen
          initData={initData}
          holder={holder}
          onEntitlement={(token, nextHolder) => {
            setHolder(nextHolder);
            if (token) window.sessionStorage.setItem("ccat-holder-entitlement", token);
            else window.sessionStorage.removeItem("ccat-holder-entitlement");
          }}
        />
      ) : null}

      <footer className="footer">{SAFETY_FOOTER}</footer>
    </div>
  );
}

function Hub({ holder, onOpen }: { holder: boolean; onOpen: (screen: Screen) => void }) {
  return (
    <>
      <div className="hero">
        <strong>Tap a tool. No commands to type.</strong>
        <span>Live public data, fetched on the server. If a source is down, we say so.</span>
      </div>
      <div className="grid">
        <button className="tile" type="button" onClick={() => onOpen("token")}>
          <b>Token check</b>
          <span>Paste a Solana CA</span>
        </button>
        <button className="tile" type="button" onClick={() => onOpen("redflags")}>
          <b>Red Flags</b>
          <span>Recent callouts</span>
        </button>
        <button className="tile" type="button" onClick={() => onOpen("bitcoin")}>
          <b>Bitcoin fees</b>
          <span>Fees and difficulty</span>
        </button>
        <button className="tile" type="button" onClick={() => onOpen("fear")}>
          <b>Fear & Greed</b>
          <span>Market mood</span>
        </button>
        <button className="tile" type="button" onClick={() => onOpen("stables")}>
          <b>Stablecoins</b>
          <span>Supply totals</span>
        </button>
        <button className="tile" type="button" onClick={() => onOpen("chains")}>
          <b>Chain activity</b>
          <span>Fees and DEX volume</span>
        </button>
        <button className="tile" type="button" onClick={() => onOpen("etf")}>
          <b>ETF flows</b>
          <span>BTC and ETH daily</span>
        </button>
        <button className="tile" type="button" onClick={() => onOpen("status")}>
          <b>Is it down?</b>
          <span>Exchanges and wallets</span>
        </button>
        <button className={`tile wide ${holder ? "holder" : ""}`} type="button" onClick={() => onOpen("perks")}>
          <b>{holder ? "Holder perks · Holder" : "Holder perks"}</b>
          <span>Connect a Solana wallet. Read-only.</span>
        </button>
      </div>
    </>
  );
}

function useLoader<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let live = true;
    setLoading(true);
    setError("");
    load()
      .then((value) => {
        if (live) setData(value);
      })
      .catch((err: unknown) => {
        if (live) setError(err instanceof Error ? err.message : "Source unavailable");
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { data, error, loading };
}

function StatusLine({ loading, error }: { loading: boolean; error: string }) {
  if (loading) return <p className="muted">Loading…</p>;
  if (error) return <div className="error">{error === "Source unavailable" ? "Source unavailable. Try again in a minute." : error}</div>;
  return null;
}

function TokenScreen({ initData }: { initData: string }) {
  const [query, setQuery] = useState(CCAT_MINT);
  const [check, setCheck] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function run() {
    setLoading(true);
    setError("");
    setCheck(null);
    try {
      const body = await api<{ check: Record<string, unknown> }>("/api/token", initData, {
        method: "POST",
        body: JSON.stringify({ query }),
      });
      setCheck(body.check);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Source unavailable");
    } finally {
      setLoading(false);
    }
  }

  const warnings = Array.isArray(check?.warnings) ? (check?.warnings as string[]) : [];

  return (
    <div className="panel">
      <p className="plain">Paste a contract. Get a simple read.</p>
      <p className="muted">Solana CA or DexScreener link. Official $CCAT mint is filled in.</p>
      <input className="field" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Solana CA or DexScreener link" />
      <button className="btn" type="button" onClick={run} disabled={loading}>
        {loading ? "Checking…" : "Check token"}
      </button>
      <StatusLine loading={false} error={error} />
      {check ? (
        <>
          <p className="plain" style={{ marginTop: 12 }}>
            {String(check.plain)}
          </p>
          <div className="chips">
            {warnings.length ? warnings.map((chip) => <span className="chip" key={chip}>{chip}</span>) : <span className="chip good">No basic warning chips</span>}
          </div>
          {check.source === "solana" ? (
            <>
              <div className="row"><span>Supply</span><b>{typeof check.supplyUi === "number" ? check.supplyUi.toLocaleString() : "—"}</b></div>
              <div className="row"><span>Decimals</span><b>{typeof check.decimals === "number" ? String(check.decimals) : "—"}</b></div>
              <div className="row"><span>Mint authority</span><b>{check.mintAuthorityDisabled ? "Disabled" : "On"}</b></div>
              <div className="row"><span>Freeze authority</span><b>{check.freezeAuthorityDisabled ? "Disabled" : "On"}</b></div>
              <p className="muted">{String(check.name)} ({String(check.symbol)}). Source: public Solana RPC. Mint {String(check.mint)}</p>
            </>
          ) : (
            <>
              <div className="row"><span>Price</span><b>{money(check.priceUsd as number, 6)}</b></div>
              <div className="row"><span>Market cap</span><b>{money(check.marketCap as number)}</b></div>
              <div className="row"><span>Liquidity</span><b>{money(check.liquidityUsd as number)}</b></div>
              <div className="row"><span>1h / 6h / 24h</span><b>{pct(check.change1h as number)} · {pct(check.change6h as number)} · {pct(check.change24h as number)}</b></div>
              <div className="row"><span>Volume 1h / 24h</span><b>{money(check.volume1h as number)} · {money(check.volume24h as number)}</b></div>
              <p className="muted">{String(check.name)} ({String(check.symbol)}) on {String(check.dex)}. Pair {String(check.pairAddress)}</p>
            </>
          )}
        </>
      ) : null}
    </div>
  );
}

function BitcoinScreen({ initData }: { initData: string }) {
  const { data, error, loading } = useLoader(
    () => api<{ data: { fees: Record<string, number | null>; difficulty: Record<string, number | null>; height: number | null } }>("/api/bitcoin", initData),
    [initData],
  );
  const fees = data?.data.fees;
  const difficulty = data?.data.difficulty;
  const plain = fees
    ? fees.fastest !== null && fees.fastest <= 5
      ? "Bitcoin fees look cheap right now."
      : "Bitcoin fees are elevated. Check the numbers before you send."
    : "";
  return (
    <div className="panel">
      <StatusLine loading={loading} error={error} />
      {fees && difficulty ? (
        <>
          <p className="plain">{plain}</p>
          <div className="row"><span>Fastest fee</span><b>{fees.fastest} sat/vB</b></div>
          <div className="row"><span>Half hour</span><b>{fees.halfHour ?? "—"} sat/vB</b></div>
          <div className="row"><span>Hour</span><b>{fees.hour ?? "—"} sat/vB</b></div>
          <div className="row"><span>Economy</span><b>{fees.economy ?? "—"} sat/vB</b></div>
          <div className="row"><span>Difficulty change</span><b>{pct(difficulty.changePercent)}</b></div>
          <div className="row"><span>Retarget progress</span><b>{difficulty.progressPercent?.toFixed(1) ?? "—"}%</b></div>
          <p className="muted">Source: mempool.space. Tip height {data?.data.height ?? "—"}.</p>
        </>
      ) : null}
    </div>
  );
}

function FearScreen({ initData }: { initData: string }) {
  const { data, error, loading } = useLoader(
    () =>
      api<{
        data: {
          value: number;
          classification: string;
          dayLabel: string;
          isToday: boolean;
          stale: boolean;
          futureDated: boolean;
          history: Array<{ value: number; classification: string; dayLabel: string }>;
        };
      }>("/api/fear-greed", initData),
    [initData],
  );
  const view = data?.data;
  return (
    <div className="panel">
      <StatusLine loading={loading} error={error} />
      {view ? (
        <>
          <p className="plain">
            {view.classification} at {view.value}.
          </p>
          <p className="muted">
            Reading date: {view.dayLabel}
            {view.stale ? " · this print is stale" : ""}
            {view.futureDated ? " · this print is future-dated" : ""}
          </p>
          <div className="bar"><i style={{ width: `${view.value}%` }} /></div>
          <div className="list" style={{ marginTop: 12 }}>
            {view.history.map((row) => (
              <div className="row" key={`${row.dayLabel}-${row.value}`}>
                <span>{row.dayLabel}</span>
                <b>
                  {row.value} · {row.classification}
                </b>
              </div>
            ))}
          </div>
          <p className="muted">Source: alternative.me. A stale or future-dated print is never labeled Today.</p>
        </>
      ) : null}
    </div>
  );
}

function StablesScreen({ initData }: { initData: string }) {
  const { data, error, loading } = useLoader(
    () =>
      api<{ data: { totalUsd: number; changeDayUsd: number | null; top: Array<{ name: string; symbol: string; usd: number }> } }>(
        "/api/stablecoins",
        initData,
      ),
    [initData],
  );
  const view = data?.data;
  return (
    <div className="panel">
      <StatusLine loading={loading} error={error} />
      {view ? (
        <>
          <p className="plain">Stablecoin supply is {money(view.totalUsd)}.</p>
          <p className="muted">Day change {view.changeDayUsd === null ? "—" : money(view.changeDayUsd)}</p>
          {view.top.map((coin) => (
            <div className="row" key={coin.symbol}>
              <span>
                {coin.name} ({coin.symbol})
              </span>
              <b>{money(coin.usd)}</b>
            </div>
          ))}
          <p className="muted">Source: DefiLlama stablecoins.</p>
        </>
      ) : null}
    </div>
  );
}

function ChainsScreen({ initData }: { initData: string }) {
  const { data, error, loading } = useLoader(
    () =>
      api<{
        data: {
          fees: { top: Array<{ name: string; usd24h: number }> };
          dexs: { top: Array<{ name: string; usd24h: number }> };
        };
      }>("/api/chains", initData),
    [initData],
  );
  const view = data?.data;
  return (
    <div className="panel">
      <StatusLine loading={loading} error={error} />
      {view ? (
        <>
          <p className="plain">
            {view.fees.top[0]?.name ?? "Unknown"} leads fees. {view.dexs.top[0]?.name ?? "Unknown"} leads DEX volume.
          </p>
          <p className="muted">Top chains by 24h fees</p>
          {view.fees.top.map((row) => (
            <div className="row" key={`f-${row.name}`}>
              <span>{row.name}</span>
              <b>{money(row.usd24h)}</b>
            </div>
          ))}
          <p className="muted" style={{ marginTop: 12 }}>
            Top chains by 24h DEX volume
          </p>
          {view.dexs.top.map((row) => (
            <div className="row" key={`d-${row.name}`}>
              <span>{row.name}</span>
              <b>{money(row.usd24h)}</b>
            </div>
          ))}
          <p className="muted">Source: DefiLlama. Off-chain totals are left out of the chain list.</p>
        </>
      ) : null}
    </div>
  );
}

function EtfScreen({ initData }: { initData: string }) {
  const { data, error, loading } = useLoader(
    () =>
      api<{
        data: {
          unit: string;
          btc: { latest: { date: string; total: number | "unknown" | null; funds: Record<string, number | null> } | null };
          eth: { latest: { date: string; total: number | "unknown" | null; funds: Record<string, number | null> } | null };
        };
      }>("/api/etf", initData),
    [initData],
  );
  const view = data?.data;
  const btc = view?.btc.latest;
  const eth = view?.eth.latest;
  const plain =
    btc && eth
      ? `Latest complete day: BTC ${flow(btc.total)} and ETH ${flow(eth.total)} (${view?.unit}).`
      : "";
  return (
    <div className="panel">
      <StatusLine loading={loading} error={error} />
      {view ? (
        <>
          <p className="plain">{plain}</p>
          <p className="muted">A blank newest row is skipped. If fund cells do not add up to Total, the total is shown as unknown.</p>
          {btc ? (
            <>
              <p className="muted">Bitcoin ETFs · {btc.date}</p>
              <div className="row"><span>Total</span><b>{flow(btc.total)}</b></div>
              {Object.entries(btc.funds).map(([name, value]) => (
                <div className="row" key={`b-${name}`}>
                  <span>{name}</span>
                  <b>{flow(value)}</b>
                </div>
              ))}
            </>
          ) : null}
          {eth ? (
            <>
              <p className="muted" style={{ marginTop: 12 }}>
                Ether ETFs · {eth.date}
              </p>
              <div className="row"><span>Total</span><b>{flow(eth.total)}</b></div>
              {Object.entries(eth.funds).map(([name, value]) => (
                <div className="row" key={`e-${name}`}>
                  <span>{name}</span>
                  <b>{flow(value)}</b>
                </div>
              ))}
            </>
          ) : null}
          <p className="muted">Source: Farside Investors. Figures in US$ millions.</p>
        </>
      ) : null}
    </div>
  );
}

function StatusScreen({ initData }: { initData: string }) {
  const { data, error, loading } = useLoader(
    () => api<{ data: { services: Array<{ id: string; name: string; state: string; detail: string }> } }>("/api/status", initData),
    [initData],
  );
  const services = data?.data.services ?? [];
  const down = services.filter((s) => s.state === "down" || s.state === "degraded");
  return (
    <div className="panel">
      <StatusLine loading={loading} error={error} />
      {services.length ? (
        <>
          <p className="plain">{down.length ? `${down.length} service(s) look off.` : "Major services look up."}</p>
          {services.map((service) => (
            <div className="row" key={service.id}>
              <span>{service.name}</span>
              <b className={service.state === "up" ? "up" : "down"}>
                {service.state} · {service.detail}
              </b>
            </div>
          ))}
        </>
      ) : null}
    </div>
  );
}

function RedFlagsScreen({ initData }: { initData: string }) {
  const { data, error, loading } = useLoader(
    () =>
      api<{ data: { note: string; items: Array<{ id: string; example: boolean; ticker: string; ca: string; date: string; summary: string; link: string }> } }>(
        "/api/redflags",
        initData,
      ),
    [initData],
  );
  const feed = data?.data;
  return (
    <div className="panel">
      <StatusLine loading={loading} error={error} />
      {feed ? (
        <>
          <p className="plain">Recent Red Flag callouts.</p>
          <p className="muted">{feed.note}</p>
          <div className="list">
            {feed.items.map((item) => (
              <div className="item" key={item.id}>
                {item.example ? <span className="chip example">Example only</span> : <span className="chip bad">Red Flag</span>}
                <p className="plain" style={{ marginTop: 8 }}>
                  {item.ticker}
                </p>
                <p className="muted">{item.date}</p>
                <p>{item.summary}</p>
                <p className="muted">CA: {item.ca}</p>
                <a href={item.link} target="_blank" rel="noreferrer">
                  Open link
                </a>
              </div>
            ))}
          </div>
        </>
      ) : null}
    </div>
  );
}

function PerksScreen({
  initData,
  holder,
  onEntitlement,
}: {
  initData: string;
  holder: boolean;
  onEntitlement: (token: string, holder: boolean) => void;
}) {
  const [address, setAddress] = useState("");
  const [manual, setManual] = useState("");
  const [status, setStatus] = useState("");
  const [balance, setBalance] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  function provider(): PhantomProvider | null {
    return window.phantom?.solana ?? window.solana ?? null;
  }

  async function checkBalance(wallet: string, proof?: { message: string; signature: string }) {
    const body = await api<{ balance: number; holder: boolean; plain: string; proven: boolean; entitlement: string | null }>(
      "/api/holder",
      initData,
      {
        method: "POST",
        body: JSON.stringify({ address: wallet, ...proof }),
      },
    );
    setBalance(body.balance);
    if (body.holder && body.entitlement) onEntitlement(body.entitlement, true);
    else if (proof) onEntitlement("", false);
    setStatus(body.plain);
  }

  async function connectPhantom() {
    setBusy(true);
    setStatus("");
    try {
      const wallet = provider();
      if (!wallet) {
        setStatus("Phantom is not in this browser. Paste a public address below. Holder badge needs a signed message in a browser that has Phantom.");
        return;
      }
      const connected = await wallet.connect();
      const walletAddress = connected.publicKey.toString();
      setAddress(walletAddress);
      const challenge = await api<{ message: string }>("/api/holder/challenge", initData, {
        method: "POST",
        body: JSON.stringify({ address: walletAddress }),
      });
      const signed = await wallet.signMessage(new TextEncoder().encode(challenge.message), "utf8");
      await checkBalance(walletAddress, { message: challenge.message, signature: bs58.encode(signed.signature) });
    } catch (err) {
      setStatus(err instanceof Error ? err.message : "Wallet connect failed.");
    } finally {
      setBusy(false);
    }
  }

  async function checkPasted() {
    setBusy(true);
    setStatus("");
    try {
      const wallet = manual.trim();
      setAddress("");
      setBalance(null);
      await checkBalance(wallet);
      setAddress(wallet);
    } catch (err) {
      setAddress("");
      setBalance(null);
      setStatus(err instanceof Error ? err.message : "Source unavailable");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="panel">
      <p className="plain">{holder ? "You have the Holder badge." : "Connect a wallet to check $CCAT."}</p>
      <p className="muted">Read-only. We never ask you to sign a transaction. At most, Phantom asks you to sign a message that proves the wallet is yours.</p>
      <button className="btn" type="button" onClick={connectPhantom} disabled={busy}>
        {busy ? "Working…" : "Connect Phantom"}
      </button>
      <input className="field" value={manual} onChange={(e) => setManual(e.target.value)} placeholder="Or paste a public Solana address" />
      <button className="btn secondary" type="button" onClick={checkPasted} disabled={busy}>
        Check this address
      </button>
      {address ? <p className="muted">Wallet: {address}</p> : null}
      {balance !== null ? <p className="plain">Balance: {balance.toLocaleString()} CCAT</p> : null}
      {status ? <p className="muted">{status}</p> : null}
      {holder ? (
        <div className="item" style={{ marginTop: 12 }}>
          <span className="chip good">Holder</span>
          <p className="plain" style={{ marginTop: 8 }}>
            Holder-only tiles
          </p>
          <p className="muted">Placeholder section. Holder extras will land here later. Official mint: {CCAT_MINT}</p>
        </div>
      ) : (
        <p className="muted">Paste-only checks show a balance. The Holder badge needs a signed message.</p>
      )}
    </div>
  );
}

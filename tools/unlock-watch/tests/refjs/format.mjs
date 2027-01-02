// src/lib/format.ts
function formatTokenAmount(amount, digits = 2) {
  if (!Number.isFinite(amount)) return "unknown";
  const abs = Math.abs(amount);
  if (abs >= 1e9) {
    return `${(amount / 1e9).toLocaleString(void 0, { maximumFractionDigits: digits })} billion`;
  }
  if (abs >= 1e6) {
    return `${(amount / 1e6).toLocaleString(void 0, { maximumFractionDigits: digits })} million`;
  }
  return amount.toLocaleString(void 0, { maximumFractionDigits: digits });
}
function formatExactAmount(amount) {
  if (!Number.isFinite(amount)) return "unknown";
  return amount.toLocaleString(void 0, { maximumFractionDigits: 4 });
}
function formatPercent(part, whole) {
  if (!Number.isFinite(part) || !Number.isFinite(whole) || whole <= 0) {
    return "unknown";
  }
  const pct = part / whole * 100;
  if (pct > 0 && pct < 0.01) return "<0.01%";
  return `${pct.toLocaleString(void 0, { maximumFractionDigits: 2 })}%`;
}
function rawToUi(raw, decimals) {
  const base = 10 ** decimals;
  return Number(raw) / base;
}
function formatUtc(timestamp) {
  if (!Number.isFinite(timestamp) || timestamp <= 0) return "unknown date";
  const formatted = new Date(timestamp * 1e3).toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC"
  });
  return `${formatted} UTC`;
}
function shortenAddress(address) {
  if (address.length <= 12) return address;
  return `${address.slice(0, 4)}\u2026${address.slice(-4)}`;
}
function solscanAccountUrl(address) {
  return `https://solscan.io/account/${address}`;
}
export {
  formatExactAmount,
  formatPercent,
  formatTokenAmount,
  formatUtc,
  rawToUi,
  shortenAddress,
  solscanAccountUrl
};

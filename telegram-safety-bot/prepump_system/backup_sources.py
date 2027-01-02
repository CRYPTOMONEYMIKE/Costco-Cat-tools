"""Suggestion 11 (v13): Shyft + Bitquery as BACKUPS for Helius / RugCheck / DexScreener data. READ-ONLY, free tiers, keys from env/.env only and never printed or logged.
 - shyft_rpc(method, params): standard Solana JSON-RPC at rpc.shyft.to. sources.rpc() tries Helius (within budget) -> Shyft -> public RPCs.
 - shyft_token_info(mint): token name/symbol/decimals/authorities (REST).
 - bitquery_pools(mint): latest DEX pool balances (pool quote amount in USD) via Bitquery v2 GraphQL (streaming.bitquery.io/eap), capped per day.
 - rugcheck_backup(mint): authorities + largest token accounts from RPC when RugCheck is unavailable (used by check-my-coin only; NEVER written into the frozen evaluation tables).
Nothing here writes to chain, signs, or connects a wallet."""
from common import *
from v13util import *
import sources

HOST_INTERVAL.update({"shy": 0.15, "bq": 1.2})
def _shy_key(): return key("SHYFT_API_KEY")
def _bq_key(): return key("BITQUERY_API_KEY")

def shyft_rpc(method, params):
    """Result or None. The URL carries the key, so it is never logged; http_json swallows exceptions without echoing the URL."""
    k = _shy_key()
    if not k or not v13cfg()["backup_sources"]["shyft_rpc"]["enabled"]: return None
    d = http_json("https://rpc.shyft.to?api_key=" + k, "shy", method="POST", body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, tries=2, timeout=30)
    meta_add("shyft_calls_" + ymd(), 1)
    return d["result"] if isinstance(d, dict) and "result" in d else None

def shyft_token_info(mint):
    k = _shy_key()
    if not k: return None
    d = http_json("https://api.shyft.to/sol/v1/token/get_info", "shy", {"x-api-key": k}, params={"network": "mainnet-beta", "token_address": mint}, tries=2)
    r = d.get("result") if isinstance(d, dict) and d.get("success") else None
    if not r: return None
    return {"name": r.get("name"), "symbol": r.get("symbol"), "decimals": r.get("decimals"), "mint_authority": r.get("mint_authority"), "freeze_authority": r.get("freeze_authority"),
            "current_supply": r.get("current_supply"), "source": "shyft token/get_info"}

BQ_Q = """query($m:String){ Solana { DEXPools(where:{Pool:{Market:{BaseCurrency:{MintAddress:{is:$m}}}}}, orderBy:{descending:Block_Time}, limitBy:{by:Pool_Market_MarketAddress,count:1}, limit:{count:5}){
 Pool{ Market{MarketAddress QuoteCurrency{Symbol}} Dex{ProtocolName} Quote{PostAmount PostAmountInUSD} Base{PostAmount} } Block{Time} } } }"""
def bitquery_pools(mint):
    """[{pool, dex, quote_symbol, quote_usd, base_amount, as_of}] sorted by quote_usd desc; None when unavailable / over the daily cap."""
    k = _bq_key(); cfg = v13cfg()["backup_sources"]["bitquery"]
    if not k or not cfg["enabled"] or int(meta_get("bitquery_calls_" + ymd(), 0)) >= cfg["daily_calls_cap"]: return None
    d = http_json("https://streaming.bitquery.io/eap", "bq", {"Authorization": "Bearer " + k}, method="POST", body={"query": BQ_Q, "variables": {"m": mint}}, tries=2, timeout=40)
    meta_add("bitquery_calls_" + ymd(), 1)
    try: rows = d["data"]["Solana"]["DEXPools"]
    except Exception: return None
    out = [{"pool": r["Pool"]["Market"]["MarketAddress"], "dex": r["Pool"]["Dex"]["ProtocolName"], "quote_symbol": r["Pool"]["Market"]["QuoteCurrency"]["Symbol"],
            "quote_usd": fnum(r["Pool"]["Quote"]["PostAmountInUSD"]), "base_amount": fnum(r["Pool"]["Base"]["PostAmount"]), "as_of": r["Block"]["Time"], "source": "bitquery DEXPools"} for r in rows]
    return sorted(out, key=lambda x: -(x["quote_usd"] or 0))

def rugcheck_backup(mint):
    """Authorities + largest token accounts from RPC (Helius/Shyft/public). top% are of total supply and INCLUDE pool vault accounts (we cannot tell them apart here)."""
    acc = sources.rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}], prio="high")
    info = (((acc or {}).get("value") or {}).get("data") or {}).get("parsed", {}).get("info") if isinstance(acc, dict) else None
    if not info: return None
    sup = fnum(info.get("supply"), 0); dec = info.get("decimals") or 0
    la = sources.rpc_largest_accounts(mint, prio="high") or []
    amts = [fnum(x.get("amount"), 0) for x in la]
    pct = lambda n: round(sum(amts[:n]) / sup * 100, 2) if sup else None
    return {"mint_authority": info.get("mintAuthority"), "freeze_authority": info.get("freezeAuthority"), "supply_ui": sup / 10 ** dec if sup else None, "decimals": dec,
            "top1_account_pct": pct(1) if amts else None, "top10_accounts_pct": pct(10) if amts else None, "top_accounts_include_pool_vaults": True, "source": "rpc backup (getAccountInfo + getTokenLargestAccounts)"}

def status():
    out = {"shyft_key_present": bool(_shy_key()), "bitquery_key_present": bool(_bq_key()), "shyft_calls_today": int(meta_get("shyft_calls_" + ymd(), 0)), "bitquery_calls_today": int(meta_get("bitquery_calls_" + ymd(), 0))}
    r = shyft_rpc("getSlot", []); out["shyft_rpc_ok"] = r is not None
    try:
        import moralis_feeds
        out["moralis"] = moralis_feeds.status()
    except Exception as e:
        out["moralis"] = {"state": "unavailable", "error": type(e).__name__}
    return out
if __name__ == "__main__":
    import sys
    if len(sys.argv) > 2 and sys.argv[1] == "pools": print(json.dumps(bitquery_pools(sys.argv[2]), indent=1))
    elif len(sys.argv) > 2 and sys.argv[1] == "rc": print(json.dumps(rugcheck_backup(sys.argv[2]), indent=1))
    elif len(sys.argv) > 2 and sys.argv[1] == "info": print(json.dumps(shyft_token_info(sys.argv[2]), indent=1))
    else: print(json.dumps(status(), indent=1))

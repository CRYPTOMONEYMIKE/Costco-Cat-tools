"""Faithful port of the bubble-xray web app src/lib/knownAccounts.ts."""
import re

WELL_KNOWN = {
    "11111111111111111111111111111111": {"name": "Burn / System Program", "type": "BURN", "source": "wellKnown"},
    "1nc1nerator11111111111111111111111111111111": {"name": "Incinerator Burn", "type": "BURN", "source": "wellKnown"},
    "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM": {"name": "Binance", "type": "EXCHANGE", "source": "wellKnown"},
    "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9": {"name": "Binance", "type": "EXCHANGE", "source": "wellKnown"},
    "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS": {"name": "Coinbase", "type": "EXCHANGE", "source": "wellKnown"},
    "2AQdpHJ2JpcEgPiATUXjQxA8QmafFegfQwSLWSprPicm": {"name": "Coinbase", "type": "EXCHANGE", "source": "wellKnown"},
}

INFRA_TYPES = {"AMM", "LOCKER", "LOCK", "CEX", "EXCHANGE", "BURN", "VAULT", "CREATOR"}
_INFRA_NAME = re.compile(r"(pool|locker|amm|exchange|burn|vault|raydium|orca|meteora|market)")


def _truthy(v):
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v != 0 and v == v
    if isinstance(v, str):
        return v != ""
    return True


def _get(obj, key):
    return obj.get(key) if isinstance(obj, dict) else None


def _locker_owner_list(value):
    if isinstance(value, list):
        return [i for i in value if isinstance(i, str)]
    if _truthy(value) and isinstance(value, dict):
        return list(value.keys())
    return []


def is_infrastructure_label(label):
    if not label:
        return False
    t = str(label["type"]).upper()
    if t in INFRA_TYPES and t != "CREATOR":
        return True
    return _INFRA_NAME.search(str(label["name"]).lower()) is not None


def _from_known(known, address):
    if not _truthy(known) or not _truthy(address):
        return None
    hit = known.get(address) if isinstance(known, dict) else None
    if not _truthy(hit):
        return None
    return {"name": _get(hit, "name"), "type": _get(hit, "type"), "source": "knownAccounts"}


def _from_well_known(address):
    if not _truthy(address):
        return None
    hit = WELL_KNOWN.get(address) if isinstance(address, str) else None
    return dict(hit) if hit else None


def _from_markets(markets, holder, mint=None):
    if not _truthy(markets) or not isinstance(markets, list):
        return None
    for market in markets:
        if not isinstance(market, dict):
            continue
        mt = market.get("marketType")
        pool_name = (str(mt) + " pool") if _truthy(mt) else "Liquidity pool"
        if (holder.get("address") == market.get("liquidityA") or holder.get("address") == market.get("liquidityB")
                or (_truthy(holder.get("owner")) and holder.get("owner") == market.get("pubkey"))
                or (not _truthy(holder.get("owner")) and not _truthy(market.get("pubkey"))
                    and holder.get("owner") == market.get("pubkey"))):
            return {"name": pool_name, "type": "AMM", "source": "market"}
        if _truthy(mint) and (market.get("mintA") == mint or market.get("mintB") == mint):
            if holder.get("address") == market.get("pubkey"):
                return {"name": pool_name, "type": "AMM", "source": "market"}
    return None


def _from_lockers(report, holder):
    lockers = _get(report, "lockers")
    if _truthy(lockers) and isinstance(lockers, (dict, list)):
        addr = holder.get("address")
        owner = holder.get("owner")
        in_addr = isinstance(lockers, dict) and isinstance(addr, str) and addr in lockers
        in_owner = _truthy(owner) and isinstance(lockers, dict) and isinstance(owner, str) and owner in lockers
        if in_addr or in_owner:
            return {"name": "Token locker", "type": "LOCKER", "source": "locker"}
    owners = _locker_owner_list(_get(report, "lockerOwners"))
    if _truthy(holder.get("owner")) and holder.get("owner") in owners:
        return {"name": "Token locker", "type": "LOCKER", "source": "locker"}
    if holder.get("address") in owners:
        return {"name": "Token locker", "type": "LOCKER", "source": "locker"}
    return None


def label_holder(holder, report):
    known = _get(report, "knownAccounts")
    return (_from_known(known, holder.get("address"))
            or _from_known(known, holder.get("owner"))
            or _from_lockers(report, holder)
            or _from_markets(_get(report, "markets"), holder, _get(report, "mint"))
            or _from_well_known(holder.get("address"))
            or _from_well_known(holder.get("owner"))
            or None)


def label_address(address, report):
    lockers = _get(report, "lockers")
    locker_hit = _truthy(lockers) and isinstance(lockers, dict) and address in lockers
    return (_from_known(_get(report, "knownAccounts"), address)
            or _from_well_known(address)
            or ({"name": "Token locker", "type": "LOCKER", "source": "locker"} if locker_hit else None))

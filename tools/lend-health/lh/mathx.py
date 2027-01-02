"""Math for lend-health (port of approved v2 src/math.ts)."""
import math
from datetime import datetime, timezone

PARAM_SCALE = 1000          # collateralFactor / liquidationThreshold: 800 = 80%
PENALTY_BPS_SCALE = 100     # liquidationPenalty in basis points: 100 = 1.00%
ORACLE_SCALE = 1e15         # oracle prices scaled by 1e15
INF = math.inf


def _num(raw, default=0.0):
    try:
        v = float(raw if raw is not None else default)
    except (TypeError, ValueError):
        return float("nan")
    return v


def param_to_ratio(raw):
    return _num(raw) / PARAM_SCALE


def param_to_percent(raw):
    return _num(raw) / 10


def bps_to_percent(raw):
    return _num(raw) / PENALTY_BPS_SCALE


def oracle_to_ui(raw):
    v = _num(raw if raw is not None else 0)
    if not math.isfinite(v) or v <= 0:
        return 0.0
    return v / ORACLE_SCALE


def raw_to_ui(raw, decimals):
    v = _num(raw if raw is not None else 0)
    if not math.isfinite(v):
        return 0.0
    return v / 10 ** int(decimals)


def _big(raw):
    try:
        return int(str(raw or "0"))
    except ValueError:
        return 0


def total_debt_raw(borrow, dust_borrow):
    return _big(borrow) + _big(dust_borrow)


def liquidation_oracle_price(collateral_ui, debt_ui, lt_ratio):
    if collateral_ui <= 0 or debt_ui <= 0 or lt_ratio <= 0:
        return None
    return debt_ui / (collateral_ui * lt_ratio)


def loan_to_value(collateral_ui, debt_ui, oracle_ui):
    if debt_ui <= 0:
        return 0.0
    if collateral_ui <= 0 or oracle_ui <= 0:
        return INF
    return debt_ui / (collateral_ui * oracle_ui)


def drop_buffer(ltv, lt_ratio):
    if ltv <= 0:
        return 1.0
    if not math.isfinite(ltv) or lt_ratio <= 0:
        return 0.0
    return 1 - ltv / lt_ratio


def classify_health(ltv, lt_ratio, is_liquidated):
    buf = drop_buffer(ltv, lt_ratio)
    if is_liquidated or ltv >= lt_ratio:
        return {"band": "liquidatable", "label": "Liquidated" if is_liquidated else "Liquidatable", "drop_buffer": buf}
    if buf > 0.3:
        return {"band": "safe", "label": "Safe Cushion", "drop_buffer": buf}
    if buf >= 0.1:
        return {"band": "watch", "label": "Watch Closely", "drop_buffer": buf}
    return {"band": "danger", "label": "Danger Zone", "drop_buffer": buf}


def stress_drops(correlated):
    return [0.01, 0.02, 0.05] if correlated else [0.1, 0.2, 0.3]


def build_stress_table(ltv, lt_ratio, correlated):
    rows = []
    for drop in stress_drops(correlated):
        projected = INF if drop >= 1 else ltv / (1 - drop)
        rows.append({"drop_pct": drop * 100, "projected_ltv_pct": projected * 100,
                     "crosses": projected >= lt_ratio})
    return rows


def vault_oracle_ui(vault):
    return oracle_to_ui(vault.get("oraclePriceLiquidate") or vault.get("oraclePrice"))


def token_usd_price(price):
    v = _num(price if price is not None else 0)
    return v if math.isfinite(v) else 0.0


def _js_locale(value, max_digits):
    """Like JS toLocaleString('en-US', {maximumFractionDigits: n}): rounds, drops trailing zeros."""
    s = "{:,.{d}f}".format(value, d=max_digits)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def format_pct(value, digits=2):
    if not math.isfinite(value):
        return "n/a"
    return "%.*f%%" % (digits, value)


def format_amount(value, digits=6):
    if not math.isfinite(value):
        return "n/a"
    if value == 0:
        return "0"
    if abs(value) >= 1000:
        return _js_locale(value, 2)
    if abs(value) >= 1:
        return _js_locale(value, 4)
    return _js_locale(value, digits)


def format_usd(value):
    if not math.isfinite(value):
        return "n/a"
    sign = "-" if value < 0 else ""
    return "%s$%s" % (sign, "{:,.2f}".format(abs(value)))


def format_as_of(dt=None):
    dt = dt or datetime.now(timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M UTC")


RANK = {"safe": 0, "watch": 1, "danger": 2, "liquidatable": 3}


def worst_band(bands):
    bands = list(bands)
    if not bands:
        return None
    worst = bands[0]
    for b in bands:
        if RANK[b] > RANK[worst]:
            worst = b
    return worst

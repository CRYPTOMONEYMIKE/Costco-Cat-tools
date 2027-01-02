"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/pricePath.ts."""

SLOT_SECONDS = 0.4


def interpolate_price(path, t):
    if len(path) == 0:
        return 0
    if t <= path[0]["t"]:
        return path[0]["price"]
    last = path[-1]
    if t >= last["t"]:
        return last["price"]
    for i in range(1, len(path)):
        prev = path[i - 1]
        nxt = path[i]
        if t <= nxt["t"]:
            span = (nxt["t"] - prev["t"]) or 1
            w = (t - prev["t"]) / span
            return prev["price"] + (nxt["price"] - prev["price"]) * w
    return last["price"]


def snipe_price_path(entry, exit_, hold_seconds):
    hold = max(hold_seconds, SLOT_SECONDS)
    peak = max(exit_, entry * 1.02)
    return [
        {"t": 0, "price": entry},
        {"t": hold * 0.5, "price": entry + (peak - entry) * 0.7},
        {"t": hold, "price": exit_},
        {"t": hold + SLOT_SECONDS, "price": exit_ * 0.985},
        {"t": hold + SLOT_SECONDS * 2, "price": min(entry * 0.99, exit_ * 0.94)},
        {"t": hold + 5, "price": min(entry * 0.95, exit_ * 0.91)},
        {"t": hold + 15, "price": min(entry * 0.9, exit_ * 0.86)},
        {"t": hold + 16, "price": min(entry * 0.84, exit_ * 0.8)},
        {"t": hold + 30, "price": min(entry * 0.78, exit_ * 0.74)},
        {"t": hold + 46, "price": min(entry * 0.72, exit_ * 0.68)},
    ]


def swing_price_path(entry, exit_, hold_seconds):
    hold = max(hold_seconds, 60)
    return [
        {"t": 0, "price": entry},
        {"t": min(15, hold * 0.05), "price": entry * 1.002},
        {"t": hold * 0.35, "price": entry + (exit_ - entry) * 0.4},
        {"t": hold, "price": exit_},
        {"t": hold + 15, "price": exit_ * 1.001},
        {"t": hold + 60, "price": exit_},
    ]


def path_for_hold(entry, exit_, hold_seconds, hold_blocks):
    if hold_blocks <= 2 or hold_seconds <= 8:
        return snipe_price_path(entry, exit_, hold_seconds)
    return swing_price_path(entry, exit_, hold_seconds)

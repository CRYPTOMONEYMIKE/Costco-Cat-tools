"""Test helper (Dec 29 2026): /tools now replies with category buttons. expand() turns that keyboard into the
category rows PLUS every tool button the categories open, so older per-tool tests can still check that their button
is reachable from /tools. Any other keyboard comes back unchanged."""


def expand(kb):
    flat = [b for row in (kb or []) for b in row]
    if not flat or not all(str(b.get("callback_data") or "").startswith("tools:cat:") for b in flat):
        return kb
    import free_tools_menu
    return list(kb) + [[dict(b)] for _cid, _label, btns in free_tools_menu.grouped() for b in btns]

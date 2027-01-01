"""Faithful port of the bubble-xray web app src/lib/clusters.ts (holder map + linked cluster analysis)."""
import math

from .known_accounts import is_infrastructure_label, label_address, label_holder

CLUSTER_HUES = [8, 32, 198, 280, 152, 48, 330, 220]
MAX_GRAPH_ONLY_NODES = 12
_MISSING = object()


def truthy(v):
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v != 0 and v == v
    if isinstance(v, str):
        return v != ""
    return True


def is_finite_js(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _get(obj, key, default=None):
    if isinstance(obj, dict):
        v = obj.get(key, _MISSING)
        return default if v is _MISSING else v
    return default


def _link_end(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("id")
    return None


class UnionFind:
    def __init__(self):
        self.parent = {}

    def add(self, i):
        if i not in self.parent:
            self.parent[i] = i

    def find(self, i):
        self.add(i)
        current = i
        while self.parent.get(current) != current:
            parent = self.parent.get(current)
            grand = self.parent.get(parent, parent)
            self.parent[current] = grand
            current = parent
        return current

    def union(self, a, b):
        ra = self.find(a)
        rb = self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _holder_key(holder):
    owner = holder.get("owner")
    return owner if truthy(owner) else holder.get("address")


def _pct_of(holder):
    pct = holder.get("pct")
    return pct if is_finite_js(pct) else 0


def _sum_top(holders, n):
    ordered = sorted(holders, key=lambda h: -h["pct"])
    total = 0
    for h in ordered[:n]:
        total = total + h["pct"]
    return total


def analyze_holders(report, graph):
    th = _get(report, "topHolders")
    holders = [h for h in th if isinstance(h, dict) and truthy(h.get("address"))] if isinstance(th, list) else []
    networks = graph if isinstance(graph, list) else []
    token = _get(report, "token")
    supply = _get(token, "supply", 0)
    if supply is None:
        supply = 0

    nodes_by_id = {}
    alias_to_id = {}

    for holder in holders:
        hid = _holder_key(holder)
        label = label_holder(holder, report)
        infra = is_infrastructure_label(label)
        owner = holder.get("owner", None)
        ui = holder.get("uiAmount", None)
        node = {
            "id": hid,
            "address": owner if truthy(owner) else holder.get("address"),
            "owner": owner,
            "pct": _pct_of(holder),
            "uiAmount": ui,
            "role": "infra" if infra else "regular",
            "label": label,
            "clusterId": None,
            "clusterIndex": None,
            "linkedIds": [],
            "insiderFlag": truthy(holder.get("insider")),
            "fromGraphOnly": False,
        }
        existing = nodes_by_id.get(hid)
        if existing is not None:
            existing["pct"] = existing["pct"] + node["pct"]
            existing["uiAmount"] = (existing["uiAmount"] if existing["uiAmount"] is not None else 0) + \
                (node["uiAmount"] if node["uiAmount"] is not None else 0)
            existing["insiderFlag"] = existing["insiderFlag"] or node["insiderFlag"]
            if node["role"] == "infra" and existing["role"] != "infra":
                existing["role"] = "infra"
                existing["label"] = node["label"]
            elif not existing["label"] and node["label"]:
                existing["label"] = node["label"]
        else:
            nodes_by_id[hid] = node
        alias_to_id[holder.get("address")] = hid
        if truthy(holder.get("owner")):
            alias_to_id[holder.get("owner")] = hid

    def resolve(raw):
        if raw in alias_to_id:
            return alias_to_id[raw]
        return raw if raw in nodes_by_id else None

    uf = UnionFind()
    for i in list(nodes_by_id.keys()):
        uf.add(i)

    raw_edges = []

    for network in networks:
        if not isinstance(network, dict):
            if network is None:
                continue
            nodes_list, links_list = [], []
        else:
            nodes_list = network.get("nodes") or []
            links_list = network.get("links") or []
        if not isinstance(nodes_list, list):
            nodes_list = []
        if not isinstance(links_list, list):
            links_list = []
        for node in nodes_list:
            if not isinstance(node, dict) or not truthy(node.get("id")):
                continue
            nid = node.get("id")
            if resolve(nid):
                continue
            label = label_address(nid, report)
            if is_infrastructure_label(label):
                continue
            holdings = node.get("holdings", 0)
            if holdings is None:
                holdings = 0
            try:
                if not (holdings > 0) or not (supply > 0):
                    continue
                pct = (holdings / supply) * 100
            except TypeError:
                continue
            if pct < 0.05:
                continue
            nodes_by_id[nid] = {
                "id": nid, "address": nid, "owner": nid, "pct": pct, "uiAmount": None,
                "role": "regular", "label": label, "clusterId": None, "clusterIndex": None,
                "linkedIds": [], "insiderFlag": True, "fromGraphOnly": True,
            }
            alias_to_id[nid] = nid
            uf.add(nid)

        for link in links_list:
            if not isinstance(link, dict):
                continue
            source_raw = _link_end(link.get("source"))
            target_raw = _link_end(link.get("target"))
            source = resolve(source_raw)
            if source is None and source_raw in nodes_by_id:
                source = source_raw
            target = resolve(target_raw)
            if target is None and target_raw in nodes_by_id:
                target = target_raw
            if not source or not target or source == target:
                continue
            sn = nodes_by_id.get(source)
            tn = nodes_by_id.get(target)
            if not sn or not tn:
                continue
            if sn["role"] == "infra" or tn["role"] == "infra":
                continue
            uf.union(source, target)
            raw_edges.append({"source": source, "target": target})

    graph_only = sorted([n for n in nodes_by_id.values() if n["fromGraphOnly"]], key=lambda n: -n["pct"])
    for extra in graph_only[MAX_GRAPH_ONLY_NODES:]:
        del nodes_by_id[extra["id"]]

    groups = {}
    for i in nodes_by_id.keys():
        root = uf.find(i)
        groups.setdefault(root, []).append(i)

    clusters = []
    for members in groups.values():
        wallets = [i for i in members if (nodes_by_id.get(i) or {}).get("role") != "infra"]
        if len(wallets) < 2:
            continue
        supply_pct = 0
        for i in wallets:
            supply_pct = supply_pct + ((nodes_by_id.get(i) or {}).get("pct") or 0)
        clusters.append({
            "id": "|".join(sorted(wallets)),
            "index": 0,
            "walletIds": wallets,
            "walletCount": len(wallets),
            "supplyPct": supply_pct,
            "hue": 0,
        })

    clusters.sort(key=lambda c: (-c["supplyPct"], -c["walletCount"]))
    for index, cluster in enumerate(clusters):
        cluster["index"] = index
        cluster["hue"] = CLUSTER_HUES[index % len(CLUSTER_HUES)]
        cluster["id"] = "cluster-%d" % (index + 1)
        for wid in cluster["walletIds"]:
            node = nodes_by_id.get(wid)
            if not node:
                continue
            node["role"] = "cluster"
            node["clusterId"] = cluster["id"]
            node["clusterIndex"] = index

    neighbor_map = {}
    edges = []
    seen_edge = set()
    for edge in raw_edges:
        if edge["source"] not in nodes_by_id or edge["target"] not in nodes_by_id:
            continue
        a = nodes_by_id[edge["source"]]
        b = nodes_by_id[edge["target"]]
        if not a["clusterId"] or a["clusterId"] != b["clusterId"]:
            continue
        key = ">".join(sorted([edge["source"], edge["target"]]))
        if key in seen_edge:
            continue
        seen_edge.add(key)
        edges.append({"source": edge["source"], "target": edge["target"], "clusterId": a["clusterId"]})
        neighbor_map.setdefault(edge["source"], {})[edge["target"]] = True
        neighbor_map.setdefault(edge["target"], {})[edge["source"]] = True

    for cluster in clusters:
        for wid in cluster["walletIds"]:
            node = nodes_by_id.get(wid)
            if not node:
                continue
            linked = []
            for i in cluster["walletIds"]:
                if i != wid and i not in linked:
                    linked.append(i)
            for nb in neighbor_map.get(wid, ()):
                if nb not in linked:
                    linked.append(nb)
            node["linkedIds"] = linked

    nodes = sorted(nodes_by_id.values(), key=lambda n: -n["pct"])
    merged = [n for n in nodes if not n["fromGraphOnly"]]
    top10_raw = _sum_top(merged, 10)
    top10_ex = _sum_top([n for n in merged if n["role"] != "infra"], 10)
    linked_wallet_count = sum(c["walletCount"] for c in clusters)
    linked_supply = 0
    for c in clusters:
        linked_supply = linked_supply + c["supplyPct"]

    return {
        "nodes": nodes,
        "edges": edges,
        "clusters": clusters,
        "top10RawPct": top10_raw,
        "top10ExInfraPct": top10_ex,
        "linkedClusterCount": len(clusters),
        "linkedWalletCount": linked_wallet_count,
        "linkedSupplyPct": linked_supply,
        "topClusterPct": clusters[0]["supplyPct"] if clusters else 0,
        "infraCount": len([n for n in nodes if n["role"] == "infra"]),
    }


def cluster_hue(index):
    return CLUSTER_HUES[index % len(CLUSTER_HUES)]

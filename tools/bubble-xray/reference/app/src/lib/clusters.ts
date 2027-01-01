import { isInfrastructureLabel, labelAddress, labelHolder } from "./knownAccounts";
import type {
  ClusterRollup,
  GraphLink,
  HolderAnalysis,
  HolderNode,
  InsiderNetwork,
  RugReport,
  TopHolder,
} from "./types";

const CLUSTER_HUES = [8, 32, 198, 280, 152, 48, 330, 220];
const MAX_GRAPH_ONLY_NODES = 12;

function linkEnd(value: GraphLink["source"]): string {
  return typeof value === "string" ? value : value.id;
}

class UnionFind {
  private parent = new Map<string, string>();

  add(id: string): void {
    if (!this.parent.has(id)) this.parent.set(id, id);
  }

  find(id: string): string {
    this.add(id);
    let current = id;
    while (this.parent.get(current) !== current) {
      const parent = this.parent.get(current)!;
      const grand = this.parent.get(parent) ?? parent;
      this.parent.set(current, grand);
      current = parent;
    }
    return current;
  }

  union(a: string, b: string): void {
    const ra = this.find(a);
    const rb = this.find(b);
    if (ra !== rb) this.parent.set(rb, ra);
  }
}

function holderKey(holder: TopHolder): string {
  return holder.owner || holder.address;
}

function pctOf(holder: TopHolder): number {
  return Number.isFinite(holder.pct) ? holder.pct : 0;
}

function sumTop(holders: Array<{ pct: number }>, n: number): number {
  return holders
    .slice()
    .sort((a, b) => b.pct - a.pct)
    .slice(0, n)
    .reduce((sum, holder) => sum + holder.pct, 0);
}

export function analyzeHolders(
  report: RugReport | null | undefined,
  graph: InsiderNetwork[] | null | undefined,
): HolderAnalysis {
  const holders = (report?.topHolders ?? []).filter((holder) => holder?.address);
  const networks = Array.isArray(graph) ? graph : [];
  const supply = report?.token?.supply ?? 0;

  const nodesById = new Map<string, HolderNode>();
  const aliasToId = new Map<string, string>();

  for (const holder of holders) {
    const id = holderKey(holder);
    const label = labelHolder(holder, report);
    const infra = isInfrastructureLabel(label);
    const node: HolderNode = {
      id,
      address: holder.owner || holder.address,
      owner: holder.owner ?? null,
      pct: pctOf(holder),
      uiAmount: holder.uiAmount ?? null,
      role: infra ? "infra" : "regular",
      label,
      clusterId: null,
      clusterIndex: null,
      linkedIds: [],
      insiderFlag: Boolean(holder.insider),
      fromGraphOnly: false,
    };
    const existing = nodesById.get(id);
    if (existing) {
      existing.pct += node.pct;
      existing.uiAmount = (existing.uiAmount ?? 0) + (node.uiAmount ?? 0);
      existing.insiderFlag = existing.insiderFlag || node.insiderFlag;
      if (node.role === "infra" && existing.role !== "infra") {
        existing.role = "infra";
        existing.label = node.label;
      } else if (!existing.label && node.label) {
        existing.label = node.label;
      }
    } else {
      nodesById.set(id, node);
    }
    aliasToId.set(holder.address, id);
    if (holder.owner) aliasToId.set(holder.owner, id);
  }

  const resolve = (raw: string): string | null => aliasToId.get(raw) ?? (nodesById.has(raw) ? raw : null);

  const uf = new UnionFind();
  for (const id of nodesById.keys()) uf.add(id);

  const rawEdges: Array<{ source: string; target: string }> = [];

  for (const network of networks) {
    for (const node of network.nodes ?? []) {
      if (!node?.id) continue;
      const mapped = resolve(node.id);
      if (mapped) continue;
      const label = labelAddress(node.id, report);
      if (isInfrastructureLabel(label)) continue;
      const holdings = node.holdings ?? 0;
      if (holdings <= 0 || supply <= 0) continue;
      const pct = (holdings / supply) * 100;
      if (pct < 0.05) continue;
      nodesById.set(node.id, {
        id: node.id,
        address: node.id,
        owner: node.id,
        pct,
        uiAmount: null,
        role: "regular",
        label,
        clusterId: null,
        clusterIndex: null,
        linkedIds: [],
        insiderFlag: true,
        fromGraphOnly: true,
      });
      aliasToId.set(node.id, node.id);
      uf.add(node.id);
    }

    for (const link of network.links ?? []) {
      const sourceRaw = linkEnd(link.source);
      const targetRaw = linkEnd(link.target);
      const source = resolve(sourceRaw) ?? (nodesById.has(sourceRaw) ? sourceRaw : null);
      const target = resolve(targetRaw) ?? (nodesById.has(targetRaw) ? targetRaw : null);
      if (!source || !target || source === target) continue;
      const sourceNode = nodesById.get(source);
      const targetNode = nodesById.get(target);
      if (!sourceNode || !targetNode) continue;
      if (sourceNode.role === "infra" || targetNode.role === "infra") continue;
      uf.union(source, target);
      rawEdges.push({ source, target });
    }
  }

  const graphOnly = [...nodesById.values()]
    .filter((node) => node.fromGraphOnly)
    .sort((a, b) => b.pct - a.pct);
  for (const extra of graphOnly.slice(MAX_GRAPH_ONLY_NODES)) {
    nodesById.delete(extra.id);
  }

  const groups = new Map<string, string[]>();
  for (const id of nodesById.keys()) {
    const root = uf.find(id);
    const list = groups.get(root) ?? [];
    list.push(id);
    groups.set(root, list);
  }

  const clusters: ClusterRollup[] = [];
  for (const members of groups.values()) {
    const wallets = members.filter((id) => nodesById.get(id)?.role !== "infra");
    if (wallets.length < 2) continue;
    const supplyPct = wallets.reduce((sum, id) => sum + (nodesById.get(id)?.pct ?? 0), 0);
    clusters.push({
      id: wallets.slice().sort().join("|"),
      index: 0,
      walletIds: wallets,
      walletCount: wallets.length,
      supplyPct,
      hue: 0,
    });
  }

  clusters.sort((a, b) => b.supplyPct - a.supplyPct || b.walletCount - a.walletCount);
  clusters.forEach((cluster, index) => {
    cluster.index = index;
    cluster.hue = CLUSTER_HUES[index % CLUSTER_HUES.length]!;
    cluster.id = `cluster-${index + 1}`;
    for (const walletId of cluster.walletIds) {
      const node = nodesById.get(walletId);
      if (!node) continue;
      node.role = "cluster";
      node.clusterId = cluster.id;
      node.clusterIndex = index;
    }
  });

  const neighborMap = new Map<string, Set<string>>();
  const edges: HolderAnalysis["edges"] = [];
  const seenEdge = new Set<string>();
  for (const edge of rawEdges) {
    if (!nodesById.has(edge.source) || !nodesById.has(edge.target)) continue;
    const a = nodesById.get(edge.source)!;
    const b = nodesById.get(edge.target)!;
    if (!a.clusterId || a.clusterId !== b.clusterId) continue;
    const key = [edge.source, edge.target].sort().join(">");
    if (seenEdge.has(key)) continue;
    seenEdge.add(key);
    edges.push({ source: edge.source, target: edge.target, clusterId: a.clusterId });
    if (!neighborMap.has(edge.source)) neighborMap.set(edge.source, new Set());
    if (!neighborMap.has(edge.target)) neighborMap.set(edge.target, new Set());
    neighborMap.get(edge.source)!.add(edge.target);
    neighborMap.get(edge.target)!.add(edge.source);
  }

  for (const cluster of clusters) {
    for (const walletId of cluster.walletIds) {
      const node = nodesById.get(walletId);
      if (!node) continue;
      const linked = new Set(cluster.walletIds.filter((id) => id !== walletId));
      for (const neighbor of neighborMap.get(walletId) ?? []) linked.add(neighbor);
      node.linkedIds = [...linked];
    }
  }

  const nodes = [...nodesById.values()].sort((a, b) => b.pct - a.pct);
  const mergedHolders = nodes.filter((node) => !node.fromGraphOnly);
  const top10RawPct = sumTop(mergedHolders, 10);
  const top10ExInfraPct = sumTop(
    mergedHolders.filter((node) => node.role !== "infra"),
    10,
  );

  const linkedWalletCount = clusters.reduce((sum, cluster) => sum + cluster.walletCount, 0);
  const linkedSupplyPct = clusters.reduce((sum, cluster) => sum + cluster.supplyPct, 0);

  return {
    nodes,
    edges,
    clusters,
    top10RawPct,
    top10ExInfraPct,
    linkedClusterCount: clusters.length,
    linkedWalletCount,
    linkedSupplyPct,
    topClusterPct: clusters[0]?.supplyPct ?? 0,
    infraCount: nodes.filter((node) => node.role === "infra").length,
  };
}

export function clusterHue(index: number): number {
  return CLUSTER_HUES[index % CLUSTER_HUES.length]!;
}

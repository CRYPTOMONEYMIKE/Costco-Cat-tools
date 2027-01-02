import { describe, expect, it } from "vitest";
import { analyzeHolders } from "./clusters";
import { getDemoGraph, getDemoReport } from "./presets";
import type { InsiderNetwork, RugReport, TopHolder } from "./types";

const holders: TopHolder[] = [
  { address: "tokA", owner: "walA", pct: 18.2 },
  { address: "tokB", owner: "walB", pct: 9.1 },
  { address: "tokC", owner: "walC", pct: 6.4 },
  { address: "tokD", owner: "walD", pct: 5.0 },
  { address: "tokE", owner: "walE", pct: 4.0 },
  { address: "tokPool", owner: "poolOwner", pct: 22.0 },
  { address: "tokLock", owner: "lockOwner", pct: 8.0 },
  { address: "tokF", owner: "walF", pct: 3.5 },
  { address: "tokG", owner: "walG", pct: 2.5 },
  { address: "tokH", owner: "walH", pct: 2.0 },
  { address: "tokI", owner: "walI", pct: 1.5 },
];

const report: RugReport = {
  mint: "Mint1111111111111111111111111111111111111",
  token: { supply: 1_000_000, decimals: 6 },
  topHolders: holders,
  knownAccounts: {
    poolOwner: { name: "Raydium Pool", type: "AMM" },
    lockOwner: { name: "Streamflow Vault", type: "LOCKER" },
  },
};

const graph: InsiderNetwork[] = [
  {
    net_id: "main",
    nodes: [{ id: "walA" }, { id: "walB" }, { id: "walC" }, { id: "poolOwner" }],
    links: [
      { source: "walA", target: "walB" },
      { source: "walB", target: "walC" },
      { source: "walC", target: "poolOwner" },
    ],
  },
  {
    net_id: "side",
    nodes: [{ id: "walD" }, { id: "walE" }],
    links: [{ source: "walD", target: "walE" }],
  },
];

describe("cluster grouping and supply rollup", () => {
  it("groups linked wallets and rolls supply up without counting pools", () => {
    const analysis = analyzeHolders(report, graph);
    expect(analysis.linkedClusterCount).toBe(2);
    expect(analysis.clusters[0]?.walletCount).toBe(3);
    expect(analysis.clusters[0]?.supplyPct).toBeCloseTo(18.2 + 9.1 + 6.4, 5);
    expect(analysis.clusters[1]?.supplyPct).toBeCloseTo(5.0 + 4.0, 5);
    expect(analysis.linkedWalletCount).toBe(5);
    expect(analysis.linkedSupplyPct).toBeCloseTo(18.2 + 9.1 + 6.4 + 5.0 + 4.0, 5);
    expect(analysis.topClusterPct).toBeCloseTo(33.7, 5);
    expect(analysis.edges.length).toBeGreaterThanOrEqual(3);
    const pool = analysis.nodes.find((node) => node.id === "poolOwner");
    expect(pool?.role).toBe("infra");
    expect(pool?.clusterId).toBeNull();
  });

  it("excludes labeled LP and locker wallets from top-10 concentration", () => {
    const analysis = analyzeHolders(report, graph);
    const rawTop = [22, 18.2, 9.1, 8, 6.4, 5, 4, 3.5, 2.5, 2];
    const exTop = [18.2, 9.1, 6.4, 5, 4, 3.5, 2.5, 2, 1.5];
    expect(analysis.top10RawPct).toBeCloseTo(rawTop.reduce((a, b) => a + b, 0), 5);
    expect(analysis.top10ExInfraPct).toBeCloseTo(exTop.reduce((a, b) => a + b, 0), 5);
    expect(analysis.top10ExInfraPct).toBeLessThan(analysis.top10RawPct);
    expect(analysis.infraCount).toBe(2);
  });

  it("returns no clusters when the insider graph is empty", () => {
    const analysis = analyzeHolders(report, []);
    expect(analysis.linkedClusterCount).toBe(0);
    expect(analysis.linkedWalletCount).toBe(0);
    expect(analysis.linkedSupplyPct).toBe(0);
    expect(analysis.topClusterPct).toBe(0);
    expect(analysis.edges).toEqual([]);
    expect(analysis.nodes.length).toBe(holders.length);
  });

  it("accepts lockerOwners as either an array or an object", () => {
    const withObject: RugReport = {
      ...report,
      lockerOwners: { lockOwner: { name: "vault" } },
    };
    const analysis = analyzeHolders(withObject, []);
    expect(analysis.nodes.find((node) => node.id === "lockOwner")?.role).toBe("infra");
  });

  it("treats a missing graph the same as an empty graph", () => {
    const analysis = analyzeHolders(report, null);
    expect(analysis.linkedClusterCount).toBe(0);
    expect(analysis.nodes.some((node) => node.role === "cluster")).toBe(false);
  });

  it("merges multi-account owners and rolls top-10 from the merged nodes", () => {
    const mergedReport: RugReport = {
      mint: "Mint1111111111111111111111111111111111111",
      topHolders: [
        { address: "tokA1", owner: "walA", pct: 7, uiAmount: 70, insider: false },
        { address: "tokA2", owner: "walA", pct: 6, uiAmount: 60, insider: true },
        { address: "tokPool", owner: "walA", pct: 5, uiAmount: 50, insider: false },
        { address: "tokB", owner: "walB", pct: 9, uiAmount: 90 },
        { address: "tokC", owner: "walC", pct: 4, uiAmount: 40 },
      ],
      knownAccounts: {
        tokPool: { name: "Raydium Pool", type: "AMM" },
      },
    };
    const analysis = analyzeHolders(mergedReport, []);
    const owner = analysis.nodes.find((node) => node.id === "walA");
    expect(analysis.nodes.filter((node) => node.id === "walA")).toHaveLength(1);
    expect(owner?.pct).toBeCloseTo(18, 5);
    expect(owner?.uiAmount).toBeCloseTo(180, 5);
    expect(owner?.insiderFlag).toBe(true);
    expect(owner?.role).toBe("infra");
    expect(owner?.label?.name).toBe("Raydium Pool");
    expect(analysis.top10RawPct).toBeCloseTo(18 + 9 + 4, 5);
    expect(analysis.top10ExInfraPct).toBeCloseTo(9 + 4, 5);
  });

  it("builds the offline demo with two linked clusters and labeled infrastructure", () => {
    const analysis = analyzeHolders(getDemoReport(), getDemoGraph());
    expect(analysis.linkedClusterCount).toBe(2);
    expect(analysis.topClusterPct).toBeCloseTo(16.8 + 9.6 + 7.1 + 4.4, 5);
    expect(analysis.nodes.some((node) => node.label?.name === "Raydium Pool")).toBe(true);
    expect(analysis.nodes.some((node) => node.label?.type === "LOCKER")).toBe(true);
    expect(analysis.nodes.find((node) => node.address.startsWith("9WzD"))?.role).toBe("infra");
  });
});

import type { BorrowPosition, Vault } from "../src/types";

export function makeVault(overrides: Partial<Vault> = {}): Vault {
  return {
    id: 1,
    address: "nMzVs8GiXMVUENEwkev7JZfDcCENmz18ScheeVRdnb1",
    supplyToken: {
      address: "So11111111111111111111111111111111111111112",
      name: "Wrapped SOL",
      symbol: "WSOL",
      uiSymbol: "SOL",
      decimals: 9,
      price: "100",
    },
    borrowToken: {
      address: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
      name: "USD Coin",
      symbol: "USDC",
      uiSymbol: "USDC",
      decimals: 6,
      price: "1",
    },
    collateralFactor: "800",
    liquidationThreshold: "850",
    liquidationPenalty: "100",
    oraclePrice: "100000000000000000",
    oraclePriceLiquidate: "100000000000000000",
    metadata: { pegged: false, hidden: false },
    ...overrides,
  };
}

export function makeLoopVault(): Vault {
  return makeVault({
    id: 4,
    address: "HfTjmfHGKEqZqKjqKjqKjqKjqKjqKjqKjqKjqKjqKjqK",
    supplyToken: {
      address: "jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v",
      name: "Jupiter Staked SOL",
      symbol: "JupSOL",
      uiSymbol: "JupSOL",
      decimals: 9,
      price: "120",
    },
    borrowToken: {
      address: "So11111111111111111111111111111111111111112",
      name: "Wrapped SOL",
      symbol: "WSOL",
      uiSymbol: "SOL",
      decimals: 9,
      price: "100",
    },
    collateralFactor: "940",
    liquidationThreshold: "950",
    liquidationPenalty: "10",
    oraclePrice: "1200000000000000",
    oraclePriceLiquidate: "1200000000000000",
    metadata: { pegged: true, hidden: false },
  });
}

export function makePosition(overrides: Partial<BorrowPosition> = {}): BorrowPosition {
  const vault = overrides.vault ?? makeVault();
  return {
    id: 7,
    vaultId: vault.id,
    address: "9tjzV49wccwf9A8J5fZ5josjWYnS41fUpNmcwqcqYrPF",
    supply: "1000000000",
    borrow: "40000000",
    isLiquidated: false,
    isSupplyPosition: false,
    dustBorrow: "0",
    ownerAddress: "HYbxGkNvEwvZ14RzJHPB9h3dWfXjxwAEhkyzJRHx1hBf",
    vault,
    ...overrides,
  };
}

export function jpegSize(bytes: Uint8Array): { width: number; height: number } {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let offset = 2;
  while (offset < bytes.length) {
    if (bytes[offset] !== 0xff) break;
    const marker = bytes[offset + 1];
    const length = view.getUint16(offset + 2);
    if (marker === 0xc0 || marker === 0xc1 || marker === 0xc2) {
      return {
        height: view.getUint16(offset + 5),
        width: view.getUint16(offset + 7),
      };
    }
    offset += 2 + length;
  }
  throw new Error("JPEG size markers not found");
}


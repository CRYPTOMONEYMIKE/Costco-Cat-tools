import { NextResponse } from "next/server";
import { detectSecretMaterial, detectWalletInput } from "@/lib/detect";
import { scanPublicWallet } from "@/lib/scan";
import type { EvmChainId } from "@/lib/types";

export const runtime = "nodejs";

const WINDOW_MS = 60_000;
const MAX_HITS = 20;
const hits = new Map<string, { count: number; resetAt: number }>();

function clientKey(request: Request): string {
  return request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "local";
}

function allow(key: string): boolean {
  const now = Date.now();
  const current = hits.get(key);
  if (!current || current.resetAt < now) {
    hits.set(key, { count: 1, resetAt: now + WINDOW_MS });
    return true;
  }
  if (current.count >= MAX_HITS) return false;
  current.count += 1;
  return true;
}

function isChainId(value: unknown): value is EvmChainId {
  return value === "1" || value === "8453" || value === "42161" || value === "56" || value === "137";
}

export async function POST(request: Request) {
  if (!allow(clientKey(request))) {
    return NextResponse.json(
      {
        ok: false,
        status: "rate_limit",
        message: "Too many lookups from this network. Wait a minute and try again.",
      },
      { status: 429 },
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { ok: false, status: "invalid", message: "Send a public wallet address as JSON." },
      { status: 400 },
    );
  }

  const address = typeof body === "object" && body && "address" in body ? String((body as { address: unknown }).address ?? "") : "";
  const chainIdRaw = typeof body === "object" && body && "chainId" in body ? (body as { chainId: unknown }).chainId : "1";

  if (detectSecretMaterial(address)) {
    return NextResponse.json(
      {
        ok: false,
        status: "invalid",
        message:
          "STOP. That looks like a seed phrase or private key. This site never needs those. Never paste a seed phrase or private key on any website.",
      },
      { status: 400 },
    );
  }

  const detected = detectWalletInput(address);
  if (detected.blocked || detected.kind === "invalid") {
    return NextResponse.json(
      {
        ok: false,
        status: "invalid",
        message: detected.blocked ? detected.message : detected.message,
      },
      { status: 400 },
    );
  }

  const chainId = isChainId(chainIdRaw) ? chainIdRaw : "1";
  const outcome = await scanPublicWallet({
    address: detected.address,
    chainId,
    mode: "server",
  });

  return NextResponse.json(outcome, { status: outcome.ok ? 200 : 502 });
}

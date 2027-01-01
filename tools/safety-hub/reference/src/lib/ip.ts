export function parseIpv4(hostname: string): number[] | null {
  if (!/^\d{1,3}(?:\.\d{1,3}){3}$/.test(hostname)) return null;
  const parts = hostname.split(".").map(Number);
  if (parts.some((part) => part > 255)) return null;
  return parts;
}

export function isCgnatIpv4(parts: number[]): boolean {
  const [a, b] = parts;
  return a === 100 && b !== undefined && b >= 64 && b <= 127;
}

export function isPrivateOrReservedIpv4(parts: number[]): boolean {
  const [a, b] = parts;
  if (a === 0 || a === 10 || a === 127) return true;
  if (a === 169 && b === 254) return true;
  if (a === 172 && b !== undefined && b >= 16 && b <= 31) return true;
  if (a === 192 && b === 168) return true;
  if (a === 198 && (b === 18 || b === 19)) return true;
  if (isCgnatIpv4(parts)) return true;
  if (a !== undefined && a >= 224) return true;
  return false;
}

function parseHextet(part: string): number | null {
  if (!/^[0-9a-f]{1,4}$/i.test(part)) return null;
  return Number.parseInt(part, 16);
}

export function parseIpv6(hostname: string): number[] | null {
  let host = hostname.trim().toLowerCase().replace(/^\[|\]$/g, "");
  const zone = host.indexOf("%");
  if (zone >= 0) host = host.slice(0, zone);
  if (!host.includes(":")) return null;

  let ipv4Tail: number[] | null = null;
  const lastColon = host.lastIndexOf(":");
  const maybeV4 = host.slice(lastColon + 1);
  if (maybeV4.includes(".")) {
    ipv4Tail = parseIpv4(maybeV4);
    if (!ipv4Tail) return null;
    host = `${host.slice(0, lastColon)}:${((ipv4Tail[0]! << 8) | ipv4Tail[1]!).toString(16)}:${((ipv4Tail[2]! << 8) | ipv4Tail[3]!).toString(16)}`;
  }

  const halves = host.split("::");
  if (halves.length > 2) return null;
  const left = halves[0] ? halves[0].split(":") : [];
  const right = halves.length === 2 && halves[1] ? halves[1].split(":") : [];
  if (left.some((part) => part === "") || right.some((part) => part === "")) return null;

  const missing = 8 - (left.length + right.length);
  if (halves.length === 1 && missing !== 0) return null;
  if (halves.length === 2 && missing < 0) return null;

  const parts = [
    ...left,
    ...Array(halves.length === 2 ? missing : 0).fill("0"),
    ...right,
  ];
  if (parts.length !== 8) return null;
  const hextets = parts.map(parseHextet);
  if (hextets.some((value) => value === null)) return null;
  return hextets as number[];
}

function mappedIpv4(hextets: number[]): number[] | null {
  const prefixZero = hextets.slice(0, 5).every((part) => part === 0);
  if (prefixZero && hextets[5] === 0xffff) {
    return [hextets[6]! >> 8, hextets[6]! & 0xff, hextets[7]! >> 8, hextets[7]! & 0xff];
  }
  return null;
}

export function classifyIpHost(hostname: string): "stop" | "caution" | null {
  const ipv4 = parseIpv4(hostname);
  if (ipv4) return isPrivateOrReservedIpv4(ipv4) ? "stop" : "caution";

  const ipv6 = parseIpv6(hostname);
  if (!ipv6) return null;

  const mapped = mappedIpv4(ipv6);
  if (mapped) return isPrivateOrReservedIpv4(mapped) ? "stop" : "caution";

  const first = ipv6[0]!;
  const allZero = ipv6.every((part) => part === 0);
  const loopback = ipv6.slice(0, 7).every((part) => part === 0) && ipv6[7] === 1;
  const linkLocal = (first & 0xffc0) === 0xfe80;
  const ula = (first & 0xfe00) === 0xfc00;
  const multicast = (first & 0xff00) === 0xff00;
  if (allZero || loopback || linkLocal || ula || multicast) return "stop";
  return "caution";
}

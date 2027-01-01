import type { Metadata } from "next";
import { headers } from "next/headers";
import "./globals.css";

export const metadata: Metadata = {
  title: "Costco Cat Rent Reclaim",
  description:
    "Read-only Solana rent estimator. Paste a public wallet address to see empty token accounts, frozen traps, and fake incinerator links. Never connects a wallet.",
  icons: { icon: "/cat.svg" },
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="en">
      <head>
        <meta property="og:title" content="Costco Cat Rent Reclaim" />
        <meta property="og:image" content="/og.jpg" />
        <meta property="og:image:type" content="image/jpeg" />
        <meta property="og:image:width" content="1200" />
        <meta property="og:image:height" content="630" />
        <meta name="twitter:card" content="summary_large_image" />
      </head>
      <body data-nonce={nonce}>{children}</body>
    </html>
  );
}

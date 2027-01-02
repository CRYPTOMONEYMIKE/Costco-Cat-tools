import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Poison Radar · Costco Cat Address Poisoning Checker",
  description:
    "100% read-only Solana address poisoning history checker and before-you-paste address diff tool. Never connects a wallet.",
  icons: { icon: "/favicon.svg" },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <head>
        <meta property="og:title" content="Poison Radar" />
        <meta property="og:image" content="/og.jpg" />
        <meta property="og:image:type" content="image/jpeg" />
        <meta property="og:image:width" content="1200" />
        <meta property="og:image:height" content="630" />
        <meta name="twitter:card" content="summary_large_image" />
      </head>
      <body>{children}</body>
    </html>
  );
}

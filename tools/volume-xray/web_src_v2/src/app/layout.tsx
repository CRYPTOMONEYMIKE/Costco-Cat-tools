import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Costco Cat Organic Volume & Wash-Trade X-Ray",
  description:
    "Paste a token contract and see whether trading volume looks organic or painted by wash-trade bots. 100% read-only. No wallet needed.",
  icons: { icon: "/favicon.svg" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta property="og:title" content="Costco Cat Organic Volume & Wash-Trade X-Ray" />
        <meta
          property="og:description"
          content="Paste a token contract and see whether trading volume looks organic or painted by wash-trade bots."
        />
        <meta property="og:image" content="/og.jpg" />
        <meta property="og:image:type" content="image/jpeg" />
        <meta property="og:image:width" content="1200" />
        <meta property="og:image:height" content="630" />
        <meta name="twitter:card" content="summary_large_image" />
        <meta name="twitter:title" content="Costco Cat Organic Volume & Wash-Trade X-Ray" />
        <meta name="twitter:image" content="/og.jpg" />
      </head>
      <body>{children}</body>
    </html>
  );
}

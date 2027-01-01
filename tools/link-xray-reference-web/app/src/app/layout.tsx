import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Costco Cat Link X-Ray",
  description: "Read-only phishing link and fake airdrop inspector. NFA · Research aid only.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

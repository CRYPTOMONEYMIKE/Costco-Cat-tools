export const DEMO_PHISHING_URL = "https://ph\u0430ntom-claim.example/free-airdrop";
export const DEMO_SOLANA_MINT = "79t3uDwfPMnJEgybg7XzsLd54wDyrhskVwhgnmjkRAXj";
export const DEMO_EVM_WALLET = "0xf1c710a1000000000000000000000000dec0de01";

export const DEMOS = [
  {
    id: "phishing",
    label: "Try Fictional Phishing URL",
    value: DEMO_PHISHING_URL,
  },
  {
    id: "solana",
    label: "Try Fictional Solana Mint",
    value: DEMO_SOLANA_MINT,
  },
  {
    id: "evm",
    label: "Try Fictional EVM Wallet",
    value: DEMO_EVM_WALLET,
  },
] as const;

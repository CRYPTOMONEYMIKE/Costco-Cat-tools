"""Dated fallback list of verified issuer mints (Backed / xStocks), from the approved stock-check web app
(Dec 23 2026). Used when Jupiter search is unavailable or does not return the issuer token."""

KNOWN_ISSUERS = [
    {"symbol": "TSLAx", "name": "Tesla xStock", "mint": "XsDoVfqeBukxuZHWhdvWHBhgEHjGNst4MLodqsJHzoB", "issuer": "Backed / xStocks"},
    {"symbol": "NVDAx", "name": "NVIDIA xStock", "mint": "Xsc9qvGR1efVDFGLrVsmkzv3qi45LTBjeUKSPmx9qEh", "issuer": "Backed / xStocks"},
    {"symbol": "AAPLx", "name": "Apple xStock", "mint": "XsbEhLAtcf6HdfpFZ5xEMdqW8nfAvcsP5bdudRLJzJp", "issuer": "Backed / xStocks"},
    {"symbol": "SPYx", "name": "SP500 xStock", "mint": "XsoCS1TfEyfFhfvj8EtZ528L3CaKBDBRqRapnBbDF2W", "issuer": "Backed / xStocks"},
    {"symbol": "MSFTx", "name": "Microsoft xStock", "mint": "XspzcW1PRtgf6Wj92HCiZdjzKCyFekVD8P5Ueh3dRMX", "issuer": "Backed / xStocks"},
    {"symbol": "METAx", "name": "Meta xStock", "mint": "Xsa62P5mvPszXL1krVUnU5ar38bBSVcWAB6fmPCo5Zu", "issuer": "Backed / xStocks"},
    {"symbol": "COINx", "name": "Coinbase xStock", "mint": "Xs7ZdzSHLU9ftNJsii5fCeJhoRWSC32SQGzGQtePxNu", "issuer": "Backed / xStocks"},
    {"symbol": "MSTRx", "name": "MicroStrategy xStock", "mint": "XsP7xzNPvEHS1m6qfanPUGjNmdnmsLKEoNAnHjdxxyZ", "issuer": "Backed / xStocks"},
]
BY_MINT = {k["mint"]: k for k in KNOWN_ISSUERS}
BY_SYMBOL = {k["symbol"].lower(): k for k in KNOWN_ISSUERS}

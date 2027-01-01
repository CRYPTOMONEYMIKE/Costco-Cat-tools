#!/usr/bin/env python3
"""Red-flag rules for the Fake AI Trading-Bot Detector.

Each rule: id, group, severity, points, title (plain English), detail (technical), patterns.
Groups: profit (unrealistic / guaranteed profit), theft (wallet-drainer & credential theft),
        source (website / domain / repo red flags), social (fabricated proof & social engineering).
"""
import re

I = re.I

RULES = [
    # ---------------- unrealistic / guaranteed profit ----------------
    dict(id="guaranteed_profit", group="profit", severity="high", points=25,
         title="Promises guaranteed profit",
         detail="Claims guaranteed profit, returns, or income. No real trading bot can promise this.",
         pats=[r"guarantee[sd]?\s+(?:\w+\s+){0,3}?(?:profit|profits|return|returns|income|gain|gains|roi|payout|earnings)",
               r"(?:profit|profits|returns|income|roi)\s+(?:is|are)\s+guarantee",
               r"money[- ]back guarantee.{0,40}(?:profit|bot|trad)"]),
    dict(id="daily_roi", group="profit", severity="high", points=25,
         title="Promises a fixed profit every day",
         detail="Promises a daily/weekly percentage (e.g. '5-20% daily'). Steady daily returns like that are a classic scam promise.",
         pats=[r"\d+(?:\.\d+)?\s*(?:[-\u2013to]+\s*\d+(?:\.\d+)?)?\s*%\s*(?:\w+\s+){0,2}?(?:daily|per day|a day|every day|/\s*day|each day)",
               r"(?:daily|per day|every day)\s+(?:profit|profits|returns?|roi|income|earnings)\s*(?:of|:)?\s*\d+\s*%",
               r"\d+\s*%\s*(?:\w+\s+){0,2}?(?:weekly|per week|a week|monthly|per month)"]),
    dict(id="zero_loss", group="profit", severity="high", points=22,
         title="Claims zero losses or a 100% win rate",
         detail="Says 'zero loss', 'no losses', '100% win rate', or 'never loses'. Every real trading strategy has losing trades.",
         pats=[r"\b(?:zero|0|no)\s+(?:loss|losses|losing trades|risk of loss)\b",
               r"\b100\s*%\s*(?:win|winning|success|accuracy|accurate|profitable)",
               r"\bnever\s+(?:loses|lost|a losing)", r"\bwin\s*rate\s*(?:of|:)?\s*(?:9[5-9]|100)\s*%"]),
    dict(id="risk_free", group="profit", severity="high", points=20,
         title="Calls it risk-free",
         detail="Calls the bot or its arbitrage/MEV strategy 'risk-free' or 'no risk'. Trading always has risk.",
         pats=[r"\brisk[- ]free\b", r"\bno[- ]risk\b", r"\bzero[- ]risk\b", r"\bwithout\s+(?:any\s+)?risk\b"]),
    dict(id="passive_ai", group="profit", severity="medium", points=12,
         title="Sells 'passive income' from an AI bot",
         detail="Pitches passive income, automatic profits, or 'let the AI trade for you' with no effort.",
         pats=[r"passive\s+income", r"automatic(?:ally)?\s+(?:profit|profits|earn|earnings|income|money)",
               r"(?:ai|bot)\s+(?:\w+\s+){0,3}?trades?\s+for\s+you", r"earn\s+(?:while|whilst)\s+you\s+sleep",
               r"make\s+money\s+(?:while|whilst)\s+you\s+sleep", r"set\s+it\s+and\s+forget\s+it.{0,40}(?:profit|earn)"]),
    dict(id="multiply_money", group="profit", severity="high", points=22,
         title="Promises to multiply your money",
         detail="Promises to double/triple your crypto or turn a small deposit into a huge amount.",
         pats=[r"\b(?:double|triple|2x|3x|5x|10x|100x)\s+(?:your\s+)?(?:money|crypto|sol|eth|btc|usdt|investment|deposit|funds)",
               r"turn\s+\$?\d+\s*(?:\w+)?\s+into\s+\$?\d", r"\d+x\s+(?:your\s+)?(?:money|investment)\s+in\s+\d+"]),
    # ---------------- wallet drainer & credential theft ----------------
    dict(id="seed_phrase", group="theft", severity="critical", points=60,
         title="Asks for your seed / recovery phrase",
         detail="Asks you to enter, paste, import, or send a seed phrase, recovery phrase, or mnemonic. Whoever has it owns the wallet.",
         pats=[r"(?:enter|paste|input|provide|send|share|submit|import|type|verify|validate|confirm|sync|connect)\s+(?:\w+\s+){0,3}?(?:seed|recovery|secret|mnemonic|backup)\s*(?:phrase|words|key)?",
               r"(?:seed|recovery|mnemonic)\s*(?:phrase|words)?\s+(?:is\s+)?(?:required|needed)",
               r"(?:seed|recovery)\s+phrase.{0,30}(?:to\s+(?:activate|connect|verify|start|unlock|claim))"]),
    dict(id="private_key", group="theft", severity="critical", points=60,
         title="Asks for your private key or wallet export",
         detail="Asks for a private key, keystore file, or wallet export/JSON. That gives full control of the wallet.",
         pats=[r"(?:enter|paste|input|provide|send|share|submit|import|type|upload|export)\s+(?:\w+\s+){0,3}?(?:private\s*key|privkey|keystore|wallet\s*(?:json|export|file))",
               r"private\s*key\s+(?:is\s+)?(?:required|needed)",
               r"(?:private\s*key|keystore).{0,30}to\s+(?:activate|connect|verify|start|unlock|import)"]),
    dict(id="api_withdraw", group="theft", severity="critical", points=55,
         title="Wants exchange API keys with withdrawal permission",
         detail="Asks for exchange API keys with withdrawal (or transfer) permission enabled. That lets it move your funds off the exchange.",
         pats=[r"api\s*keys?.{0,80}withdraw", r"withdraw\w*\s+(?:permission|access|rights|enabled).{0,60}api",
               r"enable\s+(?:the\s+)?withdraw\w*.{0,40}api", r"api.{0,40}(?:with|including)\s+withdraw"]),
    dict(id="code_payload", group="theft", severity="critical", points=45,
         title="Hidden or obfuscated code (eval / base64 / exec)",
         detail="Contains eval/exec, base64 decoding, atob, char-code tricks, or heavily obfuscated code. Scam bot downloads hide wallet stealers this way.",
         pats=[r"\beval\s*\(", r"\bexec\s*\(", r"\batob\s*\(", r"\bnew\s+Function\s*\(",
               r"base64[._]?(?:b64)?decode", r"Buffer\.from\([^)]{0,80}['\"]base64['\"]",
               r"(?:\\x[0-9a-f]{2}){8,}", r"(?:\\u[0-9a-f]{4}){8,}", r"child_process", r"\bexecSync\s*\(",
               r"fromCharCode\s*\((?:\s*\d+\s*,){6,}"]),
    dict(id="stealer_targets", group="theft", severity="critical", points=50,
         title="Code looks for wallet files or browser secrets",
         detail="Code touches wallet extension storage, keystore folders, browser cookies/passwords, or sends files to a webhook/Telegram bot.",
         pats=[r"nkbihfbeogaeaoehlefnkodbefgpgknn", r"bfnaelmomeimhlpmgjnjophhpkkoljpa", r"wallet\.dat",
               r"Login Data", r"Local Extension Settings", r"discord(?:app)?\.com/api/webhooks",
               r"api\.telegram\.org/bot", r"\.electrum", r"exodus\.wallet"]),
    dict(id="approval_drain", group="theft", severity="critical", points=50,
         title="Asks for a token approval that can drain the wallet",
         detail="Uses setApprovalForAll, unlimited approve (MaxUint / 0xfff...), permit/permit2 signatures, or sweeps the whole balance.",
         pats=[r"setApprovalForAll\s*\(", r"approve\s*\([^)]{0,80}(?:MaxUint|0xf{20,}|2\s*\*\*\s*256\s*-\s*1|UINT256_MAX|-1\s*\))",
               r"\bpermit2?\b.{0,40}(?:sign|signature)", r"transfer\s*\(\s*\w+\s*,\s*\w+\.balanceOf",
               r"\.balance\s*\)\s*(?:\w+\.)?transfer", r"sweep\s+(?:the\s+)?(?:wallet|funds|balance)"]),
    dict(id="remix_mev", group="theft", severity="critical", points=45,
         title="Fake Remix 'front-run / MEV bot' contract",
         detail="Solidity 'MEV / front-run / sandwich bot' code meant to be pasted into Remix and funded. These hide the scammer's address and send your deposit to it.",
         pats=[r"pragma\s+solidity[\s\S]{0,6000}?(?:front[- ]?run|mev|sandwich|arbitrage|back[- ]?run)[\s\S]{0,6000}?(?:payable|deposit|msg\.value|withdraw)",
               r"(?:front[- ]?run|mev|sandwich)[\s\S]{0,3000}?pragma\s+solidity[\s\S]{0,6000}?(?:payable|deposit|msg\.value)"]),
    dict(id="hidden_recipient", group="theft", severity="critical", points=50,
         title="Hidden recipient address built inside the code",
         detail="Builds an address from pieces (string/hex concatenation, abi.encodePacked, bytes20/uint160 casts) so the real receiver is hard to see.",
         pats=[r"abi\.encodePacked\s*\([^)]{0,200}(?:0x[0-9a-f]{4,}|hex)",
               r"address\s*\(\s*uint160\s*\(\s*(?:bytes20|uint256)",
               r"string\s*\(\s*abi\.encodePacked", r"parseAddr\s*\(", r"_hexToAddress",
               r"hex['\"][0-9a-f]{6,}['\"]\s*(?:,|\))[\s\S]{0,200}?hex['\"][0-9a-f]{6,}['\"]"]),
    dict(id="deploy_and_fund", group="theft", severity="high", points=25,
         title="Tells you to deploy the contract and deposit crypto",
         detail="Instructions say to paste code into Remix, deploy, and deposit ETH/BNB to 'start the bot'. In these scams the deposit goes to the scammer.",
         pats=[r"remix(?:\.ethereum\.org|\s+ide)?.{0,200}(?:deploy|deposit|fund)",
               r"(?:deploy|compile).{0,120}(?:deposit|send|fund)\s+(?:\w+\s+){0,3}?(?:eth|bnb|matic|crypto)",
               r"start\s*\(\s*\)\s*(?:function)?.{0,80}(?:deposit|payable)"]),
    dict(id="download_app", group="theft", severity="medium", points=12,
         title="Asks you to download or run a program",
         detail="Asks you to download an app, .exe, .apk, browser extension file, or run a script/command. Fake bot downloads often carry wallet stealers.",
         pats=[r"download\s+(?:the\s+|our\s+)?(?:bot|app|software|program|file|installer|client)",
               r"\.(?:exe|apk|msi|dmg|scr)\b", r"(?:curl|wget)\s+[^\s|]+\s*\|\s*(?:ba)?sh",
               r"npm\s+i(?:nstall)?\s+(?:-g\s+)?[\w@/-]*(?:mev|sniper|bot)", r"run\s+(?:this|the)\s+(?:script|command)"]),
    # ---------------- website / domain / repo ----------------
    dict(id="upfront_fee", group="source", severity="high", points=25,
         title="Asks for an upfront fee, unlock fee, or deposit to activate",
         detail="Asks you to pay a fee, deposit, or 'gas' to activate, unlock, upgrade, or withdraw. Real tools don't hold your money until you pay more.",
         pats=[r"(?:activation|unlock|upgrade|release|verification|withdrawal|processing|gas)\s+fee",
               r"(?:deposit|send|pay)\s+(?:\w+\s+){0,3}?\d+(?:\.\d+)?\s*(?:sol|eth|bnb|usdt|btc)\s+(?:\w+\s+){0,2}?to\s+(?:activate|start|unlock|begin|verify|access)",
               r"pay\s+(?:a\s+|the\s+)?(?:small\s+)?fee\s+to\s+(?:activate|unlock|withdraw|start)",
               r"(?:one[- ]time|upfront|initial)\s+(?:fee|payment|deposit)"]),
    dict(id="withdraw_locked", group="social", severity="critical", points=45,
         title="Withdrawals locked until you pay or upgrade",
         detail="Says withdrawals are locked, frozen, or pending until you upgrade, pay tax/fees, or deposit more. This is how advance-fee scams keep taking money.",
         pats=[r"withdraw\w*\s+(?:is|are|will be|been)?\s*(?:locked|frozen|blocked|disabled|on hold|pending)",
               r"(?:locked|frozen)\s+(?:until|till)\s+(?:you\s+)?(?:upgrade|pay|deposit|verify)",
               r"pay\s+(?:the\s+)?(?:tax|fee)\s+(?:to|before)\s+withdraw"]),
    dict(id="dm_only", group="source", severity="medium", points=12,
         title="Pushes you into private DMs",
         detail="Tells you to DM, PM, or message privately to get the bot or 'access'. Scammers move victims to private chats.",
         pats=[r"\b(?:dm|pm)\s+(?:me|us|him|her|them|for|to)\b", r"message\s+(?:me|us)\s+(?:privately|directly|on telegram)",
               r"inbox\s+(?:me|us)", r"contact\s+(?:me|us)\s+(?:on|via)\s+(?:telegram|whatsapp)"]),
    dict(id="urgency", group="source", severity="medium", points=10,
         title="Pressures you to act fast",
         detail="Uses urgency or scarcity ('limited spots', 'only today', 'hurry') so you don't stop to check.",
         pats=[r"limited\s+(?:spots|slots|time|offer|access)", r"\bhurry\b", r"only\s+\d+\s+(?:spots|slots|places|left)",
               r"(?:offer|access|spots?)\s+(?:ends|closes|expires)\s+(?:today|soon|tonight|in\s+\d+)",
               r"last\s+chance", r"act\s+(?:now|fast)"]),
    dict(id="copycat_repo", group="source", severity="medium", points=12,
         title="Copycat MEV / sniper bot template",
         detail="Looks like one of the many copy-paste 'MEV bot', 'sandwich bot', or 'sniper bot' templates spread on GitHub and YouTube to steal deposits.",
         pats=[r"(?:mev|sandwich|front[- ]?run(?:ning)?|sniper|arbitrage)\s*(?:bot)?\s*(?:v\d|template|source\s*code|solidity|script)",
               r"(?:free|download)\s+(?:\w+\s+){0,2}?(?:mev|sandwich|sniper)\s+bot",
               r"ethereum[- ]mev[- ]bot", r"mev[- ]bot[- ](?:solidity|source)"]),
    dict(id="no_track_record", group="source", severity="low", points=5,
         title="No verifiable on-chain track record shown",
         detail="Talks about profits but shows no public wallet or transaction history anyone can check.",
         pats=[r"(?:secret|private|exclusive)\s+(?:strategy|algorithm|method)"]),
    # ---------------- fabricated proof / social engineering ----------------
    dict(id="vip_signals", group="social", severity="medium", points=12,
         title="Sells 'VIP' signals or a paid group",
         detail="Pushes VIP signals, a premium group, or paid access. Scam funnels often start here.",
         pats=[r"\bvip\s+(?:signals?|group|channel|access|members?)", r"premium\s+signals?", r"join\s+(?:our|the)\s+(?:vip|premium|exclusive)"]),
    dict(id="fake_testimonials", group="social", severity="medium", points=10,
         title="Uses testimonials or screenshots as proof",
         detail="Relies on testimonials, profit screenshots, or 'students made $X' claims. These are easy to fake.",
         pats=[r"testimonials?", r"profit\s+screenshots?", r"(?:students|members|users)\s+(?:are\s+)?(?:made|making|earned|earning)\s+\$?\d",
               r"see\s+(?:my|our)\s+(?:results|proof|profits)", r"\bpayout\s+proof"]),
    dict(id="impersonation", group="social", severity="high", points=20,
         title="Claims to be an official bot or a famous person",
         detail="Says it is the 'official' bot, or uses a celebrity/company name to look legit. Impersonation is common in fake-bot scams.",
         pats=[r"official\s+(?:\w+\s+){0,2}?(?:bot|ai|trading)", r"(?:elon|musk|trump|mr\.? beast|mrbeast|saylor|cz)\s+(?:\w+\s+){0,3}?(?:bot|ai|trad)",
               r"(?:endorsed|backed|partnered)\s+by\s+(?:elon|tesla|binance|coinbase|openai)"]),
    dict(id="giveaway", group="social", severity="medium", points=12,
         title="Promises free crypto or a giveaway",
         detail="Promises free SOL/ETH/USDT or a giveaway tied to the bot.",
         pats=[r"free\s+(?:sol|eth|usdt|crypto|btc)\b", r"giveaway"]),
]

NEGATIONS = re.compile(r"(?:never|don'?t|do not|does not|doesn'?t|won'?t|will not|not|no one|nobody|cannot|can'?t)\s+(?:\w+\s+){0,3}$", I)
NEGATABLE = {"seed_phrase", "private_key", "api_withdraw", "guaranteed_profit", "risk_free", "daily_roi", "zero_loss",
             "upfront_fee", "multiply_money", "passive_ai"}

COMPILED = []
for r in RULES:
    COMPILED.append((r, [re.compile(p, I) for p in r["pats"]]))


def _negated(text, start):
    before = text[max(0, start - 40):start]
    return bool(NEGATIONS.search(before))


def find_text_flags(text):
    """Return a list of triggered rule dicts (without 'pats'), each with a short evidence snippet."""
    hits = []
    for rule, pats in COMPILED:
        for p in pats:
            for m in p.finditer(text):
                if rule["id"] in NEGATABLE and _negated(text, m.start()):
                    continue
                snip = text[max(0, m.start() - 20): m.end() + 20].replace("\n", " ")
                snip = re.sub(r"\s+", " ", snip).strip()
                hits.append({k: v for k, v in rule.items() if k != "pats"} | {"evidence": snip[:120]})
                break
            else:
                continue
            break
    return hits

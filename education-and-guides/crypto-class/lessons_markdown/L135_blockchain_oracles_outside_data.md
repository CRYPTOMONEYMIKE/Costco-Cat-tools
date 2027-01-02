# L135: 🔮 Blockchain oracles: how smart contracts get information from outside the blockchain

DRAFT, written Dec 16 2026. Nothing posted, uploaded or scheduled.

## 1. Telegram Crypto Class lesson post (11 AM PT Crypto Class topic)

```
📚 Crypto Class #135

🔮 Blockchain oracles: how smart contracts get information from outside the blockchain

A blockchain can see what happens on its own ledger, like balances and transfers. It can't see things outside it, like the price of a coin on exchanges, the weather, or the result of a sports game. A blockchain oracle is a service that brings outside information onto a blockchain so smart contracts can use it.

Where oracles are used:
• Lending apps use price data to know when a loan's collateral is worth too little. (Lesson 79 covers lending and collateral.)
• Some stablecoins and tokenized assets rely on price data.
• Some apps settle bets or contracts based on real-world results. (Lesson 94 mentions a referee system, sometimes called an oracle, that helps resolve prediction markets.)

How many oracles work:
• They collect data from several sources, such as different exchanges.
• They combine the sources, for example by taking a middle value, so one odd price has less effect.
• They update the on-chain value on a schedule or when the price moves enough.

Why it matters:
• A smart contract follows its code. If the data it receives is wrong, it can still act on it.
• If an oracle relies on one thin market, someone may be able to push that market's price and affect the data.
• Delays or outages in updates can cause problems for apps that depend on fresh data.

What to check about an app that uses oracles:
• Where its data comes from, and whether it uses several sources.
• Whether the project explains this in its official documents.

Warning signs:
• A project that won't say where its price data comes from.
• Claims that an app is "risk-free" because it runs on smart contracts. Code still depends on the data it gets.

Oracles connect blockchains to the outside world. The quality of that connection matters as much as the code.

🧪 Try this: Pick one lending or trading app you have heard of and look in its official documents for the word oracle. Write down where it says its price data comes from and whether it uses more than one source.

Costco Cat ($CCAT) Crypto Class · Education only. NFA, DYOR. Not affiliated with Costco Wholesale.
```

## 2. Weekday Safety Quiz (10 AM PT weekday Cat Safety Quiz, General chat)

```
🐱 Cat Safety Quiz · BLOCKCHAIN ORACLES

A blockchain can't see prices on outside exchanges by itself. What is a service that brings outside information onto a blockchain called?

A. A blockchain oracle
B. A seed phrase
C. A mining pool
D. A hardware wallet

Correct answer: A
Explanation: A blockchain oracle brings outside information, like prices, onto a blockchain so smart contracts can use it.
```

## 3. Lesson quiz and FAQ (3 questions + 3 FAQ, same schema as lessons.json)

1. What does a blockchain oracle do?
   A. Stores seed phrases for users
   B. ✅ Brings outside information, like prices, onto a blockchain for smart contracts to use
   C. Mines new coins
   D. Reverses transactions
   Answer: B. An oracle brings outside information onto a blockchain so smart contracts can use it.
2. Why do many oracles collect data from several sources?
   A. To make transactions free
   B. To hide the data from users
   C. ✅ Combining several sources means one odd value has less effect
   D. To avoid using smart contracts
   Answer: C. Combining several sources, for example by taking a middle value, reduces the effect of one odd or manipulated value.
3. A smart contract receives wrong price data from its oracle. What can happen?
   A. The contract always notices and stops
   B. Nothing, because blockchains check outside prices themselves
   C. The data is fixed automatically by the wallet
   D. ✅ The contract can still act on the wrong data, because it follows its code
   Answer: D. A smart contract follows its code. If the data it receives is wrong, it can still act on it.

**FAQ**
- (oracle, blockchain oracle) A blockchain oracle is a service that brings outside information, like prices, onto a blockchain so smart contracts can use it.
- (price feed, oracle sources) Many oracles collect data from several sources and combine them, so one odd value has less effect.
- (oracle risk, wrong data) If an oracle's data is wrong, delayed or manipulated, apps that rely on it can act on bad data. Check where an app's data comes from.

_Keywords: oracle, blockchain oracle, price feed, off-chain data, outside data, data source, smart contract data, oracle network, oracle manipulation, price oracle_

## 4. Mike-voiceover video script (lesson body ONLY, no sign-off)

205 words, about 76 s at the clone voice's measured pace (about 2.6-2.8 words/s on L55-L59). Mike's real recorded sign-off is spliced on after the last line. Plain TTS text: `scripts/L135_tts.txt`.

```
Crypto Class, lesson one hundred and thirty-five. Blockchain oracles. How smart contracts get information from outside the blockchain.

A blockchain can see its own ledger, like balances and transfers. It can't see things outside it, like the price of a coin on exchanges, or the result of a sports game. A blockchain oracle is a service that brings outside information onto a blockchain so smart contracts can use it.

Where are oracles used? Lending apps use price data to know when a loan's collateral is worth too little. Some stablecoins rely on price data too.

How do many oracles work? They collect data from several sources, such as different exchanges. They combine the sources, for example by taking a middle value, so one odd price has less effect.

Why does it matter? A smart contract follows its code. If the data it receives is wrong, it can still act on it. And if an oracle relies on one thin market, someone may be able to push that market's price and affect the data.

So, check where an app's data comes from, and whether it uses several sources.

Oracles connect blockchains to the outside world. The quality of that connection matters as much as the code.
```

## 5. Scene-by-scene visual cues

| # | Starts at (voice cue) | Visual |
|---|---|---|
| 1 | "Crypto Class..." | Title card: CRYPTO CLASS #135: BLOCKCHAIN ORACLES, mascot looking at a price board outside a blockchain |
| 2 | "A blockchain can see its own ledger..." | Blockchain ledger showing balances and transfers |
| 3 | "It can't see things outside it..." | Wall around the blockchain, price tags and a scoreboard outside |
| 4 | "A blockchain oracle is a service..." | Bridge labelled ORACLE carrying price data onto the blockchain |
| 5 | "Where are oracles used..." | Card: WHERE ORACLES ARE USED |
| 6 | "Lending apps use price data..." | Lending app checking collateral value against a price |
| 7 | "How do many oracles work..." | Card: HOW MANY ORACLES WORK |
| 8 | "They collect data from several sources..." | Several exchange icons sending prices to one oracle |
| 9 | "They combine the sources..." | Prices combined into one middle value |
| 10 | "Why does it matter..." | Card: WHY IT MATTERS |
| 11 | "If the data it receives is wrong..." | Smart contract acting on a price tag marked WRONG |
| 12 | "So, check where an app's data comes from..." | Checklist: data source, several sources |
| 13 | "Oracles connect blockchains..." | Mascot: GOOD DATA MATTERS AS MUCH AS GOOD CODE |
| end | (after last line of body) | Splice Mike's real recorded sign-off clip here. No sign-off text is in the script. |

## 6. YouTube metadata (Costco Cat YouTube, Private until Mike's 👍)

**Title:** Blockchain Oracles: How Smart Contracts Get Information From Outside the Blockchain | Crypto Class #135

**Description:**
```
Blockchains can't see outside information like prices by themselves. Learn what a blockchain oracle does, where oracles are used, why many use several data sources, and what can go wrong when data is wrong or delayed.

In this video:
• What a blockchain oracle is
• Where oracles are used: lending, stablecoins and settling results
• How oracles combine several data sources
• Why wrong or delayed data matters, and what to check

Homework: Pick one lending or trading app you have heard of and look in its official documents for the word oracle. Write down where it says its price data comes from and whether it uses more than one source.

More beginner lessons: see the "Crypto Class: Beginner Lessons" playlist.

Official links:
Website: https://costcocat.com
X: https://x.com/costcopussycat
Telegram: https://t.me/costcopussycat

Admins never DM you first. Never share your seed phrase.
Not affiliated with Costco Wholesale.
NFA (not financial advice). DYOR.
```

**Tags:** Costco Cat, CCAT, crypto safety, crypto for beginners, crypto class, blockchain oracle, oracles, price feeds, smart contracts, off-chain data

# Costco Cat Crypto Class: next wave L135-L144 (DRAFT)

Written Dec 16 2026. Not yet merged into `lessons.json` (left untouched on purpose). Same schema as `lessons.json` lessons: n, title, keywords, body, try, quiz (3), faq (3), added.
General crypto safety only: no Red Flags, no coin called a scam, no contract addresses, no stats. Correct answers are shuffled across A-D.

To merge later: append the objects in `lessons_L135_L144.json` to `lessons.json` -> lessons, and add 135-144 to meta.order where wanted.

---

## L135: 🔮 Blockchain oracles: how smart contracts get information from outside the blockchain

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

**Try this:** Pick one lending or trading app you have heard of and look in its official documents for the word oracle. Write down where it says its price data comes from and whether it uses more than one source.

**Quiz**
1. What does a blockchain oracle do?
   - Stores seed phrases for users
   - ✅ Brings outside information, like prices, onto a blockchain for smart contracts to use
   - Mines new coins
   - Reverses transactions
   - _An oracle brings outside information onto a blockchain so smart contracts can use it._
2. Why do many oracles collect data from several sources?
   - To make transactions free
   - To hide the data from users
   - ✅ Combining several sources means one odd value has less effect
   - To avoid using smart contracts
   - _Combining several sources, for example by taking a middle value, reduces the effect of one odd or manipulated value._
3. A smart contract receives wrong price data from its oracle. What can happen?
   - The contract always notices and stops
   - Nothing, because blockchains check outside prices themselves
   - The data is fixed automatically by the wallet
   - ✅ The contract can still act on the wrong data, because it follows its code
   - _A smart contract follows its code. If the data it receives is wrong, it can still act on it._

**FAQ**
- (oracle, blockchain oracle) A blockchain oracle is a service that brings outside information, like prices, onto a blockchain so smart contracts can use it.
- (price feed, oracle sources) Many oracles collect data from several sources and combine them, so one odd value has less effect.
- (oracle risk, wrong data) If an oracle's data is wrong, delayed or manipulated, apps that rely on it can act on bad data. Check where an app's data comes from.

_Keywords: oracle, blockchain oracle, price feed, off-chain data, outside data, data source, smart contract data, oracle network, oracle manipulation, price oracle_

**Weekday Safety Quiz**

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

---

## L136: ⛏️ Crypto mining pools: miners combining their work and sharing the rewards

On a proof of work blockchain like Bitcoin, miners use computing power to compete to add the next block and earn a reward. (Lesson 115 covers proof of work.) For one small miner, winning a block alone can be very rare, so rewards would come seldom and unpredictably.

What a mining pool does:
• Many miners combine their computing power and work together.
• When the pool wins a block, the reward is shared among the members, usually based on how much work each one contributed.
• Members often get smaller, more regular payouts instead of rare big ones.
• The pool usually keeps a fee for running the service.

What to understand:
• A pool smooths out rewards. It doesn't make mining profitable, and it doesn't guarantee any income. Mining rewards change with costs, prices and difficulty.
• Pools can grow very large. If a few pools control a big share of a network's computing power, that concentrates influence, which is a topic people debate.
• Joining a pool means trusting the pool operator to count your work fairly and pay out.

What to check before joining a pool:
• The pool's fees and how it pays out.
• Its reputation, from independent sources, and its official website address.
• The costs of your own equipment and electricity.

Warning signs:
• A "mining pool" that asks you to send crypto first to unlock payouts or withdraw earnings.
• Promises of fixed daily mining income. (Cloud mining contracts that promise fixed payouts are covered in a Safety Quiz.)
• A pool website reached through an ad or a message from a stranger, instead of an address you checked yourself.

A mining pool lets miners share work and rewards. It is not a promise of profit.

**Try this:** Look up one well-known mining pool on its official website. Write down its fee, how it says it pays out, and whether it explains how members' work is counted.

**Quiz**
1. Why do many small miners join a mining pool?
   - ✅ To combine computing power and share rewards, getting smaller, more regular payouts
   - To avoid paying for electricity
   - To get guaranteed profits
   - To skip proof of work
   - _In a pool, miners combine computing power, and rewards are shared, so members often get smaller, more regular payouts._
2. Does joining a mining pool guarantee mining income?
   - Yes, pools pay a fixed daily amount
   - Yes, if the pool is large
   - ✅ No, a pool smooths out rewards but mining rewards still change with costs, prices and difficulty
   - Yes, for the first month
   - _A pool smooths out rewards. It doesn't guarantee income, because mining rewards change with costs, prices and difficulty._
3. A "mining pool" says you must send crypto first to unlock your mining payouts. What should you think?
   - It's a normal pool fee
   - Pay quickly to get the payout
   - It's safe if they show a chart
   - ✅ It's a warning sign: real payouts shouldn't need you to send crypto to unlock them
   - _A request to send crypto to unlock payouts is a warning sign. Check any pool through its official website and independent sources._

**FAQ**
- (mining pool, mining pools) A mining pool lets many miners combine computing power. When the pool wins a block, the reward is shared among members.
- (pool fee, pool payout) Pools usually keep a fee and pay members based on the work they contributed. Check fees and payout rules on the pool's official website.
- (mining income, guaranteed mining) A pool smooths out rewards but doesn't guarantee income. Promises of fixed mining payouts, or requests to send crypto to unlock them, are warning signs.

_Keywords: mining pool, mining pools, pool fee, pool payout, hashrate, miners, proof of work mining, pool centralization, fake mining pool, mining rewards_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · MINING POOLS

Many small miners join a mining pool. What does the pool do?

A. Guarantees a fixed daily profit
B. Lets miners combine computing power and share block rewards
C. Removes the need for electricity
D. Stores members' seed phrases

Correct answer: B
Explanation: A mining pool lets miners combine computing power. When the pool wins a block, the reward is shared among members. It doesn't guarantee profit.
```

---

## L137: 🔁 Restaking: reusing staked crypto to help secure other services, and the extra risks

In proof of stake, people stake coins to help secure a blockchain and can earn rewards. (Lesson 115 covers proof of stake. Lesson 111 covers liquid staking tokens.) Restaking means using crypto that is already staked, or a liquid staking token, to also help secure other services. Those services might include bridges, data services or other networks.

How it works, simply:
• Staked coins, or a liquid staking token, are committed to a restaking system.
• Other services use that shared security instead of building their own set of stakers.
• In return, restakers may earn extra rewards from those services.

The extra risks:
• More rules to follow. Each service can have its own conditions. Breaking them can lead to penalties, including losing part of the stake, called slashing.
• Risks add up. One stake can now be exposed to problems in the main network and in each extra service.
• Smart contract risk. Restaking systems are programs, and programs can have bugs.
• Extra tokens. Some services give a receipt token for restaked crypto. Its price can differ from the crypto behind it, and it can be harder to exit quickly.
• Waiting periods to withdraw can apply.

What to check before restaking:
• Which services your stake would secure, and what rules they have.
• What can cause penalties, and how withdrawals work and how long they take.
• Who holds the keys, and what the official documents say about risks.

Warning signs:
• Promises of high, guaranteed extra yield from restaking. (Lesson 70 covers yield promises.)
• Links to "restake" from DMs, ads or replies instead of the project's official channels.
• Pressure to act quickly before a deadline.

Restaking can add rewards, but it also adds rules and risks on top of normal staking.

**Try this:** Find one restaking project's official documents. Write down which services it helps secure, what can lead to penalties, and how long withdrawals can take.

**Quiz**
1. What does restaking mean?
   - Selling staked coins
   - ✅ Using crypto that is already staked, or a liquid staking token, to also help secure other services
   - Moving coins to a new wallet
   - Cancelling a staking reward
   - _Restaking means using already staked crypto, or a liquid staking token, to also help secure other services._
2. Why can restaking add risk compared with normal staking?
   - It makes coins invisible
   - It removes all fees
   - It guarantees the price won't fall
   - ✅ One stake can be exposed to the rules and problems of the main network and each extra service
   - _Restaking adds rules from each extra service, so one stake can be exposed to more problems, including penalties._
3. A link in a DM offers "guaranteed high extra yield" if you restake through it. What should you do?
   - ✅ Connect your wallet through the official project's channels only after checking, and treat guaranteed yield and DM links as warning signs
   - Connect right away
   - Send your seed phrase to confirm
   - Forward it to friends
   - _Guaranteed yield and links from DMs are warning signs. Use official project channels and read the risks first._

**FAQ**
- (restaking, restake) Restaking means using crypto that is already staked, or a liquid staking token, to also help secure other services, which may pay extra rewards.
- (restaking risk, extra slashing) Restaking adds rules from each extra service. Breaking them can lead to penalties, and one stake can be exposed to problems in several places.
- (restaking withdrawal, restaking receipt) Withdrawals can have waiting periods, and receipt tokens for restaked crypto can trade at a different price from the crypto behind them.

_Keywords: restaking, restake, restaked, shared security, extra slashing, restaking rewards, liquid restaking, actively validated services, staked crypto reuse, restaking risk_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · RESTAKING

What is restaking?

A. Staking the same coins twice on two exchanges
B. Buying coins again after selling
C. Using crypto that is already staked to also help secure other services
D. Withdrawing staked coins early

Correct answer: C
Explanation: Restaking uses already staked crypto, or a liquid staking token, to also help secure other services. It can add rewards, and it adds rules and risks.
```

---

## L138: 🕵️ Sybil attacks: when one person pretends to be many accounts or wallets

A Sybil attack is when one person or group creates many fake accounts, wallets or identities to look like many different people. The name comes from a book about a person with many identities.

Where it shows up in crypto:
• Airdrops: some projects give free tokens to early users. One person may use many wallets to try to claim more than their share. (Lesson 43 covers fake airdrops.)
• Governance votes: if votes count per wallet or account, many fake identities could sway a vote. (Lesson 102 covers DAOs and governance.)
• Reviews, followers and group members: large numbers can be made to look like real support. (A Safety Quiz covers bought group members.)
• Networks: in theory, many fake nodes could try to surround a user with false information.

How projects respond:
• Some look for patterns, like many wallets funded from the same source or acting the same way.
• Some use rules like minimum activity, or identity checks.
• Some remove wallets they judge to be Sybil from rewards. Honest users can sometimes be flagged by mistake, so projects often have an appeal process.

What it means for you:
• Big numbers of wallets, followers or votes don't prove many real people are involved.
• Don't create many accounts to game an airdrop or vote. It can break a project's rules and get rewards removed.
• Don't pay anyone who offers to "farm" an airdrop for you with many wallets, or asks for your seed phrase to do it.

Warning signs:
• Offers to sell "aged" wallets or bundles of wallets for airdrops.
• Services asking for your keys or seed phrase to manage multiple wallets.

In crypto, many accounts don't always mean many people.

**Try this:** Look up the eligibility rules of one past or upcoming crypto airdrop on the project's official site or announcements. Write down whether it mentions rules about multiple wallets or Sybil activity.

**Quiz**
1. What is a Sybil attack?
   - A virus that deletes wallets
   - A type of hardware wallet
   - ✅ One person or group creating many fake accounts, wallets or identities to look like many different people
   - A fee charged by exchanges
   - _A Sybil attack is when one person or group creates many fake accounts, wallets or identities to look like many different people._
2. Why might someone use many wallets for an airdrop?
   - ✅ To try to claim more than their share of free tokens
   - To lower network fees
   - To protect their seed phrase
   - To make transactions faster
   - _Some people use many wallets to try to claim more than their share of an airdrop. Projects may check for this and remove rewards._
3. A service offers to "farm" an airdrop for you with many wallets and asks for your seed phrase. What should you do?
   - Share it so they can help
   - ✅ Never share your seed phrase, and don't use services that game airdrops with many wallets
   - Share it if they seem popular
   - Share only half the words
   - _Never share your seed phrase. Services that game airdrops with many wallets can break project rules, and asking for a seed phrase is a major red flag._

**FAQ**
- (sybil, sybil attack) A Sybil attack is when one person or group creates many fake accounts, wallets or identities to look like many different people.
- (sybil airdrop, many wallets) Some people use many wallets to try to claim more of an airdrop. Projects may look for patterns and remove rewards from wallets they judge to be Sybil.
- (fake followers, fake votes) Big numbers of wallets, followers or votes don't prove many real people are involved.

_Keywords: sybil, sybil attack, fake identities, many wallets, multiple accounts, fake accounts, airdrop farming, sybil detection, one person many wallets, fake votes_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · SYBIL ATTACKS

A crypto project has a very large number of wallets taking part in its airdrop. What is one possible explanation to keep in mind?

A. Every wallet must belong to a different person
B. The project must be safe
C. Large numbers always mean real demand
D. One person or group may control many of the wallets

Correct answer: D
Explanation: One person or group can create many wallets to look like many different people. This is called a Sybil attack.
```

---

## L139: 🐞 Crypto bug bounties: rewards for reporting security problems, and fake bounty scams

Crypto projects, wallets and exchanges run on code, and code can have mistakes. A bug bounty is a program where a project offers a reward to security researchers who find and report security problems responsibly, before attackers can use them.

How bug bounties usually work:
• The project publishes rules: which products are in scope, what kinds of problems qualify, and how rewards are decided.
• Researchers report problems privately through the official channel, such as the project's security email or a bounty platform.
• The project checks the report, fixes the problem, and may pay a reward based on how serious it was.
• Responsible reporting means not using the problem to steal funds, not making it public before a fix, and not accessing other people's data.

What a bug bounty does and doesn't tell you:
• A bounty program shows a project invites outside review. It doesn't prove the code is safe or has been fully checked.
• Problems can still exist even with a bounty program.

Fake bug bounty scams:
• A message claims you found a bug, or offers to pay you to "test" a wallet or app, then asks you to install software, open a file, or connect your wallet.
• A fake "security researcher" asks for your seed phrase or private key to "verify" your wallet.
• A fake bounty page asks you to pay a fee to receive a reward.

If you think you found a real problem:
• Check the project's official security page for its reporting rules.
• Report privately through the official channel. Never share your seed phrase or private key with anyone.

Bug bounties reward honest reporting. Real programs don't ask you for your keys or for a fee.

**Try this:** Look up the official security or bug bounty page of one wallet or exchange you know. Write down how it says to report a problem, and whether it lists what is in scope.

**Quiz**
1. What is a bug bounty?
   - A fee users pay to fix their wallets
   - A penalty for failed transactions
   - A type of token
   - ✅ A reward a project offers to security researchers who find and report security problems responsibly
   - _A bug bounty is a program that rewards security researchers who find and report security problems responsibly._
2. Does a bug bounty program prove a project's code is safe?
   - Yes, always
   - ✅ No, it shows the project invites outside review, but problems can still exist
   - Yes, if the rewards are large
   - Yes, if it uses a bounty platform
   - _A bounty program shows a project invites outside review. It doesn't prove the code is safe or fully checked._
3. Someone claiming to be a security researcher asks for your seed phrase to "verify" your wallet for a bounty. What should you do?
   - Share it to get the reward
   - Share it if they show a badge
   - ✅ Never share your seed phrase with anyone
   - Ask them to send the reward first
   - _No real bug bounty or security researcher needs your seed phrase. Never share it with anyone._

**FAQ**
- (bug bounty, bug bounties) A bug bounty is a program where a project rewards security researchers who find and report security problems responsibly.
- (responsible disclosure, report vulnerability) Responsible reporting means reporting privately through the official channel, not using the problem to steal, and not making it public before a fix.
- (fake bug bounty, bounty scam) Fake bounty messages may ask you to install software, connect your wallet, share your seed phrase or pay a fee. Real programs don't ask for your keys or a fee.

_Keywords: bug bounty, bug bounties, security researcher, responsible disclosure, report a vulnerability, bounty program, white hat, fake bug bounty, vulnerability report, bounty platform_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · BUG BOUNTIES

A message says you earned a bug bounty reward, but you must pay a fee first to receive it. What should you think?

A. It's a warning sign: real rewards don't require you to pay a fee first
B. It's normal for bounty programs
C. Pay the fee to get the reward
D. It's safe if the message looks official

Correct answer: A
Explanation: Real bug bounty programs don't ask you to pay a fee to receive a reward. Treat that request as a warning sign.
```

---

## L140: 🏦 Transfers between users on the same exchange: internal transfers that may not appear on a blockchain

When you send crypto from your own wallet to another wallet, the transfer is recorded on a blockchain. But when two people both have accounts on the same exchange, some exchanges let one user send crypto to the other inside the exchange. This is often called an internal transfer.

How internal transfers usually work:
• The exchange moves the balance from one user's account to another user's account in its own records.
• The sender may use the recipient's email, phone number, user ID or an exchange account identifier, depending on the exchange.
• Because the crypto doesn't leave the exchange, there may be no blockchain transaction, or no network fee.
• The transfer can be very fast, and it usually can't be reversed once completed.

What to understand:
• An internal transfer may not show up on a block explorer, because it may never go on a blockchain. The exchange's own history is where you check it.
• The recipient doesn't control the crypto themselves while it stays on the exchange. The exchange holds it for them. (Lesson 82 covers exchange custody.)
• Rules, limits and fees differ by exchange. Some internal transfers still have fees.

Safety habits:
• Check the recipient's details very carefully. A wrong email, phone number or ID can send funds to the wrong person.
• Send a small test amount first when the exchange allows it.
• Only use internal transfers inside the exchange's official app or website.
• Keep records of transfers for your own notes.

Warning signs:
• Someone asks you to send an internal transfer to their exchange account to "verify", "unlock" or "double" your crypto.
• A buyer asks you to accept an internal transfer and says a screenshot proves it. Check your own account balance and history instead.
• A stranger offers to help you move funds using their exchange account.

Internal transfers can be quick and cheap, but they depend on the exchange's records, so check details carefully.

**Try this:** If you use an exchange, open its help pages and search for internal transfer. Write down whether it offers them, what details it uses to find the recipient, and whether there is a fee.

**Quiz**
1. What is an internal transfer on an exchange?
   - ✅ A transfer from one user's account to another user's account inside the same exchange
   - A transfer recorded on several blockchains
   - A transfer that always needs a network fee
   - A way to reverse a blockchain transaction
   - _An internal transfer moves a balance between users' accounts inside the same exchange, in the exchange's own records._
2. Why might an internal transfer not show up on a block explorer?
   - Explorers hide exchange transfers
   - It is always deleted
   - Explorers only show failed transactions
   - ✅ It may never go on a blockchain, because the crypto stays inside the exchange
   - _Internal transfers may happen only in the exchange's own records, so they may not appear on a blockchain or block explorer._
3. A buyer says they sent you an internal transfer and shows a screenshot. What should you check?
   - Only the screenshot
   - The buyer's social media
   - ✅ Your own account balance and transfer history on the exchange
   - Nothing, screenshots are proof
   - _Screenshots can be faked. Check your own account balance and history on the exchange._

**FAQ**
- (internal transfer, exchange internal transfer) An internal transfer moves a balance from one user's account to another user's account inside the same exchange, often without a blockchain transaction.
- (internal transfer explorer, off-chain transfer) An internal transfer may not appear on a block explorer. Check the exchange's own transfer history.
- (internal transfer safety, wrong recipient) Check the recipient's email, phone number or ID carefully, send a small test first when possible, and check your own balance instead of trusting screenshots.

_Keywords: internal transfer, exchange internal transfer, off-chain transfer, same exchange, exchange ledger, transfer by email, transfer by user id, internal transfer fee, exchange to exchange, not on blockchain_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · INTERNAL TRANSFERS

Two people have accounts on the same exchange, and one sends crypto to the other inside the exchange. Where might this transfer NOT appear?

A. In the exchange's own records
B. On a block explorer, because it may never go on a blockchain
C. In the sender's exchange history
D. In the recipient's account

Correct answer: B
Explanation: Internal transfers may happen only in the exchange's records, so they may not appear on a blockchain or block explorer.
```

---

## L141: 🌳 Compressed NFTs: NFTs recorded in a cheaper way, and what that changes

NFTs are unique tokens often used for digital items like art, collectibles or passes. (Lesson 126 covers what owning an NFT gives you.) On some blockchains, creating and storing many NFTs can cost more, because each one takes its own space on the ledger. Compressed NFTs are a way to record NFTs more cheaply.

How compression works, simply:
• Instead of storing every NFT's full details directly in separate accounts, the system stores a short fingerprint, called a root, of a larger structure of data.
• The full details are kept in the blockchain's transaction history, and services that index the chain help wallets look them up.
• This can make minting large numbers of NFTs much cheaper.

What that changes:
• Large projects can send NFTs to many wallets at low cost, including free collectibles, tickets or membership passes.
• Some wallets and marketplaces may show compressed NFTs differently, or not support them fully. Check that your wallet supports them before relying on it.
• Moving or selling a compressed NFT can work differently from a regular NFT, depending on the wallet and marketplace.

Safety notes:
• Because minting is cheap, unwanted or spam NFTs can also be sent to many wallets. An NFT you didn't ask for may include a link. Don't click links in surprise NFTs. (A Safety Quiz covers surprise NFTs.)
• Check a collection through official links, not through links inside an NFT's description.
• Low cost to create doesn't mean an NFT has value.

What to check:
• Whether your wallet and the marketplace you use support compressed NFTs.
• The collection's official website and verified links.

Compressed NFTs make large collections cheaper to create. Treat unknown ones with the same caution as any surprise NFT.

**Try this:** Check your wallet's official help pages to see whether it mentions compressed NFTs and how it displays them. Write down what you find.

**Quiz**
1. What is a compressed NFT?
   - An NFT stored in a zip file on your computer
   - ✅ An NFT recorded in a cheaper way, using a short fingerprint of a larger set of data
   - An NFT that can never be transferred
   - A type of stablecoin
   - _Compressed NFTs are recorded more cheaply, using a short fingerprint of a larger structure of data, with details kept in transaction history._
2. Why might some projects use compressed NFTs?
   - ✅ They make minting large numbers of NFTs much cheaper
   - They guarantee profit
   - They can't be spam
   - They remove the need for a wallet
   - _Compression can make minting large numbers of NFTs much cheaper._
3. A compressed NFT you never asked for appears in your wallet with a link. What should you do?
   - Click the link to see what it is
   - Connect your wallet to claim it
   - Send it to a friend
   - ✅ Don't click the link; check any collection through official links
   - _Surprise NFTs can contain links to harmful sites. Don't click them, and check collections through official links._

**FAQ**
- (compressed nft, compressed nfts, cnft) Compressed NFTs are NFTs recorded in a cheaper way, using a short fingerprint of a larger set of data, with details kept in the blockchain's transaction history.
- (compressed nft wallet, nft support) Some wallets and marketplaces may show compressed NFTs differently or not support them fully. Check your wallet's official help pages.
- (spam nft, surprise nft link) Cheap minting means spam NFTs can be sent widely. Don't click links in NFTs you didn't ask for.

_Keywords: compressed nft, compressed nfts, cnft, merkle tree, state compression, cheap nft mint, nft airdrop, compression, nft storage, surprise compressed nft_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · COMPRESSED NFTS

Why can compressed NFTs be cheaper to create in large numbers?

A. They are stored on paper
B. They don't need a blockchain
C. They are recorded using a short fingerprint of a larger set of data instead of storing every detail separately
D. The buyer pays no fees ever

Correct answer: C
Explanation: Compressed NFTs store a short fingerprint of a larger structure of data, which can make minting large numbers much cheaper.
```

---

## L142: 🌾 Yield farming: earning extra reward tokens, and the risks behind high rates

Yield farming means putting crypto into a DeFi app, such as a liquidity pool or a lending market, to earn rewards. The rewards are often paid in the app's own token, sometimes on top of trading fees or interest. (Lesson 80 covers adding liquidity, LP tokens and impermanent loss. Lesson 79 covers lending.)

How it often works:
• You deposit tokens into the app.
• The app tracks your deposit and gives you rewards over time.
• You can claim rewards, and sometimes reinvest them.
• Some apps show an estimated yearly rate, often called APR or APY.

Why high rates can be misleading:
• Rates are estimates. They can change quickly as more people deposit or as the app changes rewards.
• Rewards paid in the app's token can lose value if that token's price falls. A high rate in a falling token may be worth much less than it looks.
• New tokens used as rewards may be sold by farmers, which can push the price down.
• Other risks include smart contract bugs, impermanent loss, and fees for depositing, claiming and withdrawing.

What to check before farming:
• Where the rewards come from, and which token pays them.
• Whether your deposit is locked, and what fees apply.
• The app's official website and documents, and whether it explains its risks.

Warning signs:
• Promises of fixed, guaranteed high daily returns. (Lesson 70 covers staking and yield promises.)
• "Farms" shared through DMs, ads or replies, or sites asking for your seed phrase.
• Pressure to deposit quickly before rewards end.

Yield farming can pay rewards, but high rates come with changing rewards, token prices and real risks.

**Try this:** Look up one DeFi app's official page that shows farming rewards. Write down which token pays the rewards, whether the rate is described as an estimate, and any lock-up or fees listed.

**Quiz**
1. What is yield farming?
   - Mining coins with farm equipment
   - Buying crypto on a schedule
   - ✅ Putting crypto into a DeFi app to earn rewards, often paid in the app's token
   - A way to recover lost funds
   - _Yield farming means putting crypto into a DeFi app, like a liquidity pool or lending market, to earn rewards, often paid in the app's token._
2. Why can a high farming rate be misleading?
   - Rates never change
   - High rates are guaranteed by the blockchain
   - Rates include insurance
   - ✅ Rates are estimates that can change, and reward tokens can lose value if their price falls
   - _Farming rates are estimates that can change, and rewards paid in a token can be worth less if that token's price falls._
3. A "farm" shared in a DM promises fixed high daily returns. What should you think?
   - It's safe because it's DeFi
   - ✅ It's a warning sign: fixed guaranteed high returns are a classic red flag
   - Deposit quickly before rewards end
   - Share your seed phrase to join
   - _Fixed, guaranteed high returns are a classic warning sign. Use official websites and read the risks._

**FAQ**
- (yield farming, yield farm) Yield farming means putting crypto into a DeFi app to earn rewards, often paid in the app's own token.
- (farming rate, apr apy) Farming rates are estimates and can change quickly. Rewards paid in a token can lose value if that token's price falls.
- (farming risk, farm scam) Risks include changing rewards, falling reward token prices, smart contract bugs, impermanent loss and fees. Promises of fixed high returns are a warning sign.

_Keywords: yield farming, yield farm, farming rewards, reward tokens, liquidity mining, apr farming, farm rewards, farm token price, defi yield, high yield risk_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · YIELD FARMING

A yield farm shows a very high yearly reward rate. What should you remember?

A. The rate is guaranteed for a year
B. High rates mean no risk
C. The rate is set by the blockchain
D. The rate is an estimate that can change, and reward tokens can lose value

Correct answer: D
Explanation: Farming rates are estimates that can change, and rewards paid in a token can be worth less if that token's price falls.
```

---

## L143: 🧮 Algorithmic stablecoins: trying to hold a price with rules and incentives instead of full reserves

A stablecoin is a token that aims to stay worth a set value, usually one dollar. (Lesson 34 covers stablecoin basics.) Many stablecoins are backed by reserves, like cash and short-term government debt, held by an issuer. Algorithmic stablecoins try to hold their price mainly through rules and incentives written into code, instead of holding full reserves of equal value.

How some designs try to hold the price:
• When the price is above the target, the system may encourage creating more tokens, which can push the price down.
• When the price is below the target, the system may encourage removing tokens from circulation, which can push the price up.
• Some designs use a second token that absorbs price swings, or reward people who trade to bring the price back.

Why this can be fragile:
• The system depends on people believing it will keep working and acting on its incentives.
• If confidence drops, people may rush to sell. Selling can push the price down, which can cause more selling.
• A second token meant to absorb losses can also lose value quickly.
• Some designs that failed lost their peg, and holders lost much of their value.

What to check about any stablecoin:
• What backs it: reserves, other crypto, or mainly rules and incentives.
• Who issues it, and whether it publishes information about reserves.
• Whether it has kept its price through stressful markets.

Warning signs:
• Very high yields offered just for holding or depositing a stablecoin.
• Claims that a design "can't fail" or is "mathematically guaranteed".
• No clear explanation of what backs the token.

A stable price is a goal, not a guarantee. Knowing what backs a stablecoin helps you understand its risks.

**Try this:** Pick two stablecoins and look up what backs each one on the issuer's official website or documents. Write down whether each is backed by reserves, by other crypto, or mainly by rules and incentives.

**Quiz**
1. What is an algorithmic stablecoin?
   - ✅ A stablecoin that tries to hold its price mainly through rules and incentives in code, instead of full reserves
   - A stablecoin that is always backed fully by cash
   - A coin whose price is fixed by law
   - A token used only for paying fees
   - _Algorithmic stablecoins try to hold their price mainly through rules and incentives, instead of holding full reserves of equal value._
2. Why can an algorithmic stablecoin be fragile?
   - It can never change price
   - ✅ It depends on confidence and incentives, and a rush to sell can push the price down and cause more selling
   - It is insured by the government
   - It has no users
   - _These designs depend on confidence and incentives. If confidence drops, selling can push the price down and lead to more selling._
3. A stablecoin offers very high yield just for holding it and says its design "can't fail". What should you think?
   - It's a safe savings product
   - It's guaranteed by the blockchain
   - ✅ High yields and "can't fail" claims are warning signs; check what backs the token
   - It's risk-free if many people use it
   - _Very high yields and claims that a design can't fail are warning signs. Check what backs the stablecoin._

**FAQ**
- (algorithmic stablecoin, algorithmic stablecoins) An algorithmic stablecoin tries to hold its price mainly through rules and incentives written into code, instead of holding full reserves of equal value.
- (stablecoin peg, peg mechanism) Some designs encourage creating or removing tokens to push the price back toward the target. These mechanisms can fail if confidence drops.
- (stablecoin backing, what backs it) Check what backs a stablecoin: reserves, other crypto, or mainly rules and incentives. A stable price is a goal, not a guarantee.

_Keywords: algorithmic stablecoin, algorithmic stablecoins, stablecoin peg, peg mechanism, mint and burn, seigniorage, stablecoin collapse, reflexive, arbitrage incentive, reserve backed_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · ALGORITHMIC STABLECOINS

What backs an algorithmic stablecoin's price?

A. Mainly rules and incentives written into code, instead of full reserves
B. Always a full reserve of cash
C. A government guarantee
D. Gold stored in a vault

Correct answer: A
Explanation: Algorithmic stablecoins try to hold their price mainly through rules and incentives, instead of holding full reserves of equal value.
```

---

## L144: 🔄 Atomic swaps: trading crypto directly so that either both sides complete or neither does

Usually, trading one crypto for another involves an exchange or a liquidity pool. An atomic swap is a way for two people to trade crypto directly, with rules that make the trade complete for both sides or for neither. "Atomic" here means all or nothing.

How an atomic swap works, simply:
• One person locks their crypto in a special contract with a secret puzzle and a time limit.
• The other person locks their crypto with the same puzzle.
• When the first person claims the crypto, the secret is revealed, and the other person can use it to claim theirs.
• If the trade isn't completed before the time limits run out, each person can get their own crypto back.

Where atomic swaps can be used:
• Trading between two different blockchains, if both support the needed features.
• Peer-to-peer trades without handing funds to a middleman.

Limits to understand:
• Not every blockchain supports atomic swaps.
• Finding someone who wants the other side of the trade can be hard, and prices depend on who you trade with.
• Swaps can take time, and fees apply on each chain.
• The software and contracts involved can have bugs, so use well-known tools from official sources.

Atomic swaps vs other options:
• A centralized exchange holds funds for users. (Lesson 7 covers DEX vs CEX.)
• A bridge moves value between chains, often by locking coins and issuing a matching token. (Lesson 35 covers bridges.)
• An atomic swap aims to exchange directly with all-or-nothing rules.

Warning signs:
• A stranger offers an "atomic swap" but asks you to send crypto to their wallet first.
• A tool asks for your seed phrase to "enable" swaps.
• Pressure to trade quickly with someone you don't know. (Lesson 73 covers P2P trade risks.)

Atomic swaps use all-or-nothing rules for direct trades. As always, check the tool and never share your seed phrase.

**Try this:** Look up one wallet or tool that says it supports atomic swaps, using its official website. Write down which coins or chains it supports and whether it explains refunds if a swap isn't completed.

**Quiz**
1. What does "atomic" mean in an atomic swap?
   - The swap uses nuclear energy
   - The swap is always instant
   - The swap is done by an exchange
   - ✅ The swap is all or nothing: either both sides complete or neither does
   - _In an atomic swap, atomic means all or nothing: either both sides of the trade complete or neither does._
2. What happens if an atomic swap isn't completed before its time limits run out?
   - The funds go to the exchange
   - The funds are destroyed
   - ✅ Each person can get their own crypto back
   - The funds go to miners
   - _If the trade isn't completed before the time limits run out, each person can get their own crypto back._
3. A stranger offers an "atomic swap" but asks you to send crypto to their wallet first. What should you do?
   - ✅ Don't send it: a real atomic swap uses contracts with all-or-nothing rules, and sending first to a stranger is a warning sign
   - Send it to start the swap
   - Send half first
   - Share your seed phrase instead
   - _A request to send crypto to a stranger's wallet first is a warning sign. Real atomic swaps use contracts with time limits and refunds._

**FAQ**
- (atomic swap, atomic swaps) An atomic swap lets two people trade crypto directly with rules so that either both sides complete or neither does.
- (atomic swap timeout, swap refund) Atomic swaps use time limits. If a trade isn't completed in time, each person can get their own crypto back.
- (atomic swap limits, swap support) Not every blockchain supports atomic swaps, finding a trading partner can be hard, and fees apply on each chain.

_Keywords: atomic swap, atomic swaps, hash timelock, htlc, peer to peer swap, trustless swap, cross-chain swap, swap timeout, refund, direct crypto trade_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · ATOMIC SWAPS

In an atomic swap, what happens if the trade isn't completed before the time limits run out?

A. One side keeps both amounts
B. Each person can get their own crypto back
C. The funds are sent to an exchange
D. The trade completes anyway

Correct answer: B
Explanation: Atomic swaps are all or nothing. If the trade isn't completed in time, each person can get their own crypto back.
```


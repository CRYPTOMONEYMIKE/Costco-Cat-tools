# Costco Cat Crypto Class: next wave L125-L134 (DRAFT)

Written Dec 16 2026. Not yet merged into `lessons.json` (left untouched on purpose). Same schema as `lessons.json` lessons: n, title, keywords, body, try, quiz (3), faq (3), added.
General crypto safety only: no Red Flags, no coin called a scam, no contract addresses, no stats. Correct answers are shuffled across A-D.

To merge later: append the objects in `lessons_L125_L134.json` to `lessons.json` -> lessons, and add 125-134 to meta.order where wanted.

---

## L125: 🔌 When a blockchain halts or your wallet can't connect: network and app outages

Your wallet app doesn't hold the blockchain itself. It connects over the internet to servers that read the blockchain and pass along your transactions. Sometimes the connection fails, or the blockchain itself stops producing blocks for a while. This can happen during very busy periods, upgrades or technical problems.

What you might see:
• Your balance shows zero, fails to load, or looks out of date.
• A transaction stays pending, fails, or won't send.
• Prices or apps don't update.

What to understand:
• A display problem is not the same as lost funds. Your coins are recorded on the blockchain, not inside the app's screen. Check your address on a block explorer to see what the blockchain shows. (Lesson 77 covers reading a block explorer.)
• If a chain halts, transactions may wait or fail until it restarts. Lesson 117 covers pending transactions.
• Don't resend a transaction again and again because the screen looks stuck. You could end up sending twice. Check the explorer first.

What to do:
• Wait a little, then refresh or restart the app.
• Check the network's or wallet's official status page or official announcements, found from links you already trust.
• Exchanges and apps can have outages too. During heavy market moves, an app may be slow or unavailable, so don't make rushed decisions based on a frozen screen.

Warning signs:
• "Support" messages or sites offering to fix your wallet or restore your balance if you connect, sign, or enter your seed phrase.
• Links in replies or DMs to a "wallet repair" or "resync" page.
Nobody legitimate needs your seed phrase to fix a connection problem.

**Try this:** Look up your own public address on a block explorer and compare it with what your wallet app shows. Find the official status page of your wallet or network, starting from its official website.

**Quiz**
1. Your wallet app suddenly shows a zero balance during a network problem. What does that prove?
   - That your coins were stolen
   - ✅ Nothing by itself: a display or connection problem is not the same as lost funds
   - That the blockchain was deleted
   - That you must create a new wallet
   - _Wallet apps read the blockchain through servers. If the connection fails, the display can be wrong. Check your address on a block explorer._
2. A transaction looks stuck while the network has problems. What should you check before sending again?
   - Nothing, just resend quickly
   - A stranger's advice in a DM
   - ✅ A block explorer, to see whether it is pending, confirmed or failed
   - The price chart only
   - _Resending again and again while a transaction is stuck can lead to sending twice. Check the explorer first._
3. During an outage, someone messages you offering to restore your balance if you enter your seed phrase. What is this?
   - Normal support
   - A wallet update
   - A special recovery service
   - ✅ A scam: nobody legitimate needs your seed phrase to fix a connection problem
   - _Real support never asks for your seed phrase. Messages offering to fix your wallet in exchange for it are scams._

**FAQ**
- (wallet shows zero, balance not showing, balance disappeared) A wallet display problem is not the same as lost funds. Check your address on a block explorer, and check official status pages.
- (wallet can't connect, connection problem, outage) Wallets connect over the internet to servers that read the blockchain. If that connection fails, balances or transactions may not load. Use trusted connections and official sources.
- (chain halt, blockchain outage, network outage) If a blockchain halts, transactions may wait or fail until it restarts. Don't resend again and again; check a block explorer first.

_Keywords: chain halt, blockchain outage, network outage, wallet not loading, balance not showing, connection problem, status page, service outage, exchange outage_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · OUTAGES AND WALLET CONNECTIONS

During a network problem, your wallet app shows your balance as zero. What is the best first step?

A. Check your address on a block explorer and official status pages
B. Enter your seed phrase on a repair site
C. Send your coins somewhere else right away
D. Post your wallet details in a group chat

Correct answer: A
Explanation: Wallet apps can show wrong or missing balances when their connection fails. A block explorer shows what the blockchain records, and official status pages explain outages.
```

---

## L126: 🖼️ What owning an NFT actually gives you: the token record, and copyright or licence rights

An NFT is a token on a blockchain that can be owned by one wallet at a time and transferred. But owning an NFT is not always the same as owning everything connected to it.

What owning an NFT usually means:
• The blockchain records that your wallet holds that token. You can usually sell or transfer the token, unless its rules say otherwise.
• The picture, video or file is often stored somewhere else, and the token points to it. Depending on how it is stored, the file could change or become unavailable if the host disappears.

What it usually doesn't mean automatically:
• Copyright in the artwork. In many cases, the creator keeps the copyright unless the terms give rights to the holder.
• The right to print, sell or use the artwork commercially. Some projects allow personal use, some allow commercial use, and some say little. Read the project's terms or licence.

What to check:
• The project's official terms or licence: what holders may do with the artwork.
• Where the image or file is stored, if the project explains it.
• Which blockchain and contract the NFT is on, using official links. (Lesson 6 covers contract addresses.)

Warning signs:
• Sellers claiming an NFT gives "full ownership" or "all rights" without any terms to back it up.
• An NFT that points to a website asking you to connect your wallet or sign. (The surprise NFT quiz covers unexpected NFTs.)

An NFT records ownership of a token. What you can do with the artwork depends on the rights the creator grants.

**Try this:** Pick one NFT project from its official website and find its terms or licence. Write down what holders are allowed to do with the artwork, and whether commercial use is allowed.

**Quiz**
1. Does owning an NFT automatically give you the copyright to its artwork?
   - ✅ Usually not: the creator often keeps the copyright unless the terms give rights to holders
   - Yes, always
   - Yes, if the NFT is expensive
   - Only on weekends
   - _Owning an NFT usually means the blockchain records that your wallet holds the token. Copyright often stays with the creator unless the terms say otherwise._
2. Where is an NFT's picture or file often stored?
   - Always inside your wallet app
   - In your email
   - ✅ Somewhere else, with the token pointing to it
   - On a paper certificate
   - _The token is on the blockchain, but the image or file is often stored elsewhere. Depending on how, it could change or become unavailable._
3. How can you find out whether you may use an NFT's artwork commercially?
   - Assume yes if you bought it
   - Ask a stranger in a DM
   - Check the logo
   - ✅ Read the project's official terms or licence
   - _Projects differ: some allow personal use, some allow commercial use. The project's official terms or licence explain what holders may do._

**FAQ**
- (own an nft, nft ownership, what does an nft give) Owning an NFT usually means the blockchain records that your wallet holds that token. Rights to the artwork depend on the project's terms.
- (nft copyright, nft licence, nft commercial use) The creator often keeps the copyright unless the terms give rights to holders. Read the project's official terms or licence to see what you may do.
- (nft image, nft file, where is nft stored) An NFT's picture or file is often stored somewhere else, with the token pointing to it. Depending on how it is stored, it could change or become unavailable.

_Keywords: own an nft, nft ownership, nft copyright, nft licence, nft license, nft rights, commercial rights, nft metadata, where nft image is stored, nft terms_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · NFT OWNERSHIP AND RIGHTS

You buy an NFT of a drawing. What does owning it usually give you?

A. Automatic copyright to the drawing
B. A record on the blockchain that your wallet holds that token; rights to the art depend on the terms
C. The right to stop anyone from viewing it
D. A share of the creator's future sales

Correct answer: B
Explanation: An NFT records that a wallet holds a token. Copyright and commercial rights usually depend on the creator's terms or licence.
```

---

## L127: 🧱 Sidechains: separate blockchains connected to another chain

A sidechain is a separate blockchain that runs next to another blockchain and is connected to it, usually through a bridge. People use sidechains because they can offer faster or cheaper transactions, or different features.

How it usually works:
• You move coins to the sidechain through a bridge. The original coins are locked or held, and a matching token appears on the sidechain. (Lesson 35 covers bridges.)
• To go back, the matching token is returned or burned, and the original coins are released.

How sidechains differ from layer 2 networks:
• A sidechain is its own blockchain with its own way of securing itself, such as its own set of validators. Its safety depends on that setup. (Lesson 93 covers layer 2 networks, which post summaries or proofs back to a main chain.)
• A sidechain's validators or bridge can have their own risks, including bugs, fewer validators, or control by a small group.

What to check before using one:
• How the sidechain is secured, and who runs it.
• Which bridge is official, linked from the sidechain's own website.
• Which token you will receive, and on which network. Check the network name in your wallet.
• Keep a little of the sidechain's fee token for transactions there.

Warning signs:
• Look-alike bridge sites from search ads or DMs.
• "Support" saying your funds are stuck on a sidechain and asking for your seed phrase.

A sidechain can be useful, but it is a separate chain with its own security and bridge risks.

**Try this:** Look up one sidechain on its official website. Write down how it says it is secured, which bridge it links to as official, and which token pays fees there.

**Quiz**
1. What is a sidechain?
   - A type of seed phrase
   - ✅ A separate blockchain connected to another chain, usually through a bridge
   - A hardware wallet
   - A crypto exchange
   - _A sidechain is a separate blockchain that runs next to another blockchain and is connected to it, usually through a bridge._
2. What does a sidechain's safety mainly depend on?
   - The main chain alone, always
   - The colour of its logo
   - The number of users on social media
   - ✅ Its own security setup, such as its own validators, plus its bridge
   - _A sidechain secures itself in its own way, so its safety depends on that setup and on the bridge that connects it._
3. Before moving funds to a sidechain, which bridge should you use?
   - ✅ The official bridge linked from the sidechain's own website
   - The first one in search results
   - One linked in a DM
   - Any site with the sidechain's logo
   - _Look-alike bridge sites appear in search ads and DMs. Use the official bridge linked from the sidechain's own website._

**FAQ**
- (sidechain, side chain, what is a sidechain) A sidechain is a separate blockchain connected to another blockchain, usually through a bridge. It can offer faster or cheaper transactions, but has its own security.
- (sidechain vs layer 2, sidechain or layer 2) A sidechain secures itself in its own way, such as with its own validators. A layer 2 posts summaries or proofs back to a main chain. Lesson 93 covers layer 2 networks.
- (sidechain bridge, move to sidechain) Moving to a sidechain usually uses a bridge. Use the official bridge linked from the sidechain's own website, and check the network and token you'll receive.

_Keywords: sidechain, side chain, separate blockchain, two-way peg, sidechain bridge, sidechain security, sidechain validators, move to sidechain_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · SIDECHAINS

How does a sidechain usually connect to the blockchain it runs next to?

A. Through a new seed phrase
B. Through an email account
C. Through a bridge
D. Through a hardware wallet PIN

Correct answer: C
Explanation: Sidechains are usually connected to another blockchain through a bridge, which locks or holds coins on one side and provides a matching token on the other.
```

---

## L128: ⚖️ The blockchain scalability trade-off: speed, cost and decentralization

Scalability means how many transactions a blockchain can handle, and how quickly and cheaply. Everyone wants a network that is fast, cheap, secure and open to many participants. In practice, improving one of these can put pressure on the others. This is often called the scalability trade-off.

Why the trade-off exists:
• If blocks are bigger or come faster, more data must be stored and checked by the computers that verify the chain.
• If running that software needs expensive hardware or fast internet, fewer people can do it themselves. That can leave verification to a smaller group.
• A smaller group of verifiers can make a network easier to control or pressure.

Ways networks try to scale:
• Changing the main chain itself, such as block size or timing, within its rules.
• Moving activity to other layers, such as layer 2 networks or sidechains. (Lesson 93 covers layer 2 networks. Lesson 127 covers sidechains.)
• Each approach has its own trade-offs and risks.

What to understand as a beginner:
• "Fastest" or "cheapest" is not the same as "safest". Look at how a network is secured and who can verify it.
• Fees can still rise on a fast network when it gets busy.
• Be wary of projects that claim unlimited speed with no trade-offs.

A network's speed and fees are only part of the picture. How it stays secure and decentralized matters too.

**Try this:** Look up two blockchains on their official documentation. Write down how each describes its speed, fees, and who can run the software that verifies the chain.

**Quiz**
1. What does scalability mean for a blockchain?
   - How many coins exist
   - How old the network is
   - ✅ How many transactions it can handle, and how quickly and cheaply
   - The price of its token
   - _Scalability is about how many transactions a blockchain can handle, and how quickly and cheaply._
2. Why can making blocks bigger or faster create a trade-off?
   - ✅ More data must be stored and checked, so fewer people may be able to verify the chain themselves
   - It makes coins worth more
   - It removes all fees forever
   - It stops new users from joining
   - _Bigger or faster blocks mean more data to store and check. If verifying needs expensive hardware, fewer people can do it themselves._
3. A project claims unlimited speed with no trade-offs. What should you think?
   - It must be the safest network
   - ✅ Be wary: scaling usually involves trade-offs, so look at how the network is secured
   - Speed proves security
   - Buy immediately
   - _Claims of unlimited speed with no trade-offs are a warning sign. Look at how a network is secured and who can verify it._

**FAQ**
- (scalability, blockchain scalability, what is scalability) Scalability means how many transactions a blockchain can handle, and how quickly and cheaply. Improving it can put pressure on security or decentralization.
- (scalability trade-off, fast blockchain, cheap blockchain) Fast or cheap is not the same as safest. Bigger or faster blocks mean more data to check, which can leave verification to fewer participants.
- (how networks scale, scaling solutions) Networks may change the main chain within its rules, or move activity to layer 2 networks or sidechains. Each approach has its own trade-offs.

_Keywords: scalability, blockchain scalability, scalability trade-off, throughput, transactions per second, fast blockchain, cheap blockchain, decentralization trade-off, block size_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · SCALABILITY TRADE-OFFS

Is a blockchain that advertises itself as the fastest and cheapest automatically the safest?

A. Yes, speed means security
B. Yes, if fees are zero
C. Yes, if it has many followers
D. No, fast or cheap is not the same as safest; look at how it is secured

Correct answer: D
Explanation: Scaling often involves trade-offs between speed, cost, security and decentralization. Look at how a network is secured and who can verify it.
```

---

## L129: 🪙 Bitcoin's supply limit: why there will only ever be a fixed number of bitcoin

Bitcoin's rules set a maximum supply: only about twenty-one million bitcoin will ever exist. New bitcoin is created as part of the reward for adding blocks, called the block reward.

How the supply grows:
• Miners who add blocks receive the block reward, plus transaction fees. (Lesson 115 covers proof of work and miners.)
• About every four years, the block reward is cut in half. This is called the halving. (Lesson 22 mentions the halving and market cycles.)
• Because each reward is smaller over time, the amount of new bitcoin slows down, and the total approaches the limit without going past it.
• Each bitcoin can be divided into one hundred million smaller units, called satoshis, so people can own small fractions.

What this does and doesn't mean:
• A fixed supply is part of Bitcoin's rules. Changing it would require wide agreement across the network, and attempts to change rules can lead to splits. (Lesson 120 covers hard forks.)
• Scarcity alone doesn't set a price. Price depends on what buyers and sellers do, and it can rise or fall.
• Some bitcoin is believed to be lost forever, for example when keys or backups are gone. Lost coins still count toward the total, but can't be moved.

Other coins have different rules: some have their own limits, and some keep issuing new coins. Check a coin's supply rules in its official documentation.

**Try this:** Look up Bitcoin's maximum supply and the current block reward in a reliable reference or official documentation. Then check the supply rules of one other coin and write down how they differ.

**Quiz**
1. About how many bitcoin will ever exist, according to Bitcoin's rules?
   - Unlimited
   - About one million
   - It changes every year
   - ✅ About twenty-one million
   - _Bitcoin's rules set a maximum supply of about twenty-one million bitcoin._
2. What happens to the block reward at each halving?
   - It doubles
   - ✅ It is cut in half
   - It stays the same
   - It is paid to holders
   - _About every four years, the block reward is cut in half, so the amount of new bitcoin slows down over time._
3. Does a fixed supply guarantee that Bitcoin's price will rise?
   - Yes, always
   - Yes, after every halving
   - ✅ No, price depends on what buyers and sellers do and can rise or fall
   - Only in some countries
   - _Scarcity alone doesn't set a price. Price depends on buyers and sellers, and it can rise or fall._

**FAQ**
- (bitcoin supply, 21 million, supply limit, max supply) Bitcoin's rules set a maximum supply of about twenty-one million bitcoin. New bitcoin comes from block rewards, which shrink over time.
- (halving, block reward, bitcoin issuance) About every four years, the block reward is cut in half. The total supply approaches the limit without going past it.
- (lost bitcoin, satoshi, fractions of bitcoin) Each bitcoin can be divided into one hundred million satoshis. Some bitcoin is believed to be lost forever when keys or backups are gone.

_Keywords: bitcoin supply, supply limit, 21 million, fixed supply, max supply, bitcoin issuance, block reward, halving schedule, lost bitcoin, scarcity_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · BITCOIN SUPPLY LIMIT

Why does the amount of new bitcoin created slow down over time?

A. About every four years the block reward is cut in half
B. Exchanges stop selling it
C. Holders vote to pause it
D. Miners run out of computers

Correct answer: A
Explanation: The block reward is cut in half about every four years, so new bitcoin is created more slowly and the total approaches the fixed limit.
```

---

## L130: 🎮 Crypto games and in-game tokens: wallet connections, game items and reward tokens

Some video games use blockchains for in-game items, currencies or rewards. Items might be NFTs, and the game's currency might be a token. Some games are described as "play and earn", where playing can earn tokens or items.

What to understand:
• A crypto game may ask you to connect a wallet, or may create a wallet for you. Know which wallet you are connecting, and keep your main holdings in a wallet that doesn't connect to games. (Lesson 25 covers hot, cold and burner wallets.)
• Connecting a wallet doesn't have to give permission to move funds, but signing a transaction or approval can. Read every wallet pop-up before you approve. (Lesson 65 covers blind signing.)
• Game tokens and items can lose value, and rewards can change or stop. Earning in a game is not a guaranteed income.
• Some in-game items or tokens can be traded, but their value depends on demand.

Safer habits:
• Download games and launchers only from official websites or official app stores.
• Use a separate wallet with small amounts for games.
• Check what a game asks you to buy before you spend, and only spend what you can afford to lose.

Warning signs:
• A "free crypto game" download or launcher from a DM, ad or unknown site. (Lesson 71 covers fake game mods and malware.)
• A game or "support" asking for your seed phrase to log in, claim rewards or fix an account.
• Promises of steady income just for playing.

**Try this:** Look up one crypto game on its official website. Write down whether it uses its own wallet or asks you to connect one, which tokens or items it uses, and where the official download is.

**Quiz**
1. A crypto game asks you to connect a wallet. Which wallet is the safer choice?
   - ✅ A separate wallet with small amounts, not the one holding your main funds
   - The wallet with all your savings
   - A friend's wallet
   - Any wallet, it doesn't matter
   - _Use a separate wallet with small amounts for games, and keep your main holdings in a wallet that doesn't connect to games._
2. Can tokens or rewards earned in a crypto game lose value?
   - No, game rewards are fixed
   - Only if the game closes
   - Only on weekends
   - ✅ Yes, game tokens and items can lose value, and rewards can change or stop
   - _Game tokens and items can lose value, and rewards can change or stop. Earning in a game is not a guaranteed income._
3. A game's "support" asks for your seed phrase to claim your rewards. What should you do?
   - Share it, support needs it
   - Share it if the game is popular
   - ✅ Never share it: no real game or support needs your seed phrase
   - Share only half the words
   - _No real game or support needs your seed phrase. Requests for it are a scam warning sign._

**FAQ**
- (crypto game, blockchain game, in-game tokens) Some games use blockchains for items, currencies or rewards. Game tokens and items can lose value, and rewards can change or stop.
- (connect wallet to game, game wallet) Use a separate wallet with small amounts for games, and read every wallet pop-up before you approve.
- (play and earn, game rewards, free crypto game) Earning in a game is not a guaranteed income. Download games only from official sources, and never share your seed phrase.

_Keywords: crypto game, blockchain game, in-game tokens, game items nft, play and earn, game wallet, game launcher, connect wallet to game, game token rewards_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · CRYPTO GAMES AND IN-GAME TOKENS

Where should you download a crypto game or its launcher?

A. From a link in a DM
B. From the official website or an official app store
C. From any ad that offers free tokens
D. From a file shared in a comment

Correct answer: B
Explanation: Downloads from DMs, ads or unknown sites can hide malware. Use the official website or an official app store.
```

---

## L131: 📉 Averaging down: buying more after a price falls, and how it can grow your risk

Averaging down means buying more of a coin after its price has fallen, so the average price you paid goes down. Some people do this hoping the price will recover.

Example: you buy a coin, and later its price is much lower. If you buy more at the lower price, your average purchase price drops. But you now own more of that coin.

What to understand:
• A lower average price doesn't make the coin more likely to recover. A falling price can keep falling, and some coins never recover.
• Buying more puts more of your money into the same coin. If it keeps falling, your loss in money is bigger.
• Averaging down is different from dollar-cost averaging, which buys a set amount on a regular schedule, whatever the price. (Lesson 96 covers dollar-cost averaging.)
• Adding to a losing position out of frustration or hope can be an emotional decision. (Lesson 23 covers trading psychology.)

Questions to ask before buying more:
• Would I buy this coin today if I didn't already own it?
• How much of my total would be in this one coin after buying more?
• What is my plan if the price keeps falling?
• Am I using money I can afford to lose?

Averaging down changes your average price. It doesn't change the risk of the coin, and it can make a loss bigger.

**Try this:** Imagine you bought a coin and its price then fell by half. Write down what would happen to your average price and to the total amount at risk if you bought the same amount again. No real purchase needed.

**Quiz**
1. What does averaging down mean?
   - Selling everything at a loss
   - ✅ Buying more of a coin after its price has fallen, which lowers your average purchase price
   - Setting a price alert
   - Moving coins to a new wallet
   - _Averaging down means buying more of a coin after its price has fallen, so the average price you paid goes down._
2. Does a lower average purchase price make a coin more likely to recover?
   - ✅ No, the price can keep falling, and you now own more of that coin
   - Yes, always
   - Yes, if you buy twice
   - Only for large coins
   - _A lower average price doesn't change whether the coin recovers. Buying more puts more money into the same coin._
3. How is averaging down different from dollar-cost averaging?
   - They are exactly the same
   - Dollar-cost averaging only happens after a rise
   - Averaging down is done on an exchange only
   - ✅ Averaging down buys more because the price fell; dollar-cost averaging buys a set amount on a regular schedule whatever the price
   - _Dollar-cost averaging follows a regular schedule whatever the price. Averaging down is buying more because the price fell._

**FAQ**
- (averaging down, average down, buying more after a drop) Averaging down means buying more of a coin after its price has fallen, lowering your average purchase price. It also puts more money into the same coin.
- (averaging down risk, adding to a losing position) A lower average price doesn't make a coin more likely to recover. If it keeps falling, the loss in money is bigger.
- (averaging down vs dca, difference averaging down) Dollar-cost averaging buys a set amount on a regular schedule whatever the price. Averaging down buys more because the price fell.

_Keywords: averaging down, average down, buying more after a drop, lower average price, adding to a losing position, buying the dip, doubling down_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · AVERAGING DOWN

You buy more of a coin after its price falls, lowering your average purchase price. What is the risk?

A. There is no risk
B. The coin is guaranteed to recover
C. You now have more money in that coin, so if it keeps falling the loss is bigger
D. Your wallet becomes less secure

Correct answer: C
Explanation: Averaging down lowers your average price, but it puts more money into the same coin. If the price keeps falling, the loss in money is bigger.
```

---

## L132: 📓 Keeping a trading journal: writing down your plan and reviewing your decisions

A trading journal is a notebook or file where you write down your trades and, just as importantly, the reasons behind them. Looking back at it can help you notice habits, like buying because of hype or selling in a panic.

What to write down:
• The date, the coin, and whether you bought or sold.
• The amount, the price, and any fees.
• Why you made the decision: your plan, your reason for entering, and where you planned to exit.
• How you felt, such as excited, rushed or worried.
• Later: what happened, and what you learned.

Why it can help:
• It shows patterns over time, not just one trade.
• It helps you compare what you planned with what you actually did.
• It can make emotional decisions easier to spot. (Lesson 23 covers FOMO, FUD and trading psychology.)
• Records of trades can also help with taxes, but a journal's main purpose here is learning from your decisions. (Lesson 29 covers crypto tax basics.)

Safety:
• Never write your seed phrase, private keys or passwords in a journal, especially an online one.
• Be careful with apps or websites that ask you to connect a wallet with spending permissions just to track trades. Read-only tracking is different from signing.

A journal doesn't predict prices. It helps you understand your own decisions.

**Try this:** Start a simple journal on paper or in a notes app. For your next practice decision, or a past one you remember, write down the reason, the plan, how you felt, and what you learned. Don't include any secret keys.

**Quiz**
1. What is a trading journal?
   - A type of crypto wallet
   - An exchange account
   - ✅ A record of your trades and the reasons behind them
   - A price prediction tool
   - _A trading journal is a notebook or file where you write down your trades and the reasons behind them._
2. Why can reviewing a trading journal help?
   - It guarantees profits
   - It lowers trading fees
   - It hides your trades
   - ✅ It can show patterns in your decisions over time, like buying because of hype
   - _A journal shows patterns over time and helps compare what you planned with what you actually did._
3. Should you write your seed phrase in a trading journal?
   - Yes, for safekeeping
   - ✅ No, never write your seed phrase, private keys or passwords in a journal
   - Yes, if the journal is online
   - Only the first few words
   - _Seed phrases, private keys and passwords should never be written in a journal, especially an online one._

**FAQ**
- (trading journal, trade journal, trading diary) A trading journal is a notebook or file where you write down your trades and the reasons behind them, so you can review your decisions.
- (what to write in journal, journal entries) Write the date, coin, buy or sell, amount, price, fees, your reason and plan, how you felt, and later what you learned.
- (journal seed phrase, journal safety) Never write your seed phrase, private keys or passwords in a journal. Be careful with tracking apps that ask for wallet permissions.

_Keywords: trading journal, trade journal, trading diary, decision log, review trades, why I bought, lessons learned, trading notes_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · TRADING JOURNALS

What is the main benefit of keeping a trading journal?

A. It predicts the next price move
B. It removes all trading risk
C. It lowers network fees
D. It helps you review your decisions and notice habits over time

Correct answer: D
Explanation: A journal records your trades and reasons, so you can compare plans with actions and spot patterns like buying because of hype.
```

---

## L133: 🏷️ Soulbound and non-transferable tokens: tokens meant to stay in one wallet

Most tokens can be sent from one wallet to another. Some tokens are designed so they can't be transferred after they are issued. These are often called soulbound tokens, or non-transferable tokens.

What they can be used for:
• Showing a credential, membership, achievement or attendance, like a badge for completing a course or joining an event.
• Recording something about a wallet, sometimes called an attestation.

What to understand:
• Because the token stays in the wallet it was issued to, it usually can't be sold or given away.
• If you lose access to that wallet, you may lose access to the token too, unless the issuer has a way to reissue it.
• Some designs let the issuer revoke or remove the token.
• A soulbound token shows what the issuer recorded. It doesn't prove that the issuer is trustworthy, and it doesn't make a wallet safe.
• Because they are tied to a wallet, these tokens can reveal information about you if they are public.

Safety tips:
• Only claim or accept tokens like these from projects you checked yourself, using official links.
• Read the wallet pop-up before signing. A "claim your badge" page can be a fake site. (Lesson 43 covers fake airdrops.)
• Never enter your seed phrase to claim a badge or credential.

A soulbound token is meant to stay with one wallet. Treat claim pages with the same care as any other wallet request.

**Try this:** Search for one project that offers badges, credentials or soulbound tokens, using its official website. Write down what the token represents, whether it can be transferred, and whether the issuer can revoke it.

**Quiz**
1. What is a soulbound or non-transferable token?
   - ✅ A token designed so it can't be transferred after it is issued
   - A token that doubles every day
   - A type of seed phrase
   - A hardware wallet feature
   - _Soulbound tokens are designed so they can't be transferred after they are issued. They often represent credentials, memberships or achievements._
2. Can you usually sell a soulbound token?
   - Yes, on any marketplace
   - ✅ No, it usually can't be sold or given away because it stays in the wallet it was issued to
   - Yes, if you pay a fee
   - Only to the issuer
   - _A soulbound token stays in the wallet it was issued to, so it usually can't be sold or given away._
3. A "claim your badge" page asks you to enter your seed phrase. What should you do?
   - Enter it to claim
   - Enter it if the badge is free
   - ✅ Never enter it: no real claim needs your seed phrase
   - Ask a friend to enter theirs
   - _No real claim needs your seed phrase. A claim page asking for it is a scam._

**FAQ**
- (soulbound, soulbound token, non-transferable token) Soulbound or non-transferable tokens are designed so they can't be transferred after they are issued. They can represent credentials, memberships or achievements.
- (sell soulbound, transfer badge) A soulbound token stays in the wallet it was issued to, so it usually can't be sold or given away. Some issuers can revoke it.
- (claim badge, claim credential) Only claim badges or credentials from projects you checked yourself, using official links. Never enter your seed phrase to claim one.

_Keywords: soulbound, soulbound token, non-transferable token, non transferable nft, credentials on chain, badges, attestations, wallet identity token_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · SOULBOUND TOKENS

What is special about a soulbound token?

A. It is designed to stay in the wallet it was issued to and usually can't be transferred
B. It can be copied to any wallet
C. It earns interest
D. It replaces your seed phrase

Correct answer: A
Explanation: Soulbound tokens are designed so they can't be transferred after they are issued, so they usually stay in the wallet they were issued to.
```

---

## L134: 🕶️ Privacy coins: cryptocurrencies designed to hide transaction details

Most public blockchains let anyone look up transactions, including addresses and amounts, on a block explorer. Some cryptocurrencies, often called privacy coins, are designed to hide details such as the sender, receiver or amount. Some other networks offer optional privacy features.

What to understand:
• Privacy features can protect people's financial information, for example so strangers can't easily see balances or payments.
• The same features can make it harder for others to trace funds. Because of that, some exchanges and some countries restrict or limit privacy coins. Rules differ by place and can change.
• An exchange might stop supporting a privacy coin, or ask for extra checks. (Lesson 110 covers exchange delistings.)
• Privacy features on a blockchain are different from keeping your own information private, like not posting balances or wallet details. (Lesson 74 covers privacy and physical safety. Lesson 118 covers Bitcoin change addresses.)
• Privacy does not make a coin safe to buy, and it doesn't protect you from scams.

Safety and legal notes:
• Check the rules where you live before using privacy coins.
• Don't assume a privacy coin is anonymous in every situation. How private it is depends on the design and how it is used.
• Be wary of anyone who says a privacy coin is a way to hide from taxes or the law.

Privacy coins are built to hide transaction details. Understand how they work, and the rules that apply to you, before using them.

**Try this:** Look up one privacy coin in a reliable reference. Write down which transaction details it aims to hide, whether privacy is always on or optional, and whether any exchanges you know of list it.

**Quiz**
1. What are privacy coins designed to do?
   - Guarantee profits
   - Remove all fees
   - Replace seed phrases
   - ✅ Hide transaction details such as the sender, receiver or amount
   - _Privacy coins are designed to hide details such as the sender, receiver or amount._
2. Why do some exchanges or countries restrict privacy coins?
   - Because they are always free
   - Because they are too slow
   - ✅ Because their features can make it harder to trace funds
   - Because they use paper
   - _Privacy features can make tracing funds harder, so some exchanges and countries restrict or limit privacy coins. Rules differ by place._
3. Someone says a privacy coin is a way to hide from taxes or the law. What should you think?
   - ✅ Be wary: privacy features don't make hiding from taxes or the law acceptable, and rules differ by place
   - That's the main purpose
   - It's fine if the coin is popular
   - It's fine for small amounts
   - _Privacy features can protect financial information, but they don't make hiding from taxes or the law acceptable. Check the rules where you live._

**FAQ**
- (privacy coin, privacy coins, private transactions) Privacy coins are designed to hide transaction details such as the sender, receiver or amount. Some other networks offer optional privacy features.
- (privacy coin restrictions, privacy coin delisting) Because privacy features can make tracing funds harder, some exchanges and countries restrict or limit privacy coins. Rules differ by place and can change.
- (privacy coin safe, anonymous coin) Privacy doesn't make a coin safe to buy or protect you from scams. Check the rules where you live before using privacy coins.

_Keywords: privacy coin, privacy coins, private transactions, hidden amounts, shielded, transaction privacy, privacy features, exchange delisting privacy_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · PRIVACY COINS

What is a privacy coin designed to do?

A. Guarantee a steady price
B. Hide transaction details such as the sender, receiver or amount
C. Make transactions free
D. Protect your seed phrase

Correct answer: B
Explanation: Privacy coins are designed to hide transaction details such as the sender, receiver or amount. Some exchanges and countries restrict them.
```


# Costco Cat Crypto Class: next wave L105-L114 (DRAFT)

Written Dec 16 2026. Not yet merged into `lessons.json` (left untouched on purpose). Same schema as `lessons.json` lessons: n, title, keywords, body, try, quiz (3), faq (3), added.
General crypto safety only: no Red Flags, no coin called a scam, no contract addresses, no stats. Correct answers are shuffled across A-D.

To merge later: append the objects in `lessons_L105_L114.json` to `lessons.json` -> lessons, and add 85-94 to meta.order where wanted.

---

## L105: 🧺 Crypto index and basket products: one product that holds a mix of coins

A crypto index or basket product holds a mix of several cryptocurrencies, often chosen by a set of rules, like the largest coins by size. Instead of buying each coin yourself, you buy one product that follows the whole mix.

What to understand:
• The product's value moves with the coins inside it. If most of them fall, the basket falls too. A mix spreads risk across coins, but it doesn't remove price risk.
• Some baskets are tokens on a blockchain. Others are accounts or products held by a company. Who holds the coins, and what you can withdraw, depends on the product. (Lesson 82 covers custody risk. Lesson 92 covers crypto ETFs, which are fund shares bought through a brokerage.)
• Baskets are often rebalanced, meaning the mix is adjusted back to its rules. Rebalancing can bring trading costs.

What to check before using one:
• What's in the basket, and how the mix is chosen and updated.
• Fees: management fees, trading fees and withdrawal fees.
• Who holds the underlying coins, and whether you can withdraw coins or only sell the product.
• The official documents on the provider's own website.

Warning signs:
• A platform or "manager" offering a crypto index with guaranteed or steady high returns.
• Someone asking you to send crypto to a wallet to "join" an index or basket.
• A basket token whose contract address doesn't match the provider's official links. (Lesson 6 covers contract addresses.)

A basket can make a mix simpler to hold. It still carries the ups and downs of the coins inside it.

**Try this:** Look up one crypto index or basket product on its provider's official website. Write down which coins it holds, how the mix is chosen, the fees, and who holds the coins.

**Quiz**
1. What does a crypto index or basket product hold?
   - Only one coin
   - ✅ A mix of several cryptocurrencies
   - Only cash
   - Only NFTs
   - _An index or basket product holds a mix of several cryptocurrencies, often chosen by a set of rules._
2. Does holding a basket of coins remove price risk?
   - Yes, baskets never fall
   - Yes, if it holds ten coins
   - ✅ No, a mix spreads risk but the basket can still fall
   - Only on weekends
   - _A mix spreads risk across coins, but if most of them fall, the basket falls too._
3. Someone asks you to send crypto to a wallet to "join" their crypto index, promising steady high returns. What should you think?
   - It's a normal index purchase
   - Send a small amount to test it
   - It's safe if they send a chart
   - ✅ It's a warning sign: guaranteed returns and wallet payments are red flags
   - _Guaranteed returns and requests to send crypto to a wallet are warning signs. Check any product on the provider's official website._

**FAQ**
- (crypto index, basket, index product) A crypto index or basket product holds a mix of several cryptocurrencies. Its value moves with the coins inside it, so it can still fall.
- (basket fees, index fees, rebalancing) Check management, trading and withdrawal fees, and remember rebalancing the mix can bring trading costs. Read the provider's official documents.
- (join index, index manager) Be wary of anyone offering guaranteed returns on a crypto index, or asking you to send crypto to a wallet to join one. Those are warning signs.

_Keywords: crypto index, index product, basket product, crypto basket, index token, basket of coins, rebalancing fees, index holdings, managed basket, fake index platform_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · CRYPTO INDEX PRODUCTS

A crypto index or basket product holds a mix of several coins. If most of those coins fall in price, what usually happens to the basket?

A. It falls too: a mix spreads risk but doesn't remove it
B. It rises automatically
C. It stays exactly the same
D. It turns into cash

Correct answer: A
Explanation: A basket's value moves with the coins inside it. Spreading across coins can reduce the impact of one coin, but it doesn't remove price risk.
```

---

## L106: ⚡ The Lightning Network: fast, small Bitcoin payments, invoices and channels

The Lightning Network is a payment system built on top of Bitcoin. It's designed for fast, small payments, like paying for a coffee, without writing every payment onto the Bitcoin blockchain itself.

How it works, simply:
• People and businesses open payment channels by locking some bitcoin on the Bitcoin blockchain.
• Payments can travel across connected channels from the sender to the receiver.
• To receive a payment, you usually share a Lightning invoice, often as a QR code. Many invoices include the amount and an expiry time.
• Some wallets also offer a Lightning address, which looks a bit like an email address.

What to know:
• Payments are usually quick, but they can fail if there isn't enough room along the route. A failed payment doesn't go through.
• Invoices usually expire. An expired invoice needs a new one.
• Some Lightning wallets are custodial: the provider holds the bitcoin for you. Others let you hold your own keys, which can involve managing channels and backups. (Lesson 25 covers hot and cold wallets.)
• Lightning wallets can have their own backup needs. Follow the official wallet's backup instructions.

Safer habits:
• Before paying, check the amount and who you're paying in your wallet's preview.
• Use Lightning wallets from official sources, and check the developer name.
• Never share your seed phrase or wallet backup with anyone, including "Lightning support".
• Try small amounts while you learn how a wallet works.

Lightning can make small Bitcoin payments quick. Read each invoice before you pay it.

**Try this:** Open a Lightning wallet's official help pages and find how it handles backups, and whether it holds the bitcoin for you or lets you hold your own keys. Write down what you find. Don't share any backup.

**Quiz**
1. What is the Lightning Network designed for?
   - ✅ Fast, small Bitcoin payments
   - Storing seed phrases
   - Mining new coins
   - Creating NFTs
   - _Lightning is built on top of Bitcoin for fast, small payments._
2. A Lightning invoice has passed its expiry time. What should happen?
   - Pay it anyway
   - The payment doubles
   - ✅ A new invoice is needed
   - The wallet is locked
   - _Lightning invoices usually expire. An expired invoice needs a new one._
3. Before paying a Lightning invoice, what should you check?
   - Only the colour of the QR code
   - Nothing
   - Your seed phrase
   - ✅ The amount and who you're paying, in your wallet's preview
   - _Check the amount and the receiver in your wallet's preview before paying._

**FAQ**
- (lightning, lightning network) The Lightning Network is a payment system built on top of Bitcoin for fast, small payments, using payment channels.
- (lightning invoice, invoice expired) A Lightning invoice is a payment request, often a QR code, and it usually has an expiry time. If it expired, ask for a new one.
- (custodial lightning, lightning wallet) Some Lightning wallets are custodial, meaning the provider holds the bitcoin. Others let you hold your own keys. Check the official wallet's details and backup instructions.

_Keywords: lightning network, lightning, bitcoin payments, lightning invoice, payment channel, lightning wallet, custodial lightning wallet, lnurl, lightning address, channel capacity_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · LIGHTNING NETWORK

What is the Lightning Network?

A. A new type of seed phrase
B. A payment system built on top of Bitcoin for fast, small payments
C. A crypto exchange
D. A hardware wallet brand

Correct answer: B
Explanation: Lightning is built on top of Bitcoin and is designed for fast, small payments using payment channels.
```

---

## L107: 🟧 Bitcoin Ordinals and inscriptions: data like images written onto satoshis

Ordinals are a way of numbering and tracking individual satoshis, the smallest units of bitcoin. An inscription attaches data, like an image, text or other file, to a satoshi. People often trade inscriptions much like NFTs.

What to understand:
• An inscription lives on the Bitcoin blockchain, attached to the satoshi that carries it.
• The satoshi itself is still bitcoin, but the value people put on an inscription depends on demand, which can change quickly.
• Not every Bitcoin wallet can see or handle inscriptions. Sending from a wallet that doesn't understand them can accidentally move or damage them. Check that a wallet supports inscriptions before using it for them.
• Inscriptions can be large files, and activity around them can make Bitcoin network fees rise when the network is busy.

Risks and warning signs:
• Fake mint sites that copy a popular inscription collection and ask you to connect a wallet or send bitcoin. (Lesson 81 covers look-alike NFT collections.)
• Inscriptions or tokens you didn't ask for that point to a website. Don't visit links from unexpected items. (Lesson 43 covers surprise tokens and NFTs.)
• Marketplaces or "support" asking for your seed phrase.
• Hype that promises quick profits.

Safer habits:
• Reach marketplaces and mint pages from official links or your own bookmarks.
• Use a wallet that supports inscriptions, and keep valuable inscriptions separate from everyday spending.
• Read your wallet's preview before approving anything.
• Treat inscriptions as collectibles with changing demand, not as guaranteed value.

Inscriptions are an interesting use of Bitcoin. Handle them with a wallet that understands them, and check every site before connecting.

**Try this:** Look up the official help pages of a Bitcoin wallet you know and find out whether it supports viewing and sending inscriptions safely. Write down what it says.

**Quiz**
1. What is a satoshi?
   - A Bitcoin wallet brand
   - ✅ The smallest unit of bitcoin
   - A type of exchange
   - A seed phrase word
   - _A satoshi is the smallest unit of bitcoin. Ordinals number and track individual satoshis._
2. Why check that a Bitcoin wallet supports inscriptions before using it for them?
   - Inscriptions need a different internet connection
   - Wallets charge extra otherwise
   - Inscriptions only work on phones
   - ✅ A wallet that doesn't understand them can accidentally move or damage them
   - _Not every Bitcoin wallet can see or handle inscriptions, so sending from one that doesn't can move or damage them by accident._
3. A mint site for a popular inscription collection is linked in a DM from a stranger. What should you do?
   - ✅ Reach the project through its official links or your own bookmarks
   - Connect your wallet quickly
   - Send bitcoin to reserve a spot
   - Share your seed phrase to verify
   - _Fake mint sites copy popular collections. Reach projects through official links or bookmarks, not stranger DMs._

**FAQ**
- (ordinals, inscriptions, inscription) Ordinals number and track individual satoshis, the smallest units of bitcoin. An inscription attaches data, like an image, to a satoshi, and inscriptions are often traded like NFTs.
- (inscription wallet, ordinals wallet) Not every Bitcoin wallet can see or handle inscriptions. Use a wallet that supports them, so they aren't moved or damaged by accident.
- (fake mint, inscription mint) Fake mint sites copy popular collections. Reach mint pages and marketplaces from official links or your own bookmarks, and never share your seed phrase.

_Keywords: ordinals, inscriptions, bitcoin ordinals, inscription, satoshi, rare sats, ordinals marketplace, bitcoin nft, inscribed, brc_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · ORDINALS AND INSCRIPTIONS

Why should you use a Bitcoin wallet that supports inscriptions when handling them?

A. All wallets handle them the same way
B. It makes inscriptions worth more
C. A wallet that doesn't understand inscriptions can accidentally move or damage them
D. It removes network fees

Correct answer: C
Explanation: Not every Bitcoin wallet can see or handle inscriptions. A wallet that doesn't understand them can move or damage them by accident.
```

---

## L108: 📧 Wallets that sign in with email or a social login: convenient, but who controls the keys?

Some newer wallets let you create and open a wallet by signing in with an email address, or with a Google, Apple or other social account, instead of writing down a seed phrase. They're often called seedless, embedded or social login wallets. They're convenient, but it's worth knowing how the keys are handled.

How the keys may be handled:
• Some split the key into parts, sometimes called key shares, held in different places, such as your device and the provider. This is sometimes called MPC.
• Some keep an encrypted copy of the key that is unlocked when you sign in.
• Some are custodial: the provider controls the keys for you. (Lesson 1 covers self-custody.)

Why it matters:
• Your email or social account can become the way back into the wallet. If someone takes over that account, they may be able to reach the wallet.
• If the provider shuts down, changes its service, or locks your account, getting access could depend on the provider's recovery process.
• Recovery options differ. Some let you export a private key or seed phrase, others don't. Read the provider's official help pages.

Safer habits:
• Protect the email or social account linked to the wallet with a strong, unique password and two-factor login. (Lesson 68 covers account security.)
• Find out who controls the keys, and what recovery options exist, before keeping much in the wallet.
• If key export is offered, store any exported key or seed phrase offline, never in email, notes or the cloud. (Lesson 58 covers cloud backups.)
• Watch for fake wallet emails or login pages. Reach the wallet through its official app or site.
• Never share login codes. No real support needs them.

An easy sign-in is nice. Just know which account protects the wallet, and who controls the keys.

**Try this:** If you use, or are curious about, a wallet that signs in with email or a social account, read its official help pages and write down who controls the keys, how recovery works, and whether you can export a key.

**Quiz**
1. With a wallet that signs in using your email, what can your email account become?
   - A hardware wallet
   - A bank account
   - ✅ A way back into the wallet, so it needs strong protection
   - A blockchain
   - _The email or social account can become the way back into the wallet. Protect it with a strong, unique password and two-factor login._
2. What does MPC mean for some seedless wallets?
   - ✅ The key is split into parts held in different places
   - The wallet has no keys
   - The provider prints your seed phrase
   - The wallet is insured
   - _In some MPC designs the key is split into parts, or key shares, held in different places such as your device and the provider._
3. Before keeping much in a social login wallet, what should you find out?
   - The colour of the app icon
   - ✅ Who controls the keys and what recovery options exist
   - How many followers the provider has
   - Nothing
   - _Know who controls the keys and how recovery works, including whether you can export a key, before keeping much in the wallet._

**FAQ**
- (email wallet, social login, seedless wallet) Some wallets let you sign in with email or a social account instead of a seed phrase. Find out who controls the keys and how recovery works.
- (mpc, key shares) Some seedless wallets use MPC, splitting the key into parts held in different places, such as your device and the provider.
- (email wallet security, login wallet hacked) Protect the email or social account linked to the wallet with a strong, unique password and two-factor login, and watch for fake login pages.

_Keywords: email wallet, social login wallet, sign in with google, seedless wallet, embedded wallet, mpc wallet, key shares, wallet recovery email, no seed phrase wallet, login wallet_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · EMAIL AND SOCIAL LOGIN WALLETS

You use a wallet that you open by signing in with your email. Why does protecting that email account matter?

A. It doesn't, email is separate from wallets
B. It makes transactions faster
C. It lowers network fees
D. It can be the way back into the wallet, so a takeover could put the wallet at risk

Correct answer: D
Explanation: For email or social login wallets, the linked account can be the way back in. Protect it with a strong, unique password and two-factor login.
```

---

## L109: 🤖 Telegram trading bots: buying and selling from a chat, and who holds the wallet

Telegram trading bots let people buy and sell tokens by tapping buttons or typing commands in a chat. Many of them create a wallet for you inside the bot, so you can start quickly. That convenience comes with trade-offs.

What to understand:
• Many trading bots are custodial: the bot's service creates the wallet and holds its private key. If the service is hacked, shut down, or run by bad actors, funds in that wallet can be at risk. (Lesson 82 covers custody risk.)
• Bots often charge fees on each trade, and fast trades can add up.
• Bots make trading fast, which can encourage quick, emotional trades. Speed isn't the same as a good decision. (Lesson 23 covers FOMO and trading psychology.)
• Some bots let you export the wallet's private key. Treat an exported key like a seed phrase: never share it, and don't leave it sitting in a chat.

Warning signs:
• Copycat bots with names or usernames close to a popular bot's.
• A "bot" that asks you to type or paste your seed phrase or private key into the chat.
• Links to bot "updates" or "verification" pages that ask you to connect or verify a wallet.
• Promises of automatic profits.

Safer habits:
• Find a bot only through the official project's website or links, and check the exact username.
• Keep only small amounts in a bot wallet, and move profits out to a wallet you control.
• Turn on any security PIN or password the bot offers for withdrawals.
• Never paste a seed phrase or private key into any chat, and be careful exporting keys where others or other apps could see them.
• Protect your Telegram account with two-step verification.

A trading bot can be handy for quick trades. Just remember who holds the wallet, and keep only what you can afford to lose there.

**Try this:** If you've used a Telegram trading bot, check its official help pages: does the bot hold the wallet's key, can you export it, and is there a security PIN for withdrawals? Write down what you find, without exporting anything into a chat.

**Quiz**
1. In many Telegram trading bots, who holds the private key of the wallet created inside the bot?
   - Only you
   - Telegram itself for every user
   - Nobody
   - ✅ The bot's service
   - _Many trading bots are custodial: the bot's service creates the wallet and holds its private key._
2. A Telegram bot asks you to paste your seed phrase to "import" your wallet. What should you do?
   - Paste it, bots are private
   - ✅ Never paste a seed phrase into any chat
   - Paste only half
   - Paste it if the bot is popular
   - _Never paste a seed phrase or private key into any chat. A bot asking for it is a warning sign._
3. What's a sensible way to use a trading bot wallet?
   - Keep all your savings in it
   - Share its key with friends
   - ✅ Keep only small amounts there and move profits to a wallet you control
   - Leave exported keys in the chat
   - _Keep only small amounts in a bot wallet, and move profits out to a wallet you control._

**FAQ**
- (telegram trading bot, trading bot, bot wallet) Many Telegram trading bots create a wallet for you and hold its private key. Keep only small amounts there, and move profits to a wallet you control.
- (fake trading bot, copycat bot) Copycat bots use names close to popular bots. Find a bot only through the official project's website or links, and check the exact username.
- (export private key, bot export key) Treat an exported private key like a seed phrase. Never share it, and don't leave it sitting in a chat where others or other apps could see it.

_Keywords: telegram trading bot, trading bot, bot wallet, custodial bot, export private key, fake trading bot, copycat bot, bot fees, chat trading, sniper bot telegram_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · TELEGRAM TRADING BOTS

A Telegram trading bot created a wallet for you. In many such bots, who holds that wallet's private key?

A. The bot's service
B. Only you, always
C. Your phone company
D. No one

Correct answer: A
Explanation: Many trading bots are custodial: the service holds the wallet's private key. Keep only small amounts there.
```

---

## L110: 📤 When an exchange delists a token: deadlines, withdrawals and fake delisting notices

Sometimes an exchange removes a token from its platform. This is called delisting. It can happen for reasons like low trading activity, a project shutting down, or the exchange's own rules.

What usually happens:
• The exchange announces the delisting, often with dates: when trading stops, and sometimes when deposits and withdrawals of that token stop.
• After trading stops, you usually can't sell that token on the exchange any more.
• If withdrawals stay open for a while, you may be able to withdraw the token to a wallet that supports it, on the right network.
• After the deadlines, getting the token out can be difficult or impossible, depending on the exchange.

What to do if a token you hold is delisted:
• Read the official announcement on the exchange's own website or app, and write down every deadline.
• Check whether the token can be withdrawn, to which networks, and whether you have a wallet that supports it.
• Decide early whether to sell before trading stops or withdraw, if those options are available. Leave time before deadlines.
• Keep records of what happened for your own notes and tax records. (Lesson 29 covers tax basics.)

Fake delisting notices:
• Scammers send emails or messages saying a token will be delisted and you must "move" it to a wallet they give you, or click a link to "secure" it.
• Check any notice by opening the exchange's official app or website yourself, not through the message's link.

A delisting isn't always a loss, but missed deadlines can be. Check official announcements and act early.

**Try this:** Open an exchange's official announcements page and look for any delisting notices. For one of them, write down the dates when trading stops and when withdrawals stop, if listed.

**Quiz**
1. What does it mean when an exchange delists a token?
   - ✅ The exchange removes the token from its platform
   - The token is added to the exchange
   - The token's price is fixed
   - The token becomes a stablecoin
   - _Delisting means the exchange removes a token from its platform, often with dates for when trading and withdrawals stop._
2. Your exchange announces it will delist a token you hold. Where should you check the deadlines?
   - A link in an email about the delisting
   - A stranger's DM
   - A random group chat
   - ✅ The exchange's official announcement on its own website or app
   - _Check official announcements on the exchange's own website or app, and write down every deadline._
3. An email says your token will be delisted and you must move it to a wallet address in the email. What should you do?
   - Send it quickly before the deadline
   - Reply with your seed phrase
   - ✅ Don't use the address: check the exchange's official app or website yourself
   - Forward it to friends
   - _Fake delisting notices try to make you move tokens to a scammer's wallet. Check through the exchange's official app or website yourself._

**FAQ**
- (delisting, delist, delisted) Delisting is when an exchange removes a token from its platform. Announcements often include dates for when trading, deposits and withdrawals stop.
- (delisting deadline, withdrawal deadline) Write down every deadline from the official announcement. After withdrawals stop, getting the token out can be difficult or impossible.
- (fake delisting, delisting email) Scammers send fake delisting notices asking you to move tokens to their wallet or click a link. Check through the exchange's official app or website yourself.

_Keywords: delisting, delist, token delisting, exchange delisting, delisting deadline, withdrawal deadline, delisting notice, trading halt, fake delisting email, removed from exchange_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · EXCHANGE DELISTINGS

An email says a token you hold will be delisted and tells you to move it to a wallet address in the email. What should you do?

A. Send it right away
B. Don't use that address: check the exchange's official app or website yourself
C. Reply with your seed phrase
D. Send half to be safe

Correct answer: B
Explanation: Fake delisting notices push you to move tokens to a scammer's wallet. Check any notice through the exchange's official app or website yourself.
```

---

## L111: 💧 Liquid staking tokens: staking receipts you can still move or trade

When you stake crypto, the staked coins are often locked for a while. Liquid staking is a service that stakes for you and gives you a token in return. That token is sometimes called a liquid staking token, or a staking receipt. You can usually move, trade or use it while the original coins stay staked.

How it usually works:
• You deposit a coin, like SOL, into a liquid staking service.
• You receive a liquid staking token that represents your staked share plus rewards.
• Rewards often show up as the liquid staking token becoming worth more of the original coin over time, or as more tokens, depending on the design.
• To get the original coin back, you swap the token, or unstake through the service, which can take time.

Risks to understand:
• Smart contract risk: the service's code could have bugs or be exploited.
• Price differences: on the open market, a liquid staking token can trade below the value of the staked coin, especially during market stress.
• Unstaking delays: getting back the original coin through the service can take days, depending on the network and service.
• Validator risk: some networks can penalize misbehaving validators, which can reduce rewards. (Lesson 70 covers staking and yield promises.)
• Extra layers: using liquid staking tokens in lending or other apps adds more smart contract risk.

Warning signs:
• Fake "liquid staking" sites or tokens copying a well-known service's name.
• Promises of guaranteed high returns.
• A look-alike token whose contract address doesn't match the service's official links. (Lesson 6 covers contract addresses.)

Safer habits:
• Start from the service's official website or your wallet's own staking feature.
• Check the token's contract address from official sources.
• Understand how to unstake, and how long it takes, before depositing.
• Try a small amount first.

A liquid staking token lets staked coins stay usable. It still carries staking risk, plus the risks of the service itself.

**Try this:** Look up one liquid staking token on its service's official website. Write down which coin it represents, how rewards show up, how unstaking works and how long it takes.

**Quiz**
1. What do you usually receive when you deposit a coin into a liquid staking service?
   - A new seed phrase
   - ✅ A liquid staking token that represents your staked share
   - Cash in your bank
   - An NFT of your stake
   - _A liquid staking service stakes for you and gives you a liquid staking token, or staking receipt, that represents your staked share plus rewards._
2. Can a liquid staking token trade below the value of the staked coin on the open market?
   - ✅ Yes, especially during market stress
   - No, it always matches exactly
   - Only on weekends
   - No, the price is fixed by law
   - _On the open market, a liquid staking token can trade below the value of the staked coin, especially during market stress._
3. Before depositing into a liquid staking service, what should you understand?
   - Only the logo
   - The service's follower count
   - Nothing
   - ✅ How to unstake and how long it takes
   - _Understand how to unstake and how long it takes, and check the token's contract address from official sources, before depositing._

**FAQ**
- (liquid staking, liquid staking token, staking receipt) Liquid staking stakes your coins through a service and gives you a token that represents your staked share. You can usually move or trade that token while the coins stay staked.
- (liquid staking risk, lst risk) Risks include smart contract bugs, the token trading below the staked coin's value, unstaking delays and validator penalties.
- (unstake liquid staking, get staked coins back) You can swap the liquid staking token or unstake through the service. Unstaking through the service can take time, depending on the network and service.

_Keywords: liquid staking, liquid staking token, staking receipt, staked token, lst, unstaking, exchange rate staking, liquid staking depeg, restaking_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · LIQUID STAKING TOKENS

You deposit SOL into a liquid staking service. What do you usually get back?

A. Your SOL locked with nothing in return
B. A hardware wallet
C. A liquid staking token that represents your staked share
D. A bank deposit receipt

Correct answer: C
Explanation: A liquid staking service gives you a liquid staking token, or staking receipt, representing your staked share. It can usually be moved or traded while the coins stay staked.
```

---

## L112: 🧾 Crypto options: calls, puts, expiry dates and the premium you pay

An option is a contract that gives the buyer the right, but not the obligation, to buy or sell something at a set price, called the strike price, on or before a set date, called the expiry. Some platforms offer options on cryptocurrencies.

The basics:
• A call option gives the right to buy at the strike price. A put option gives the right to sell at the strike price.
• The buyer pays a price for the option, called the premium.
• If the option isn't worth using by expiry, it can expire worthless, and the buyer loses the premium.
• The seller of an option receives the premium but takes on an obligation, and can face large losses depending on how the contract is set up.

Why options are risky for beginners:
• Options are complex. The price of an option depends on several things, including the underlying price, time left and how much prices are swinging.
• Time works against buyers: as expiry gets closer, an option can lose value if it isn't worth using.
• Options can involve leverage-like exposure, so losses can be large compared with the amount paid. (Lesson 28 covers leverage and liquidation.)
• Rules on offering options differ by country, and some platforms aren't available where you live.

Warning signs:
• "Guaranteed" options strategies or paid signal groups promising steady profits.
• Platforms that ask you to deposit crypto to a wallet to start options trading.
• Pressure to trade bigger or faster.

This is general education, not a recommendation to trade options. If you're curious, learn the terms first, consider practising without real money, and only ever risk what you can afford to lose.

**Try this:** Write down the definitions of these five options terms in your own words: call, put, premium, strike price and expiry. Then check them against a reputable educational source.

**Quiz**
1. What does a call option give the buyer?
   - The right to sell at the strike price
   - A guaranteed profit
   - ✅ The right to buy at the strike price
   - Free crypto
   - _A call option gives the right to buy at the strike price. A put option gives the right to sell._
2. An option buyer holds an option that expires worthless. What happens to the premium they paid?
   - It is refunded
   - It doubles
   - It becomes a new option
   - ✅ It is lost
   - _If an option expires worthless, the buyer loses the premium._
3. What does the seller of an option take on?
   - No risk at all
   - ✅ An obligation, which can lead to large losses depending on the contract
   - Only the right to buy
   - A guaranteed profit
   - _The seller receives the premium but takes on an obligation, and can face large losses depending on how the contract is set up._

**FAQ**
- (crypto options, options, call option, put option) An option gives the buyer the right, but not the obligation, to buy (call) or sell (put) at a set strike price on or before the expiry date.
- (premium, option premium) The premium is the price the buyer pays for an option. If the option expires worthless, the buyer loses the premium.
- (options risk, options seller) Options are complex. Buyers can lose the premium, and sellers take on obligations that can lead to large losses. Learn the terms first and only risk what you can afford to lose.

_Keywords: crypto options, options, call option, put option, premium, strike price, expiry date, options seller, options contract, derivatives_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · CRYPTO OPTIONS

You buy a crypto option and it expires worthless. What happens to the premium you paid for it?

A. You get it back in full
B. It doubles
C. It is turned into the underlying coin
D. It is lost

Correct answer: D
Explanation: If an option expires worthless, the buyer loses the premium they paid.
```

---

## L113: 🏦 Buying crypto with money from your bank: payment checks, holds and fake bank calls

Many people buy crypto by moving money from their bank account to an exchange, using a bank transfer, card or other payment method. Banks watch payments for fraud, so a payment to a crypto platform can sometimes be checked, delayed or declined.

What can happen:
• A bank or card provider may hold or review a payment while it checks that you made it.
• It may ask you to confirm a payment, or ask questions about where the money is going.
• A card payment for crypto may be declined, or treated differently from a normal purchase, depending on the bank and card.
• Some payment methods can be reversed, like certain card payments, while others usually can't. Exchanges may place holds on crypto bought with reversible methods until the payment settles.

How to handle it:
• Use payment methods in your own name, and follow the exchange's official deposit instructions.
• If your bank asks questions, answer honestly. Hiding the purpose of a payment can cause more problems.
• If you're unsure whether a bank message is real, contact the bank yourself using the number on your card or its official website.
• Keep records of deposits and purchases. (Lesson 29 covers tax basics.)

Scam warning signs:
• A caller claiming to be your bank says your account is at risk and tells you to move money to crypto to "protect" it. (Lesson 51 covers crypto ATM scams.)
• A "bank" message links to a page asking for your login, codes or seed phrase.
• Someone offers to buy crypto for you if you send them money first.

A bank check can be normal. A caller telling you to move money into crypto to keep it safe is not.

**Try this:** Check your bank's or card provider's official website or app for its information on crypto purchases, such as whether card payments for crypto are allowed. Write down what you find.

**Quiz**
1. Why might a bank hold or review a payment to a crypto platform?
   - ✅ It may be checking for fraud that you made the payment
   - Banks always block crypto
   - The crypto price changed
   - The exchange asked for a bonus
   - _Banks watch payments for fraud, so a payment to a crypto platform can sometimes be checked, delayed or declined._
2. Your bank asks questions about a payment you're making to an exchange. What should you do?
   - Hide that it's for crypto
   - ✅ Answer honestly
   - Give them your seed phrase
   - Ignore the bank forever
   - _Answer honestly. Hiding the purpose of a payment can cause more problems._
3. A caller says they're from your bank and tells you to move your money into crypto to protect it. What should you do?
   - Follow their instructions
   - Move half to be safe
   - ✅ Treat it as a scam: hang up and contact your bank yourself using an official number
   - Give them your wallet address
   - _Real banks don't tell you to move money into crypto to protect it. Hang up and contact your bank through an official number._

**FAQ**
- (bank hold, payment hold, bank declined) Banks watch payments for fraud, so a payment to a crypto platform can sometimes be checked, delayed or declined. Contact your bank through official channels if you're unsure.
- (source of funds, bank questions) If your bank asks questions about a crypto payment, answer honestly. Hiding the purpose of a payment can cause more problems.
- (fake bank call, bank says move to crypto) A caller claiming to be your bank who tells you to move money into crypto to protect it is a scam sign. Hang up and contact your bank yourself using an official number.

_Keywords: buying crypto, bank transfer, bank hold, payment hold, source of funds, bank declined, card declined, bank questions, fake bank call, bank warning_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · BANK CHECKS AND CRYPTO

A caller says they're from your bank and tells you to move your savings into crypto to keep it safe. What should you do?

A. Hang up and contact your bank yourself using an official number
B. Move the money as told
C. Move a small amount first
D. Give the caller your seed phrase

Correct answer: A
Explanation: Real banks don't tell customers to move money into crypto to protect it. Hang up and contact your bank yourself using the number on your card or its official website.
```

---

## L114: ⚖️ Rebalancing a crypto portfolio: bringing your mix of holdings back to your plan

Rebalancing means adjusting your holdings back toward a mix you chose in advance. Over time, prices move, so one holding can grow to a bigger share of your portfolio than you planned.

How it works:
• You choose a target mix, for example a certain share in each holding.
• Later, you check how far the mix has drifted from the target.
• You adjust by selling some of what grew and buying some of what shrank, or by adding new money to the holdings that are below target.

Two common ways people decide when to rebalance:
• On a schedule, like every few months.
• When a holding drifts past a set amount from its target.

Things to keep in mind:
• Rebalancing is about keeping to your plan. It doesn't guarantee a profit or prevent losses.
• Every trade can cost fees or spreads, and selling can have tax effects. Frequent rebalancing can add costs. (Lesson 29 covers tax basics.)
• A plan should fit money you can afford to lose. (Lesson 27 covers risk management and diversification.)
• Doing nothing is also a choice, and it may be fine for small amounts.

Warning signs:
• Apps, bots or strangers promising that automatic rebalancing guarantees profits.
• "Portfolio managers" who ask you to send crypto to their wallet. (Lesson 88 covers copy trading.)
• Pressure to rebalance into a coin someone is promoting.

A target mix is a plan you set yourself. Rebalancing is simply checking in and bringing your holdings back toward it.

**Try this:** On paper only, write down a target mix for an imaginary portfolio, then imagine one holding doubles. Work out what you would sell or add to get back to your target. Don't include any real balances or wallet details.

**Quiz**
1. What does rebalancing a portfolio mean?
   - Selling everything at once
   - Borrowing to buy more
   - Moving crypto to a new wallet
   - ✅ Adjusting holdings back toward a mix you chose in advance
   - _Rebalancing means adjusting holdings back toward a target mix you chose in advance._
2. Does rebalancing guarantee a profit?
   - Yes, always
   - Yes, if done weekly
   - ✅ No, it keeps to your plan but doesn't guarantee profit or prevent losses
   - Only for large portfolios
   - _Rebalancing is about keeping to your plan. It doesn't guarantee a profit or prevent losses._
3. Why can frequent rebalancing add costs?
   - ✅ Every trade can cost fees or spreads, and selling can have tax effects
   - It never involves trades
   - It deletes your wallet
   - It raises network fees for everyone
   - _Every trade can cost fees or spreads, and selling can have tax effects, so frequent rebalancing can add costs._

**FAQ**
- (rebalancing, rebalance) Rebalancing means adjusting your holdings back toward a target mix you chose in advance, after price moves change the shares.
- (when to rebalance, rebalance schedule) People often rebalance on a schedule, like every few months, or when a holding drifts past a set amount from its target.
- (rebalancing costs, rebalancing fees) Every trade can cost fees or spreads, and selling can have tax effects. Frequent rebalancing can add costs.

_Keywords: rebalancing, rebalance, portfolio mix, target allocation, allocation, portfolio plan, calendar rebalancing, threshold rebalancing, trading costs, rebalancing taxes_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · REBALANCING

What does rebalancing a crypto portfolio mean?

A. Selling everything and leaving crypto
B. Adjusting your holdings back toward a mix you chose in advance
C. Borrowing money to buy more
D. Sending crypto to a portfolio manager

Correct answer: B
Explanation: Rebalancing means bringing your holdings back toward a target mix you chose in advance. It doesn't guarantee a profit.
```


# Costco Cat Crypto Class: next wave L145-L154 (DRAFT)

Written Dec 16 2026. Not yet merged into `lessons.json` (left untouched on purpose). Same schema as `lessons.json` lessons: n, title, keywords, body, try, quiz (3), faq (3), added.
General crypto safety only: no Red Flags, no coin called a scam, no contract addresses, no stats. Correct answers are shuffled across A-D.

To merge later: append the objects in `lessons_L145_L154.json` to `lessons.json` -> lessons, and add 145-154 to meta.order where wanted.

---

## L145: 📶 Grid trading bots: automatic buy and sell orders placed across a price range

A grid trading bot is a tool that places a set of buy and sell orders at evenly spaced prices inside a range you choose. The idea is to buy a little when the price dips to a lower level and sell a little when it rises to a higher level, over and over, without you watching the chart.

How a grid is usually set up:
• You choose a lower price and an upper price. Together they make the range.
• You choose how many grid levels to place inside the range.
• The bot places buy orders below the current price and sell orders above it.
• When a buy order fills, the bot usually places a sell order one level higher, and the other way round.

What to understand before using one:
• Grids are built for prices that move up and down inside the range. If the price leaves the range and keeps going, the bot may stop trading, or you may be left holding coins that fell in price.
• Every filled order can carry a trading fee, and many small trades mean many fees.
• Past results shown by a bot or a bot seller don't promise future results.
• A bot follows its settings. It doesn't know news, and it can't protect you from a sudden crash.

Access and safety:
• Some bots run inside an exchange and connect with an API key. Give a bot key only the permissions it needs, and never withdrawal permission. (The weekday quiz "API Keys" covers key permissions.)
• A bot should never need your seed phrase or private key. (Lesson 109 covers Telegram trading bots and who holds the wallet.)

Warning signs:
• "Guaranteed profit" or "no risk" bot offers.
• A bot that asks for your seed phrase, or an API key that can withdraw.
• Pressure to deposit more to "keep the bot running."

A grid bot automates a plan. It doesn't remove risk, and the plan is still yours.

**Try this:** On paper, draw a price range with five evenly spaced levels. Mark which levels would hold buy orders and which would hold sell orders if the price started in the middle. Then write down what could happen if the price fell below your lowest level.

**Quiz**
1. What does a grid trading bot do?
   - Guarantees a profit every day
   - ✅ Places buy and sell orders at spaced prices inside a range you choose
   - Stores your seed phrase safely
   - Pays your network fees
   - _A grid bot places buy and sell orders at evenly spaced prices inside a range you choose._
2. A grid bot is running and the price falls below the bottom of its range and keeps falling. What can happen?
   - The bot always makes a profit
   - The exchange refunds all losses
   - ✅ The bot may stop trading, or you may be left holding coins that fell in price
   - The range automatically moves down with no risk
   - _Grids are built for prices that stay inside the range. If the price leaves the range and keeps falling, the bot may stop trading or leave you holding coins worth less._
3. Why can trading fees matter for a grid bot?
   - Fees are refunded after every trade
   - Grid bots never pay fees
   - Fees only apply when the bot is switched off
   - ✅ Every filled order can carry a trading fee, and many small trades mean many fees
   - _Every filled order can carry a trading fee. A grid bot can make many small trades, so fees can add up._

**FAQ**
- (grid trading, grid bot) A grid trading bot places buy and sell orders at evenly spaced prices inside a range you choose, aiming to buy lower and sell higher as the price moves.
- (grid range, price leaves range) Grids are built for prices that move inside the range. If the price leaves the range and keeps going, the bot may stop trading or leave you holding coins that fell in price.
- (bot api key, bot permissions) If a bot connects with an API key, give it only the permissions it needs and never withdrawal permission. A bot should never need your seed phrase.

_Keywords: grid trading, grid bot, grid trading bot, price range, grid levels, automated trading, trading bot settings, sideways market, bot fees, trading bot api key_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · GRID TRADING BOTS

A grid trading bot places buy and sell orders at evenly spaced prices. What do you usually choose first?

A. A lower price and an upper price that make the range
B. Your seed phrase
C. The coin's future price
D. A withdrawal address for the bot

Correct answer: A
Explanation: You choose a lower price and an upper price to make the range, then how many grid levels to place inside it.
```

---

## L146: ✒️ Digital signatures: how your wallet proves you approved something without revealing your private key

When you approve a transaction in your wallet, the wallet creates a digital signature. A digital signature is a piece of data made with your private key that proves the approval came from the key holder, without showing the private key itself.

How it fits together:
• Your private key is the secret. It stays inside your wallet and is never sent with a transaction. (Lesson 1 covers what a wallet stores.)
• Your public key and public address can be shared, so people can send you crypto.
• When you approve, your wallet uses the private key to sign that specific transaction or message.
• The network can check the signature against your public key. If it matches, the network accepts that the key holder approved it.

Why it matters:
• Anyone can check a signature, but nobody can work out your private key from it.
• A signature is tied to the exact data that was signed. Changing that data would break the match.
• Because a signature is proof of approval, a signature you didn't mean to give can still count. That's why reading what you sign matters. (Lesson 65 covers blind signing.)

Signing a message:
• Wallets can also sign a plain message, for example to prove you control an address when logging in to a site.
• Read any message before you sign it. Some messages can give permissions, so treat them with the same care as transactions.

Good habits:
• Check what your wallet shows before you approve: what moves, where it goes, and which site asked.
• Never share your private key or seed phrase. A signature is not the same as sharing your key.
• If a site asks you to sign something you can't read or didn't expect, stop and check.

A digital signature lets you prove approval without giving away the secret that controls your funds.

**Try this:** Next time your wallet asks you to approve something, pause and look for three things: which site asked, what the request will do, and whether it is a transaction or a message. Write down what you found, without approving anything you don't understand.

**Quiz**
1. What does a digital signature on a crypto transaction prove?
   - ✅ That the key holder approved that specific transaction, without revealing the private key
   - That the transaction can be reversed
   - That the sender's identity was checked by a bank
   - That the private key was shared with the network
   - _A digital signature is made with the private key and proves the key holder approved that specific transaction or message. The private key itself is never revealed._
2. Can someone work out your private key from a digital signature?
   - Yes, every signature shows the key
   - Yes, if they know your public address
   - ✅ No, a signature proves approval without revealing the private key
   - Only on weekends
   - _Anyone can check a signature against your public key, but nobody can work out your private key from it._
3. A website asks your wallet to sign a message to prove you control your address. What should you do?
   - Sign right away, because messages can't do anything
   - Share your seed phrase instead
   - Sign it and post the signature publicly
   - ✅ Read the message first, because some messages can give permissions
   - _Signed messages can sometimes give permissions. Read any message before signing, and treat it with the same care as a transaction._

**FAQ**
- (digital signature, wallet signature) A digital signature is data made with your private key that proves the key holder approved a specific transaction or message, without revealing the private key.
- (verify signature, public key check) The network checks a signature against your public key. If it matches, the network accepts that the key holder approved it.
- (sign a message, signed message) Wallets can sign plain messages, for example to prove you control an address. Read any message before signing, because some messages can give permissions.

_Keywords: digital signature, signature, sign a transaction, private key signature, public key, verify a signature, prove ownership, wallet signature, signature request, signed message_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · DIGITAL SIGNATURES

When you approve a transaction, your wallet makes a digital signature. What is it made with?

A. Your public address
B. Your private key
C. Your email password
D. The exchange's key

Correct answer: B
Explanation: A digital signature is made with your private key. It proves you approved the transaction without revealing the key.
```

---

## L147: 🌍 Sending crypto to someone in another country: networks, fees, timing and local rules

Some people use crypto to send money to family or friends in another country. It can work, but both sides need to agree on the details, and the person receiving it may face their own fees, rules and exchange options.

Before you send:
• Agree on which coin or token, and which network. The same token can exist on more than one network, and a transfer on the wrong network may not arrive. (Lesson 67 covers wrong networks and missing memos.)
• Check the receiving address with the person directly, through a channel you trust. Read the full address.
• If the coin or token needs a memo or tag on that exchange or network, include it.
• Send a small test amount first, especially the first time you send to that address.

Costs and value:
• You pay a network fee, and an exchange may charge its own withdrawal fee.
• If you send a coin whose price can change, its value may be different by the time the other person sells or spends it. Stablecoins are designed to track a currency, but they carry their own risks. (Lesson 34 covers stablecoins.)
• The person receiving may pay fees to sell the crypto and withdraw local money, and may get a different exchange rate.

The other side:
• Ask whether the person can receive that coin on that network, and whether they can sell it where they live.
• Rules about crypto differ by country and can change. The person receiving should check what applies where they live.

Warning signs:
• A stranger offers to "help" send money abroad and asks you to send crypto to their wallet first.
• Someone asks for your seed phrase to "set up" the transfer.
• Pressure to send quickly, without checking the address.

Sending crypto abroad works best when both sides agree on the coin, the network and the address, and check the costs on each end.

**Try this:** Imagine you want to send crypto to a friend in another country. Write a short checklist of what you would agree with them first: the coin or token, the network, the address, any memo, a test amount, and how they would turn it into local money.

**Quiz**
1. Before sending crypto to someone in another country, what should you agree on with them?
   - Their seed phrase
   - ✅ Which coin or token, which network, and the receiving address
   - Their bank password
   - Nothing, any address works
   - _Agree on the coin or token, the network and the receiving address. The same token can exist on more than one network._
2. Why send a small test amount first when sending crypto to a new address abroad?
   - It lowers the coin's price
   - It is required by every blockchain
   - It makes the transfer anonymous
   - ✅ It lets you confirm the address, network and any memo work before sending more
   - _A small test amount helps confirm that the address, network and any memo are right before you send the full amount._
3. The person receiving crypto abroad wants to turn it into local money. What should they check?
   - ✅ Whether they can sell that coin where they live, what fees apply, and the local rules
   - Only the colour of their wallet app
   - Whether the sender's seed phrase is valid
   - Nothing, crypto always turns into cash for free
   - _The receiver may pay fees to sell and withdraw, may get a different exchange rate, and should check the rules where they live._

**FAQ**
- (send crypto abroad, another country) Before sending crypto to someone in another country, agree on the coin or token, the network and the receiving address, and send a small test amount first.
- (cash out abroad, receiving country) The person receiving may pay fees to sell crypto and withdraw local money, and rules about crypto differ by country. They should check what applies where they live.
- (cross-border fees, transfer costs) Sending crypto abroad can involve a network fee, an exchange withdrawal fee, and fees or exchange rates on the receiving side.

_Keywords: send crypto abroad, another country, international transfer, cross-border, family overseas, receiving country, local exchange, cash out abroad, transfer fees, local rules_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · SENDING CRYPTO ABROAD

You're sending crypto to family in another country for the first time. What is a careful step?

A. Send the full amount right away
B. Ask them for their seed phrase
C. Agree on the coin and network, check the address with them, and send a small test first
D. Post their address publicly

Correct answer: C
Explanation: Agree on the coin and network, confirm the address with the person directly, and send a small test amount before the full amount.
```

---

## L148: ☂️ Hedging: taking a position meant to reduce the risk of a price move, and what it costs

Hedging means taking a position that is meant to reduce the effect of a price move on something you already hold. If the price moves against your holdings, the hedge is meant to gain value or pay out, which can offset part of the loss.

Simple picture:
• You hold a coin and worry its price may fall.
• You add a hedge that is designed to gain if the price falls.
• If the price falls, the hedge may offset part of the loss. If the price rises, the hedge may lose value, which reduces the gain on your holdings.

Ways people hedge in crypto:
• Selling or reducing part of a holding, which lowers exposure without any extra product.
• Some traders use futures or perpetual contracts that gain when the price falls. These can involve leverage and liquidation risk. (Lesson 28 covers leverage and liquidation.)
• Some traders use options, such as a put option, which gives the right to sell at a set price before expiry. Buying an option costs a premium. (Lesson 112 covers crypto options.)

What hedging costs:
• Fees, premiums, funding payments or spreads can make a hedge cost money even when it works.
• A hedge is rarely perfect. It may cover only part of the risk, and prices on different markets can move differently.
• A hedge can lose money on its own if the price moves the other way.

Things to keep in mind:
• Hedging is a risk tool, not a way to make guaranteed profit.
• Products used for hedging can be complex. Understand how one works, including its costs and risks, before using it.
• Watch for offers that sell "hedging bots" or "risk-free hedging" and ask for deposits or wallet access.

A hedge can soften a price move. It has its own costs, and it doesn't make risk disappear.

**Try this:** On paper, imagine you hold a coin and add a hedge meant to gain if the price falls. Write two short lines: what could happen to your holdings and the hedge if the price falls, and what could happen if the price rises. Add one cost a hedge might have.

**Quiz**
1. What is hedging in crypto?
   - Buying as much of a coin as possible
   - A way to reverse transactions
   - ✅ Taking a position meant to reduce the effect of a price move on something you hold
   - A type of seed phrase backup
   - _Hedging means taking a position meant to reduce the effect of a price move on something you already hold._
2. You hold a coin and add a hedge designed to gain if the price falls. The price then rises. What may happen?
   - ✅ The hedge may lose value, which reduces the gain on your holdings
   - The hedge always doubles your profit
   - Nothing can change
   - The exchange refunds the hedge
   - _If the price rises, a hedge designed to gain when the price falls may lose value, which reduces the gain on your holdings._
3. Which statement about hedging is true?
   - Hedging removes all risk
   - ✅ A hedge has costs, may cover only part of the risk, and can lose money on its own
   - Hedging guarantees a profit
   - Hedging is free on every platform
   - _Hedges have costs such as fees, premiums or funding payments, may cover only part of the risk, and can lose money if the price moves the other way._

**FAQ**
- (hedging, hedge) Hedging means taking a position that is meant to reduce the effect of a price move on something you already hold.
- (hedge cost, cost of hedging) Hedges can cost fees, premiums, funding payments or spreads, and a hedge may lose value if the price moves the other way.
- (ways to hedge, protective position) Some people hedge by selling part of a holding. Traders may also use futures or put options, which have their own risks such as leverage, liquidation or premiums.

_Keywords: hedging, hedge, crypto hedge, reduce risk, offset losses, protective position, hedge cost, short hedge, options hedge, partial hedge_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · HEDGING

What does hedging mean in crypto?

A. Sending crypto to a new wallet
B. Guessing the next price exactly
C. Sharing your seed phrase with a broker
D. Taking a position meant to reduce the effect of a price move on something you hold

Correct answer: D
Explanation: A hedge is a position meant to reduce the effect of a price move on something you already hold. It has costs and doesn't remove all risk.
```

---

## L149: 📖 Learn-and-earn programs: small crypto rewards for finishing lessons, and how to spot fake ones

Some crypto companies run learn-and-earn programs. You watch short lessons or videos, answer a quiz, and may receive a small amount of crypto as a reward.

How these programs usually work:
• You sign up with the company that runs the program, often an exchange or a learning platform.
• You complete a lesson and pass its quiz.
• If you qualify, the reward is credited to your account on that platform.
• Programs often have limits, such as a set number of rewards, rewards for new users only, or rewards that depend on where you live.

What to check:
• Who runs the program, and whether it is listed on the company's official website or app.
• The terms: who can take part, what the reward is, and whether there are limits or end dates.
• Whether the reward is locked, or must be traded or held for a time before it can be withdrawn.
• Whether the lessons are balanced, or mostly promote one token.

Safety:
• A real learn-and-earn program doesn't ask for your seed phrase or private key.
• You shouldn't need to deposit money or pay a fee to receive a learning reward.
• A reward is a small thank-you for learning. It is not income you can count on, and the reward token's price can change.

Warning signs:
• A link in a DM, ad or comment offering "learn and earn" rewards on a site you've never heard of.
• A page that asks you to connect your wallet and sign to "claim" a learning reward. (Lesson 43 covers fake airdrops.)
• A request to pay a fee or deposit to unlock your reward.

Learn-and-earn can be a simple way to study crypto basics. Start from the official site, read the terms, and never share your seed phrase.

**Try this:** Find a learn-and-earn page by typing the company's official website address yourself. Read its terms and write down three things: who can take part, what the reward is, and whether the reward has any limits or lock-up. Don't connect a wallet.

**Quiz**
1. What is a learn-and-earn program?
   - A program where you pay to join a trading group
   - A loan that must be repaid in crypto
   - A wallet backup service
   - ✅ A program where you finish lessons and quizzes and may receive a small crypto reward
   - _In a learn-and-earn program you watch lessons, answer quizzes and may receive a small amount of crypto as a reward._
2. A learn-and-earn page asks you to connect your wallet and sign to claim your reward. What should you do?
   - Connect and sign quickly before the reward expires
   - ✅ Stop and check the program only through the company's official website or app
   - Share your seed phrase to verify
   - Pay the fee it asks for
   - _A claim page reached from a link can be fake. Check learn-and-earn programs only through the official website or app, and don't sign unexpected requests._
3. Which request should make you suspicious of a learn-and-earn offer?
   - A lesson followed by a short quiz
   - A list of countries where the program is available
   - ✅ Being asked to deposit money or pay a fee to unlock the reward
   - Terms that explain reward limits
   - _You shouldn't need to deposit money or pay a fee to receive a learning reward. Such requests are a warning sign._

**FAQ**
- (learn and earn, learn-and-earn) A learn-and-earn program gives small crypto rewards for finishing lessons and quizzes, often with limits on who can take part.
- (learn and earn safety, claim reward) A real learn-and-earn program doesn't ask for your seed phrase, a deposit or a fee. Check programs only through the company's official website or app.
- (learning rewards, reward limits) Learn-and-earn rewards can have limits, end dates or lock-ups, and the reward token's price can change. Read the terms first.

_Keywords: learn and earn, learn-and-earn, learn to earn, learning rewards, crypto lessons reward, reward for learning, educational rewards, fake learn and earn, reward token, claim reward_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · LEARN AND EARN

A link offers crypto rewards for finishing lessons. What should a real learn-and-earn program never ask for?

A. Your seed phrase or a deposit to unlock the reward
B. Your email address for sign-up
C. Answers to its quiz
D. Your country, to check eligibility

Correct answer: A
Explanation: A real learn-and-earn program never asks for your seed phrase, and you shouldn't need to deposit money or pay a fee to receive a learning reward.
```

---

## L150: 📣 Crypto crowdfunding: raising money for a project or cause with crypto, and checking a campaign is real

Crowdfunding means raising money from many people, often in small amounts, for a project, product or cause. Some campaigns accept crypto, and some run on blockchain apps.

How crypto crowdfunding can work:
• A creator or group describes the project or cause and sets a funding goal.
• Supporters send crypto to a campaign address, or contribute through a crowdfunding platform.
• Some campaigns promise rewards, such as early access to a product. Others are donations.
• Some platforms use smart contracts that hold funds and release them when conditions are met. Others send funds straight to the campaign wallet.

What to check before contributing:
• Who is behind the campaign, and whether you can find it from the creator's official website or official channels.
• What the money is for, and what happens if the goal isn't reached.
• Whether contributions can be refunded. A confirmed crypto transfer usually can't be reversed by the sender. (Lesson 87 covers crypto charity and disaster-relief scams.)
• Whether any promised reward is realistic, and whether it depends on the project being finished.

Risks:
• Funds sent to a campaign may be spent differently than planned, or the project may not be finished.
• Promised rewards or tokens may never arrive or may lose value.
• Anyone can copy a real campaign's name, images and story.

Warning signs:
• A campaign link sent by DM, with pressure to contribute quickly.
• A "new donation address" announced in a reply or comment.
• A campaign that asks you to connect your wallet and sign, instead of simply sending a contribution you chose.

If you choose to support a campaign, find it yourself through official channels, check the details, and give only what you can afford to lose.

**Try this:** Pick a crowdfunding campaign you have heard of, or imagine one. Write down four questions you would answer before contributing crypto: who is behind it, what the money is for, what happens if the goal isn't reached, and whether contributions can be refunded.

**Quiz**
1. What is crowdfunding?
   - ✅ Raising money from many people, often in small amounts, for a project, product or cause
   - Mining coins with many computers
   - A type of hardware wallet
   - An exchange withdrawal fee
   - _Crowdfunding means raising money from many people, often in small amounts, for a project, product or cause._
2. You send crypto to a crowdfunding campaign, and later the project is never finished. What is usually true?
   - The blockchain automatically refunds you
   - The campaign must return the funds within a day
   - Your wallet cancels the transfer
   - ✅ A confirmed crypto transfer usually can't be reversed by the sender
   - _A confirmed crypto transfer usually can't be reversed by the sender. Check whether contributions can be refunded before you give._
3. A crowdfunding link arrives in a DM and pressures you to contribute quickly. What should you do?
   - Contribute right away before it ends
   - Send your seed phrase to confirm
   - ✅ Find the campaign yourself through the creator's official channels before deciding
   - Share the link with friends
   - _Campaign links in DMs can lead to copies of real campaigns. Find the campaign yourself through official channels and check the details._

**FAQ**
- (crypto crowdfunding, crowdfunding) Crowdfunding means raising money from many people, often in small amounts, for a project, product or cause. Some campaigns accept crypto.
- (crowdfunding refund, campaign refund) A confirmed crypto transfer usually can't be reversed by the sender. Check what happens if a campaign's goal isn't reached and whether contributions can be refunded.
- (fake fundraiser, fake campaign) Anyone can copy a real campaign's name, images and story. Find campaigns yourself through the creator's official channels.

_Keywords: crypto crowdfunding, crowdfunding, crowdfunding campaign, fundraiser, raise money with crypto, donation campaign, project funding, campaign wallet, fake fundraiser, funding goal_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · CRYPTO CROWDFUNDING

A crypto crowdfunding link arrives in a DM and says to contribute in the next ten minutes. What is the safest move?

A. Contribute right away
B. Don't use the link; find the campaign yourself through official channels
C. Send your seed phrase to reserve a spot
D. Forward the link to everyone

Correct answer: B
Explanation: Links in DMs and pressure to hurry are warning signs. Find the campaign yourself through official channels before deciding.
```

---

## L151: 🪙 Tipping creators with crypto: small payments to artists, writers and streamers, and how to send them safely

Some artists, writers, streamers and other creators accept crypto tips: small payments sent directly to the creator to say thanks or support their work.

How crypto tipping usually works:
• A creator shares a public receiving address, a QR code, or a tip button on their page.
• Some platforms and browser tools add a tip button that sends a small amount from your wallet.
• The tip goes to the creator's address on the network being used.

Before you send a tip:
• Find the creator's tip address on their own official page or profile, not in a reply, comment or DM.
• Check the network. A tip sent on the wrong network may not arrive. (Lesson 67 covers wrong networks and missing memos.)
• Look at the network fee. For a very small tip, the fee can be a large part of the total.
• Remember that a confirmed tip usually can't be reversed.

Keeping your wallet safe:
• A tip is something you send. A real tip doesn't need your seed phrase.
• If a "tip" page asks you to connect your wallet and approve unexpected permissions, stop and check. (Lesson 65 covers blind signing.)
• Use only an amount you are happy to give away.

Warning signs:
• An address posted by someone pretending to be the creator in replies or comments.
• A tip page that asks for your seed phrase or private key.
• Messages saying you must tip to unlock a prize, reward or giveaway.

Tipping a creator with crypto is simple when you use the creator's own address, check the network and fee, and give only what you choose.

**Try this:** Think of a creator you enjoy. Without sending anything, write down how you would find their real tip address, what you would check about the network and fee, and one warning sign that would make you stop.

**Quiz**
1. What is a crypto tip to a creator?
   - A loan the creator must repay
   - ✅ A small payment sent directly to a creator to say thanks or support their work
   - A fee paid to the blockchain validators only
   - A share of the creator's future sales
   - _A crypto tip is a small payment sent directly to a creator to say thanks or support their work._
2. Where is the safest place to find a creator's crypto tip address?
   - ✅ On the creator's own official page or profile
   - In a reply under their post
   - In a DM from a fan account
   - On a random search result
   - _Addresses posted in replies, comments or DMs can come from impersonators. Use the address on the creator's own official page or profile._
3. Why check the network fee before sending a very small crypto tip?
   - The fee changes the creator's address
   - Fees are refunded for tips
   - Tips never have fees
   - ✅ The fee can be a large part of the total for a very small tip
   - _For a very small tip, the network fee can be a large part of the total, so check it before sending._

**FAQ**
- (crypto tipping, tip a creator) A crypto tip is a small payment sent directly to a creator, such as an artist, writer or streamer, to say thanks or support their work.
- (tip address, creator tip address) Find a creator's tip address on their own official page or profile, not in replies, comments or DMs, and check the network before sending.
- (tip fee, small tip fee) For a very small crypto tip, the network fee can be a large part of the total. A confirmed tip usually can't be reversed.

_Keywords: crypto tipping, tip a creator, tipping creators, creator tips, tip button, tip jar, support a creator, small crypto payment, tip address, fake tip page_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · TIPPING CREATORS

Someone in the replies under a creator's post shares a "tip address" for that creator. What should you do?

A. Send a tip to that address
B. Ask the replier for the creator's seed phrase
C. Use the tip address on the creator's own official page or profile
D. Send a large tip to test it

Correct answer: C
Explanation: Replies can come from impersonators. Use the tip address on the creator's own official page or profile.
```

---

## L152: 🔧 Exchange and network maintenance: when deposits, withdrawals or trading pause, and fake maintenance notices

Exchanges and blockchain networks sometimes pause some services for maintenance, such as an upgrade or a fix. During maintenance, deposits, withdrawals or trading for certain coins or networks may be paused for a while.

What can happen during maintenance:
• A deposit you send may be delayed until the service is back, or an exchange may ask you not to deposit during that time.
• A withdrawal may wait until maintenance ends.
• Trading in some markets may pause.
• The app or website may be slow or unavailable.

How to handle it:
• Before depositing or withdrawing, check the exchange's official status page or announcements, reached from the official app or a bookmark.
• Read which coins, networks and services are affected, and the expected time.
• If a deposit is delayed, check its status on a block explorer and in your exchange account. Don't send it again. (Lesson 77 covers reading a transaction on a block explorer.)
• Plan ahead if you might need to move funds at a certain time.

Fake maintenance notices:
• Scammers send emails, texts or DMs that claim an exchange is "under maintenance" and link to a look-alike login page.
• Some claim you must move funds to a "temporary safe wallet." No real exchange asks you to send crypto to a wallet to protect it.
• Don't use links in unexpected messages. Open the official app or site yourself.

Warning signs:
• A maintenance message with a link to log in, or asking for your password, codes or seed phrase.
• A request to move funds to a new address during "maintenance."
• Urgent countdowns or threats that your funds will be lost.

Maintenance pauses are usually temporary. Check the official status yourself, and treat unexpected maintenance messages with care.

**Try this:** Find the official status or announcements page of an exchange by opening its official website yourself. Write down where it is and what information it shows about maintenance. Don't log in through any link from an email or message.

**Quiz**
1. What can happen during exchange maintenance?
   - Your seed phrase changes
   - All balances are deleted
   - ✅ Deposits, withdrawals or trading for certain coins or networks may be paused for a while
   - Prices are frozen forever
   - _During maintenance, deposits, withdrawals or trading for certain coins or networks may be paused for a while._
2. Where should you check whether an exchange is doing maintenance?
   - A link in an unexpected email
   - A DM from someone claiming to be support
   - A comment under a social media post
   - ✅ The exchange's official status page or announcements, reached from the official app or a bookmark
   - _Check the exchange's official status page or announcements, reached from the official app or a bookmark, not links in messages._
3. An email says your exchange is under maintenance and you must move funds to a "temporary safe wallet." What should you think?
   - It is normal, so send the funds
   - ✅ It is a warning sign of a scam; no real exchange asks you to send crypto to a wallet to protect it
   - It is safe if the email has a logo
   - You should reply with your seed phrase
   - _No real exchange asks you to send crypto to a wallet to protect it. Treat such messages as scam warning signs and check the official app or site yourself._

**FAQ**
- (exchange maintenance, scheduled maintenance) During maintenance, an exchange or network may pause deposits, withdrawals or trading for certain coins or networks for a while.
- (maintenance status, status page) Check an exchange's official status page or announcements, reached from the official app or a bookmark, before depositing or withdrawing.
- (fake maintenance notice, maintenance scam) Fake maintenance messages can link to look-alike login pages or ask you to move funds to a "temporary" wallet. Open the official app or site yourself.

_Keywords: exchange maintenance, network maintenance, scheduled maintenance, deposits paused, withdrawals paused, maintenance notice, service status, status page, fake maintenance email, upgrade pause_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · MAINTENANCE NOTICES

A text says your exchange is under maintenance and links to a page to "secure" your account. What should you do?

A. Tap the link and log in
B. Reply with your password
C. Forward the text to friends
D. Don't use the link; open the official app or site yourself to check

Correct answer: D
Explanation: Unexpected maintenance messages can lead to look-alike login pages. Open the official app or site yourself to check.
```

---

## L153: 🎉 Exchange sign-up bonuses: welcome offers, the conditions attached, and fake bonus offers

Some crypto exchanges offer a sign-up bonus or welcome bonus to new users. It might be a small amount of crypto, a fee discount, or a reward after certain steps.

Common conditions:
• You may need to create an account and verify your identity.
• You may need to deposit a minimum amount, or trade a minimum amount, within a set time.
• The bonus may be paid in a specific token, or as a voucher that can only be used in certain ways.
• The bonus may expire, or may only be withdrawable after conditions are met.
• Offers may be limited to certain countries or new users only.

What to check before counting on a bonus:
• Read the full terms on the exchange's official website or app.
• Work out what you would have to deposit or trade to qualify, and what that could cost in fees or price changes.
• Don't deposit or trade more than you planned just to unlock a bonus.
• Remember that a bonus paid in a token can change in value.

Referral links:
• Some bonuses are tied to referral links. A referral link doesn't make an offer better or safer by itself.
• Check that any link leads to the exchange's real website.

Warning signs:
• A "bonus" that asks you to pay a fee or deposit first to unlock it.
• A bonus offer in a DM, or on a look-alike site that asks you to log in.
• Promises of large guaranteed rewards just for signing up.

A sign-up bonus is a promotion with conditions. Read the terms, count the costs, and never pay a fee to unlock a bonus.

**Try this:** Find a sign-up bonus page by opening an exchange's official website yourself. Read the terms and write down three conditions, such as verification, a minimum deposit or trade, a time limit, or withdrawal limits. Don't sign up just for the bonus.

**Quiz**
1. What is an exchange sign-up bonus?
   - ✅ A promotion for new users, often with conditions such as verification, deposits or trading
   - A guaranteed income for new users
   - A refund of all trading losses
   - A free hardware wallet
   - _A sign-up bonus is a promotion for new users, often with conditions such as identity verification, minimum deposits or trading, and time limits._
2. A welcome bonus requires you to trade a minimum amount within a set time. What should you keep in mind?
   - Trade as much as possible to get every bonus
   - ✅ Work out what qualifying could cost in fees or price changes, and don't trade more than you planned just to unlock it
   - The bonus is guaranteed profit
   - Bonuses never have conditions
   - _Qualifying for a bonus can cost fees, and prices can change. Don't deposit or trade more than you planned just to unlock a bonus._
3. A "sign-up bonus" offer asks you to pay a fee first to unlock it. What should you think?
   - It is normal for all bonuses
   - It is safe if the offer has a countdown
   - ✅ It is a warning sign; don't pay a fee to unlock a bonus
   - Pay the fee with crypto for a bigger bonus
   - _A bonus that asks you to pay a fee or deposit first to unlock it is a warning sign. Check offers only on the exchange's official website or app._

**FAQ**
- (sign-up bonus, welcome bonus) An exchange sign-up bonus is a promotion for new users, often with conditions such as identity verification, minimum deposits or trading, and time limits.
- (bonus conditions, bonus terms) Read the full bonus terms on the exchange's official website or app, and work out what qualifying could cost before counting on a bonus.
- (fake bonus, bonus fee) A bonus that asks you to pay a fee or deposit first to unlock it is a warning sign. Never pay a fee to unlock a bonus.

_Keywords: sign-up bonus, welcome bonus, exchange bonus, deposit bonus, bonus conditions, bonus terms, trading volume requirement, referral bonus, bonus expiry, fake bonus_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · SIGN-UP BONUSES

An exchange advertises a welcome bonus for new users. What should you do before counting on it?

A. Read the full terms on the official website or app and check the conditions
B. Deposit as much as possible right away
C. Share the offer with your seed phrase
D. Pay the unlock fee if asked

Correct answer: A
Explanation: Sign-up bonuses often have conditions. Read the full terms on the official website or app, and don't pay a fee to unlock a bonus.
```

---

## L154: 🍕 Splitting a bill or shared cost with crypto: paying friends back, checking payments and keeping it simple

Friends sometimes split a bill, a gift or a shared cost, and one person may want to pay their share back in crypto. It can work, but it helps to agree on the details first and check that the payment really arrived.

Before paying someone back:
• Agree on the amount, and whether it is fixed in crypto or in regular money, like Canadian dollars. Crypto prices can change.
• Agree on which coin or token and which network.
• Get the receiving address from your friend directly, and read the full address. (Lesson 48 covers clipboard hijackers, and Lesson 47 covers address poisoning.)
• Check whether a memo or tag is needed.

When you receive a payment:
• Check it yourself in your wallet or on a block explorer. Don't rely only on a screenshot, which can be edited.
• Check the amount, the token and that it arrived at your address.
• If someone sends an unknown token as "payment," check its contract address before treating it as valuable. (Lesson 43 covers spam tokens.)

On exchanges:
• If both people use the same exchange, a transfer between accounts may not appear on a blockchain. Check the exchange's own history. (Lesson 140 covers internal exchange transfers.)

Records and privacy:
• A note of who paid what and when can prevent confusion later.
• Remember that payments on a public blockchain can be viewed by anyone who knows the address.

Warning signs:
• A friend suddenly sends a "new address" by message. Confirm with them through another channel, in case their account was hacked.
• Someone asks for your seed phrase to "help" settle up.

Splitting costs with crypto is easier when everyone agrees on the amount, coin, network and address, and checks the payment for themselves.

**Try this:** Imagine three friends split a shared cost and one pays the others back in crypto. Write a short checklist for paying back: the amount, whether it is fixed in crypto or regular money, the coin and network, how to get the address, and how the receiver will check the payment arrived.

**Quiz**
1. Before paying a friend back in crypto for a shared cost, what helps avoid confusion?
   - Sending any token to any address
   - Asking for your friend's seed phrase
   - Posting the payment publicly
   - ✅ Agreeing on the amount, the coin or token, the network and the receiving address
   - _Agree on the amount, the coin or token, the network and the receiving address before paying someone back._
2. A friend says they paid you back in crypto and sends a screenshot. What should you do?
   - Trust the screenshot
   - Ask them to send it again
   - ✅ Check it yourself in your wallet or on a block explorer
   - Share your seed phrase to confirm
   - _Screenshots can be edited. Check payments yourself in your wallet or on a block explorer._
3. A friend suddenly messages you a "new address" for paying them back. What should you do?
   - ✅ Confirm with your friend through another channel, in case their account was hacked
   - Send to the new address right away
   - Send to both the old and new addresses
   - Ignore your friend forever
   - _A sudden new address could come from a hacked account. Confirm with your friend through another channel before sending._

**FAQ**
- (split a bill, splitting costs) When splitting a cost with crypto, agree on the amount, whether it is fixed in crypto or regular money, the coin or token, the network and the receiving address.
- (check payment, payment received) Check a payment yourself in your wallet or on a block explorer. Don't rely only on a screenshot, which can be edited.
- (new address message, friend new address) If a friend suddenly sends a new address, confirm with them through another channel, in case their account was hacked.

_Keywords: split a bill, splitting costs, shared cost, pay a friend back, crypto payment between friends, group payment, settle up, request payment, payment received, check payment_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · SPLITTING COSTS

A friend says they paid you back in crypto and sends only a screenshot. What is the careful step?

A. Accept the screenshot as proof
B. Check the payment yourself in your wallet or on a block explorer
C. Ask for their seed phrase
D. Post the screenshot publicly

Correct answer: B
Explanation: Screenshots can be edited. Check payments yourself in your wallet or on a block explorer.
```


# Costco Cat Crypto Class: next wave L75-L84 (DRAFT)

Written Dec 16 2026. Not yet merged into `lessons.json` (left untouched on purpose). Same schema as `lessons.json` lessons: n, title, keywords, body, try, quiz (3), faq (3), added.
General crypto safety only: no Red Flags, no coin called a scam, no contract addresses, no stats. Correct answers are shuffled across A-D.

To merge later: append the objects in `lessons_L75_L84.json` to `lessons.json` -> lessons, and add 75-84 to meta.order where wanted.

---

## L75: 🔑 The extra passphrase: a "25th word" on top of your seed phrase

Some wallets let you add an extra secret on top of your seed phrase: a passphrase, sometimes called a "25th word". It's a word or phrase you choose yourself.

How it works:
• Your seed phrase alone opens one wallet.
• The same seed phrase PLUS your passphrase opens a different, hidden wallet.
• A different passphrase opens a different hidden wallet again.

Why people use it: if someone finds your written seed phrase, they still can't open the hidden wallet without the passphrase.

The big risks:
• Forget the passphrase, and the hidden wallet is gone. Nobody can reset it or recover it for you.
• Enter a slightly different passphrase, even one wrong letter or capital, and you get a new, empty wallet. It can look like your money vanished. It hasn't: you just opened a different wallet.
• Anyone who asks you to add, change or tell them a passphrase is not helping you. No support team ever needs it.

Safer habits:
• Only use a passphrase if you understand it and can keep it safe.
• Store the passphrase separately from the seed phrase, offline, and never in a photo, note, email or cloud.
• Test it with a small amount first. Close the wallet, open it again with the seed phrase and passphrase, and check that your funds are there.
• If you use a hardware wallet, read the maker's own instructions for how passphrases work on your device.
• Include a note in your inheritance plan that a passphrase exists and where it's kept, without writing the passphrase itself there.

A passphrase adds a layer of protection. It also adds a way to lock yourself out. Know both before you turn it on.

**Try this:** Check your wallet's settings or help pages, opened from the official site, to see whether it offers a passphrase. If you don't use one, you don't need to turn one on.

**Quiz**
1. What does a passphrase ("25th word") do?
   - It changes your seed phrase words
   - ✅ It works with your seed phrase to open a different, hidden wallet
   - It replaces your seed phrase
   - It is a password for an exchange account
   - _The seed phrase alone opens one wallet. The seed phrase plus a passphrase opens a separate hidden wallet._
2. You open your wallet with your seed phrase and a passphrase that has one wrong letter. What happens?
   - The wallet shows an error and locks
   - ✅ You see a new, empty wallet, because a different passphrase opens a different wallet
   - Your funds are deleted
   - Support can fix it
   - _Each passphrase opens its own wallet. A typo opens a different, empty one. Your funds are still in the wallet for the correct passphrase._
3. Where should a passphrase be stored?
   - In the same envelope as the seed phrase
   - In a photo on your phone
   - ✅ Offline, separately from the seed phrase
   - In a cloud note
   - _Keeping the passphrase apart from the seed phrase means finding one doesn't give away the other. Keep both offline._

**FAQ**
- (passphrase, 25th word) A passphrase is an extra secret you choose that works with your seed phrase to open a separate, hidden wallet. It's optional, and it adds protection and a risk of locking yourself out.
- (empty wallet, forgot passphrase) If you enter a different or mistyped passphrase, you open a different wallet, which can look empty. If you forget the passphrase, nobody can recover that hidden wallet, so store it carefully offline.
- (passphrase storage, hidden wallet) Keep the passphrase offline and separate from the seed phrase, never in a photo, note, email or cloud. Test it with a small amount before relying on it.

_Keywords: passphrase, 25th word, extra word, hidden wallet, optional passphrase, seed phrase passphrase, empty wallet, forgot passphrase_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · PASSPHRASE

You add an optional passphrase to your seed phrase. What does it do?

A. Deletes your old wallet
B. Lets support recover your wallet
C. Changes your public address into a password
D. Opens a different, hidden wallet

Correct answer: D
Explanation: A passphrase works together with the seed phrase to open a separate hidden wallet. Forget it, and nobody can recover that wallet.
```

---

## L76: 📒 Market orders, limit orders and the order book

On many exchanges, buyers and sellers trade with each other through an order book. Knowing the two basic order types helps you understand what price you'll actually get.

The order book is a live list of orders waiting to be filled:
• Bids: buy orders, with the price each buyer is willing to pay.
• Asks: sell orders, with the price each seller is willing to accept.
• The gap between the highest bid and the lowest ask is called the spread.

Two common order types:
• Market order: buys or sells right away, at the best prices currently available. It's fast, but in a thin order book your order can fill at worse and worse prices as it uses up the available orders. That is called slippage.
• Limit order: you set the price. A buy limit only fills at your price or lower, and a sell limit only fills at your price or higher. It may fill partly, or not at all, if the market never reaches your price.

Things to watch:
• Check the order book before a big market order. Few orders near the current price means a bigger price move.
• Read the order screen before you confirm: order type, amount, price, and any fees.
• An open limit order can lock up the funds it needs until it fills or you cancel it.
• Order types don't remove risk. A limit order protects your price, not your decision.

Knowing how your order fills helps you avoid surprises. NFA, DYOR.

**Try this:** On an exchange you use, open a trading pair and find the order book. Find the highest bid, the lowest ask, and the order type selector (market or limit). Don't place an order; just look.

**Quiz**
1. What is a market order?
   - An order that waits for your chosen price
   - An order that never fills
   - A type of wallet
   - ✅ An order that buys or sells right away at the best available prices
   - _A market order fills right away at the best prices available, which can be worse than expected in a thin order book._
2. You place a buy limit order at a price below the current price. What is true?
   - It always fills instantly
   - ✅ It fills only if the price falls to your limit or lower, and it may never fill
   - It fills at any price
   - It cancels the order book
   - _A buy limit fills only at your price or lower. If the market never gets there, it stays open._
3. What is the spread?
   - The exchange's withdrawal fee
   - The total number of orders
   - ✅ The gap between the highest bid and the lowest ask
   - The daily price range
   - _The spread is the gap between the best buy price (highest bid) and the best sell price (lowest ask)._

**FAQ**
- (limit order, limit) A limit order lets you set your price. A buy limit fills at your price or lower, a sell limit at your price or higher. It may fill partly or not at all.
- (market order, order type) A market order buys or sells right away at the best available prices. In a thin order book it can fill at worse prices than you expected.
- (order book, spread, bids, asks) An order book lists waiting buy orders (bids) and sell orders (asks). The gap between the highest bid and the lowest ask is the spread.

_Keywords: limit order, market order, order book, bids, asks, spread, maker, taker, fill, order type_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · LIMIT ORDERS

You place a sell limit order above the current price. What happens if the price never reaches your limit?

A. It sells at the current price anyway
B. The order can stay open and unfilled until you cancel it
C. It turns into a market order
D. The exchange refunds a fee

Correct answer: B
Explanation: A sell limit fills only at your price or higher. If the market never gets there, it stays open until it fills or you cancel it.
```

---

## L77: 🧾 Reading a transaction on a block explorer, step by step

A block explorer is a public website that shows what's recorded on a blockchain. When someone says "check the transaction", this is where you look. Here's how to read one, step by step.

1. Find the transaction ID. On Solana it's called the signature. Your wallet's activity list usually has a link to view it on an explorer.
2. Open the explorer yourself. Type its address or use a bookmark you made. A real explorer only shows information. It never asks for your seed phrase.
3. Check the result. Look for Success or Failed. A failed transaction didn't go through, though it may still have cost a small fee.
4. Check the time and the fee. Make sure the time matches when you sent or received it.
5. Look at the balance changes. This is the most useful part. It shows which wallets and token accounts went up or down, and by how much. Did the token and amount you expected actually arrive?
6. Check the addresses. Compare the sending and receiving addresses with the ones you meant to use, start to finish.
7. Look at the programs or instructions if you're curious. They show what the transaction did, like a transfer or a swap.

Why it helps:
• You can confirm a payment really arrived, instead of trusting a screenshot.
• You can see exactly what left your wallet after a swap or a signature.
• You can share a transaction ID with others, because it's public. Never share your seed phrase.

The blockchain is the record. The explorer is how you read it.

**Try this:** Open a block explorer you reach yourself, paste your public wallet address (never your seed phrase), and open one of your past transactions. Find the result, the fee and the balance changes.

**Quiz**
1. Which part of a transaction page best shows what actually moved?
   - The page colour
   - The explorer logo
   - The ads on the page
   - ✅ The balance changes
   - _The balance changes show which wallets and token accounts went up or down, and by how much._
2. An explorer page asks you to enter your seed phrase to view a transaction. What do you do?
   - Enter it, it's the explorer
   - Enter only half of it
   - ✅ Leave: a real explorer only shows information and never needs your seed phrase
   - Send the page to a friend
   - _Explorers are read-only. They never need a seed phrase, so a page asking for one is fake._
3. A transaction shows the result "Failed". What does that mean?
   - It went through twice
   - It is still waiting forever
   - ✅ It didn't go through, though it may still have cost a small fee
   - The wallet was deleted
   - _A failed transaction didn't complete. The fee can still be charged._

**FAQ**
- (block explorer, explorer, tx hash, signature) A block explorer is a public, read-only website that shows blockchain records. Look up a transaction by its ID (on Solana, its signature) on an explorer you opened yourself.
- (balance change, verify transaction) On the transaction page, the balance changes show which wallets and token accounts went up or down. Use them to confirm the token and amount you expected actually moved.
- (failed, success) The result shows whether a transaction succeeded or failed. A failed transaction didn't go through, but it may still have cost a small fee.

_Keywords: block explorer, transaction, tx hash, signature, success, failed, balance change, token balance changes, verify transaction, solscan_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · BLOCK EXPLORER

Someone sends you a screenshot saying they paid you in crypto. What's a better way to check?

A. Trust the screenshot
B. Ask them to send it again
C. Post the screenshot in a group
D. Look up the transaction on a block explorer and check the balance changes

Correct answer: D
Explanation: Screenshots can be faked. A block explorer shows the public record, including whether the funds actually arrived.
```

---

## L78: 🔓 Token unlocks and vesting: supply that arrives later

Some tokens aren't all available to trade on day one. Part of the supply can be held back for the team, early investors, advisors or a treasury, and released later on a schedule. When those tokens become free to sell, it's called an unlock.

Words you'll see:
• Vesting: tokens released gradually over time, for example monthly over a few years.
• Cliff: a waiting period before any of those tokens unlock. After a cliff, a large chunk can unlock all at once.
• Circulating supply: tokens available now. Total supply: all tokens, including ones not released yet.

Why it matters:
• An unlock adds tokens that can be sold. More supply for sale can put pressure on the price, though it doesn't guarantee a drop.
• A big gap between circulating and total supply means a lot of tokens may still be coming.
• Unlock dates are often published, so anyone can look ahead.

How to check:
• Look for the project's tokenomics or unlock schedule on its official site or documentation.
• Check how much unlocks, when, and who receives it (team, investors, community).
• Compare circulating supply with total supply.
• Treat "unlock" hype posts carefully, and check the schedule yourself.

This is general education about how supply works, not a prediction about any token. NFA, DYOR.

**Try this:** Pick a token listed on a big exchange and look for its tokenomics or unlock schedule on the project's official site. Note the next unlock date, how much unlocks, and who receives it.

**Quiz**
1. What is a token unlock?
   - ✅ When tokens held back for the team or investors become free to sell
   - Unlocking your wallet with a password
   - A failed transaction
   - Removing a freeze authority
   - _An unlock is when previously locked tokens are released on schedule and can be sold._
2. What is a cliff in a vesting schedule?
   - A sudden price crash
   - ✅ A waiting period before any of the locked tokens unlock
   - A type of chart
   - The exchange fee
   - _A cliff is a waiting period. When it ends, a large chunk can unlock at once._
3. A token has a circulating supply much smaller than its total supply. What does that suggest?
   - All tokens are already trading
   - The token is risk-free
   - The price must go up
   - ✅ A lot of supply may still be released later
   - _A big gap means many tokens aren't circulating yet and may be released later through unlocks or emissions._

**FAQ**
- (token unlock, unlock, vesting) A token unlock is when tokens held back for the team, investors or treasury are released on a schedule and can be sold. Vesting means they're released gradually over time.
- (cliff) A cliff is a waiting period before locked tokens start to unlock. When it ends, a large amount can unlock at once.
- (circulating supply, total supply) Circulating supply is what's available now. Total supply includes tokens not released yet. A big gap means more supply may arrive later.

_Keywords: token unlock, unlock, vesting, cliff, circulating supply, total supply, emissions, team tokens, investor tokens, supply schedule_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · TOKEN UNLOCKS

A project says a large share of its tokens unlock for early investors next month. Why is that worth knowing?

A. Unlocks always make the price go up
B. More tokens become free to sell, which can add selling pressure
C. The tokens disappear at unlock
D. It means the token is audited

Correct answer: B
Explanation: An unlock releases tokens that can be sold. More supply for sale can add selling pressure, though it doesn't guarantee a price drop.
```

---

## L79: 🏦 Lending and borrowing crypto: collateral, interest and liquidation

Some platforms let people lend crypto to earn interest, or borrow crypto by locking up other crypto as collateral. It can sound simple. There are real risks on both sides.

How it usually works:
• Lenders deposit crypto into a platform or lending app, and borrowers pay interest.
• Borrowers lock up collateral worth more than the loan.
• If the collateral's value falls too far, the platform can sell it to repay the loan. That's a liquidation.

Risks for lenders:
• The platform or app can be hacked, freeze withdrawals, or fail. Funds lent out are not the same as funds in your own wallet.
• "High yield" offers can hide high risk. No return is guaranteed.

Risks for borrowers:
• A sudden price drop can liquidate your collateral, and you can lose it.
• Interest and fees add up.
• Borrowing to buy more crypto makes losses bigger.

Safer habits:
• Understand who holds your funds and what happens if they can't pay it back.
• Only lend or borrow amounts you can afford to lose.
• Keep an eye on collateral levels if you borrow, and know the liquidation point.
• Be wary of anyone promising steady high returns for "just depositing".

If you don't understand where the yield comes from, that's a reason to pause. NFA, DYOR.

**Try this:** If you use or are curious about a lending platform, find its official help pages and read what happens to lenders if borrowers don't repay, and what happens to borrowers if collateral falls.

**Quiz**
1. In crypto borrowing, what is collateral?
   - A fee paid to support
   - A type of wallet
   - A reward token
   - ✅ Crypto locked up to back a loan
   - _Collateral is crypto the borrower locks up. If its value falls too far, it can be sold to repay the loan._
2. What can happen if a borrower's collateral value falls too far?
   - The loan disappears
   - ✅ The collateral can be liquidated (sold) to repay the loan
   - The interest becomes zero
   - Nothing
   - _When collateral drops below the required level, it can be liquidated to repay the loan._
3. Which is a risk for someone who lends crypto on a platform?
   - Lending guarantees a return
   - Lent funds stay in your own wallet
   - Interest is always paid
   - ✅ The platform can be hacked, freeze withdrawals or fail
   - _Funds lent to a platform depend on that platform. It can be hacked, freeze withdrawals or fail, and returns aren't guaranteed._

**FAQ**
- (lending, lend) Lending means depositing crypto so others can borrow it, usually for interest. The platform or app holds those funds, so it carries platform risk, and returns aren't guaranteed.
- (borrowing, collateral, loan) Borrowing usually means locking up collateral worth more than the loan. If the collateral's value falls too far, it can be liquidated to repay the loan.
- (liquidation, collateral falls) Liquidation is when a platform sells a borrower's collateral to repay the loan after its value falls too far. Borrowers can lose their collateral.

_Keywords: lending, borrowing, lend, borrow, collateral, liquidation, loan, interest, platform risk, defi lending_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · LENDING & BORROWING

You borrow crypto and lock up other crypto as collateral. The collateral's price suddenly drops a lot. What can happen?

A. Your collateral can be liquidated (sold) to repay the loan
B. Nothing, loans are risk-free
C. The lender pays you
D. Your loan gets bigger automatically as a reward

Correct answer: A
Explanation: If collateral falls too far, the platform can liquidate it to repay the loan, and the borrower can lose it.
```

---

## L80: 🏊 Adding liquidity to a pool: LP tokens, fees and impermanent loss

Lesson 11 explained what liquidity is. This lesson is about what happens when YOU add it.

On many decentralized exchanges (DEXs), anyone can deposit tokens into a liquidity pool. The pool is used by traders who swap one token for the other. In return, liquidity providers usually earn a share of the trading fees.

How it usually works:
• You deposit two tokens into a pool, often in matching values.
• You receive LP tokens, which represent your share of the pool.
• You get those tokens back, plus or minus changes, when you withdraw by returning the LP tokens.

Impermanent loss:
• As traders swap, the mix of tokens in your share changes.
• If the two tokens' prices move apart, your share can be worth less than if you had simply held the two tokens.
• Fees can make up for some of it, but not always. The "loss" becomes real when you withdraw.

Other risks:
• One of the tokens can fall sharply or go to zero.
• A pool or app can have bugs, or be a fake copy.
• Some pools are very new or very thin, with bigger price swings.

Safer habits:
• Understand how the pool works before depositing.
• Start small, and use apps reached from official links.
• Compare what you have now with what you would have if you had just held.
• Keep your LP tokens safe. Whoever holds them can usually withdraw your share.

Earning fees sounds passive. It's still a position with risk. NFA, DYOR.

**Try this:** Look at a liquidity pool on a DEX you know, reached from its official link. Find the pool's fee, the two tokens, and whether the page explains impermanent loss. Don't deposit anything.

**Quiz**
1. What are LP tokens?
   - A reward for logging in
   - A stablecoin
   - ✅ Tokens that represent your share of a liquidity pool
   - An exchange password
   - _LP tokens represent your share of a pool. You return them to withdraw your share._
2. What is impermanent loss?
   - A fee charged by your wallet
   - A failed transaction
   - ✅ When your share of a pool ends up worth less than simply holding the two tokens
   - Losing your password
   - _When the two tokens' prices move apart, a liquidity provider's share can be worth less than just holding both tokens._
3. Why should you keep your LP tokens safe?
   - ✅ Whoever holds them can usually withdraw your share of the pool
   - They are only pictures
   - They expire daily
   - They are worth nothing
   - _LP tokens represent your share, so whoever controls them can usually withdraw it._

**FAQ**
- (liquidity provider, provide liquidity, lp) A liquidity provider deposits tokens into a pool that traders swap against, and usually earns a share of trading fees. You receive LP tokens that represent your share.
- (impermanent loss) Impermanent loss is when your share of a pool ends up worth less than if you had simply held the two tokens, because their prices moved apart. Fees can offset some of it, but not always.
- (lp token, withdraw liquidity) LP tokens represent your share of a pool. You return them to withdraw. Keep them safe, because whoever holds them can usually withdraw your share.

_Keywords: liquidity provider, provide liquidity, lp, lp token, impermanent loss, pool fees, liquidity pool, withdraw liquidity, farming_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · LIQUIDITY PROVIDING

You add two tokens to a liquidity pool. Their prices then move far apart. What can happen to your share?

A. It can be worth less than if you had simply held the two tokens
B. It is always worth more than holding
C. It is protected from any loss
D. It turns into a stablecoin

Correct answer: A
Explanation: This is impermanent loss: when the tokens' prices move apart, a pool share can be worth less than simply holding both tokens. Fees may offset some of it.
```

---

## L81: 🖼️ NFT offers and listings: fake bids, look-alike collections and sneaky signatures

NFTs can be bought and sold on marketplaces, and scammers use offers and listings to trick owners.

Common tricks:
• Fake offers. You get an offer on your NFT that looks big. When you go to accept it, you're asked to sign something that isn't a sale, and your NFT or other items leave your wallet.
• Look-alike collections. A copycat collection uses the same name and art as a real one. A cheap "floor price" on the copy can make a real NFT look like a bargain, or trick buyers.
• Fake marketplace sites and emails. A message says "your NFT sold" or "claim your offer" and links to a fake site that asks you to connect and sign.
• Offers in worthless tokens. An offer can be made in a token with little or no value, so a "high" offer isn't worth much.

How to stay safe:
• Handle offers and listings only inside the marketplace, reached from its official link or your own bookmark.
• Before you sign, read your wallet's preview. If it shows NFTs or tokens leaving that you didn't mean to send, reject.
• Check the collection's verified status and details on the marketplace, and compare with the project's official links.
• Check which token an offer is paid in, and what it's worth.
• Be careful with messages about offers or sales. Go to the marketplace yourself instead of clicking the link.
• Use a separate wallet for NFTs you trade often, so a mistake doesn't reach everything you own.

A real sale pays you. If accepting an offer would send your NFT away for nothing, reject it.

**Try this:** If you own an NFT, open the marketplace from your own bookmark and look at any offers on it. Check the offer amount, the token it's paid in, and the collection details.

**Quiz**
1. You get a big offer on your NFT. When you accept, your wallet asks you to sign something that shows your NFT leaving for nothing. What do you do?
   - Sign, offers are always safe
   - Sign with your main wallet
   - ✅ Reject it
   - Share your seed phrase
   - _A real sale pays you. If the preview shows your NFT leaving for nothing, reject the signature._
2. Why can a look-alike NFT collection be a problem?
   - ✅ It copies the name and art of a real collection, which can confuse buyers and sellers
   - It uses more storage
   - It makes NFTs free
   - It lowers network fees
   - _Copycat collections use the same name and art, so people can mistake them for the real collection._
3. An offer on your NFT is paid in a token with almost no value. What should you check?
   - ✅ Which token the offer is paid in and what it's worth
   - Only the number in the offer
   - The colour of the NFT
   - Nothing
   - _A high-looking offer in a worthless token isn't worth much. Check the token and its value._

**FAQ**
- (nft offer, fake offer, nft bid) Some fake NFT offers lead you to sign something that isn't a sale, so your NFT can leave for nothing. Read the wallet preview before signing, and handle offers only inside the official marketplace.
- (look-alike collection, nft collection) Copycat collections use the same name and art as real ones. Check the collection details and verified status on the marketplace, and compare with the project's official links.
- (nft, marketplace, listing) Manage NFT listings and offers only inside the marketplace, reached from its official link or your bookmark. Don't click links in messages about sales or offers.

_Keywords: nft, nft offer, nft bid, fake offer, listing, marketplace, nft collection, look-alike collection, sell nft, nft signature_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · NFT OFFERS

An email says "Your NFT sold, click to claim your payment" and links to a site asking you to connect your wallet. What should you do?

A. Don't click: go to the marketplace yourself from your own bookmark to check
B. Click and connect right away
C. Connect with your main wallet
D. Forward it to friends

Correct answer: A
Explanation: Messages about NFT sales can link to fake sites. Go to the marketplace yourself from your own bookmark and check there.
```

---

## L82: 🏛️ When an exchange holds your crypto: custody risk and withdrawal freezes

When you keep crypto on an exchange, the exchange holds it for you. That's convenient, but it means you're trusting the company to keep it safe and let you withdraw when you want.

What can go wrong:
• The exchange can pause or freeze withdrawals, sometimes suddenly.
• It can be hacked, or run into money trouble.
• If it fails, customers may have to wait a long time, and may not get everything back.

Signs worth noticing:
• Withdrawals delayed or paused without a clear explanation.
• Sudden changes to terms, fees or withdrawal limits.
• News or official notices about hacks, investigations or money problems.

Ways to manage the risk:
• Think about what you keep on an exchange and what you hold in your own wallet. Crypto in your own wallet is controlled by your own keys, but you're also responsible for keeping them safe.
• If you move funds to your own wallet, practise with a small test first, and check the address carefully.
• Turn on strong account security, like an authenticator app and a withdrawal allowlist.
• Keep records of your balances and deposits.
• Some exchanges publish "proof of reserves" reports. They can show assets at a point in time, but they don't show everything, like all debts, and they're not a guarantee.

Convenience and control are a trade-off. Know which one you're choosing. NFA, DYOR.

**Try this:** Look at where your crypto sits today: on exchanges, or in wallets you control. Decide, for yourself, whether that split matches how much you want to rely on a company.

**Quiz**
1. When crypto is kept on an exchange, who holds it?
   - ✅ The exchange holds it for you
   - You, with your own keys
   - Nobody
   - A hardware wallet maker
   - _On an exchange, the company holds the crypto for you. You're trusting it to keep it safe and allow withdrawals._
2. Which is a warning sign worth noticing at an exchange?
   - A new logo
   - A normal price chart
   - ✅ Withdrawals delayed or paused without a clear explanation
   - A routine app update
   - _Unexplained withdrawal delays or pauses can be a sign of trouble._
3. What does a proof of reserves report show?
   - A guarantee the exchange can never fail
   - ✅ Assets at a point in time, but not everything, such as all debts
   - Your seed phrase
   - Future prices
   - _Proof of reserves can show assets at a point in time. It doesn't show everything and isn't a guarantee._

**FAQ**
- (custody, custodial, exchange holds) On an exchange, the company holds your crypto for you. It's convenient, but you're trusting the exchange to keep it safe and let you withdraw.
- (withdrawal freeze, withdrawals paused, exchange failure) Exchanges can pause withdrawals, be hacked or fail. If one fails, customers may wait a long time and may not get everything back.
- (proof of reserves) Proof of reserves reports can show an exchange's assets at a point in time. They don't show everything, like all debts, and aren't a guarantee.

_Keywords: custody, custodial, not your keys, exchange failure, withdrawal freeze, withdrawals paused, proof of reserves, self-custody, exchange risk, insolvency_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · EXCHANGE CUSTODY

Why is keeping all your crypto on an exchange different from holding it in your own wallet?

A. There is no difference
B. Exchanges can never pause withdrawals
C. On an exchange, the company holds it, so you depend on it staying safe and allowing withdrawals
D. Your own wallet is held by the exchange

Correct answer: C
Explanation: On an exchange, the company holds your crypto. You depend on it to keep it safe and let you withdraw, and exchanges can pause withdrawals or fail.
```

---

## L83: 🎟️ Presales, whitelist spots and "allocations": paying early for tokens that don't exist yet

A presale is when a project sells or promises tokens before they launch or trade. Some are real. Many are set up to take people's money.

Common tricks:
• "Send SOL to this address to join the presale." You send funds to a wallet, and nothing ever comes back.
• Fake whitelist or allocation spots. "You're guaranteed an allocation" if you pay a fee, connect your wallet, or sign something.
• Countdown pressure. "Presale closes in 10 minutes."
• Impersonation. Scammers copy a real project's name and announce a presale the real project never planned.
• Fake presale websites that ask you to connect your wallet and sign, which can drain it.

Warning signs:
• You're asked to send crypto directly to a wallet address to take part.
• The announcement comes from a DM, a reply or an ad, not the project's official channels.
• Guaranteed profits, or "early buyers always win".
• Pressure to act fast, or to keep it quiet.
• No clear information about the team, the token or how and when tokens would be delivered.

How to stay safe:
• Check any presale on the project's official website and accounts, which you find yourself.
• Never send crypto to a wallet address to "join" something from a DM or ad.
• Don't connect your wallet or sign anything on a presale page you haven't verified.
• Remember: paying early doesn't make a token safer. It adds the risk that the tokens never arrive.

If someone needs your money before a token exists, slow down and check. NFA, DYOR.

**Try this:** Next time you see a presale or whitelist announcement, don't click it. Find the project's official website yourself and check whether it mentions any presale at all.

**Quiz**
1. A DM says "Send SOL to this address to join our presale." What is the safest response?
   - ✅ Don't send: requests to send crypto to a wallet to join a presale are a common scam
   - Send a small amount to test
   - Send it all quickly
   - Share it with friends
   - _Sending crypto to a wallet to 'join' a presale is a common scam. Nothing may ever come back._
2. Where should you check whether a project really has a presale?
   - ✅ The project's official website and accounts, which you find yourself
   - A DM from a stranger
   - A reply under a post
   - An ad
   - _Scammers copy project names. Check the official website and accounts you find yourself._
3. Does paying early in a presale make a token safer?
   - Yes, always
   - ✅ No: it adds the risk that the tokens never arrive
   - Yes, if the countdown is short
   - Only on weekends
   - _Paying early doesn't reduce risk. It adds the chance that promised tokens never arrive._

**FAQ**
- (presale, pre-sale, token sale) A presale sells or promises tokens before they launch or trade. Many are scams where you send crypto and nothing comes back. Check any presale on the project's official channels you find yourself.
- (whitelist, allocation) Fake whitelist or allocation spots ask you to pay a fee, connect your wallet or sign something to be 'guaranteed' a spot. Treat these as warning signs.
- (send to participate, early access) Never send crypto to a wallet address to join a presale from a DM, reply or ad. Don't connect or sign on a presale page you haven't verified.

_Keywords: presale, pre-sale, whitelist, allocation, early access, token sale, send to participate, private sale, upcoming launch, vesting presale_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · PRESALES

A reply under a project's post says "Presale live! Send SOL to this wallet for a guaranteed allocation." What should you do?

A. Send SOL quickly before it closes
B. Send a little to reserve a spot
C. Don't send: check the project's official channels yourself, since replies can be scams
D. Connect your wallet to the link in the reply

Correct answer: C
Explanation: Replies and DMs often impersonate projects. Asking you to send crypto to a wallet for a 'guaranteed allocation' is a common presale scam.
```

---

## L84: 🔳 QR codes and wallet requests: scan, read, then decide

QR codes are handy. Wallets use them to share a receive address, and apps use them to connect your phone wallet to a website on another screen. But a QR code is just a link or data in picture form. You can't tell where it leads by looking at it.

Ways QR codes get misused:
• A QR code opens a website. It can lead to a fake site that asks you to connect your wallet or sign something.
• A QR code starts a wallet connection. Scanning it can connect your wallet to a site, including one a scammer controls.
• A payment or receive QR code can hold a different address than you expect, for example a sticker placed over a real code.
• A QR code in an email, DM or post can be used to hide a bad link from filters.

How to stay safe:
• After scanning, read what your phone or wallet shows before you continue: the website address, the connection request, or the wallet address.
• Only approve a connection you started yourself, on a site you reached from an official link or bookmark.
• For payments, check the address shown after scanning against the one you were given, start to finish.
• Be suspicious of QR codes sent by strangers, or stuck over other codes.
• Never enter your seed phrase on a page you reached from a QR code.
• If a connection looks unfamiliar, disconnect it in your wallet's connected apps list.

Scanning is fine. Approving without reading is the risk.

**Try this:** Open your wallet's connected apps list and see what's connected. Disconnect anything you don't recognise or no longer use.

**Quiz**
1. Why can't you trust a QR code just by looking at it?
   - QR codes are always safe
   - QR codes expire in seconds
   - QR codes only work on computers
   - ✅ It's just a link or data in picture form, so you can't see where it leads
   - _A QR code hides a link or data. You only see where it leads after scanning, so read what your device shows._
2. You scan a QR code and your wallet asks to connect to a site you didn't open. What should you do?
   - Approve it
   - Enter your seed phrase
   - Scan it again
   - ✅ Reject the connection
   - _Only approve connections you started yourself on a site you trust. Reject unexpected connection requests._
3. A sticker QR code is placed over a payment QR code. What should you check?
   - The sticker's colour
   - ✅ The address shown after scanning, compared with the address you were given
   - Nothing
   - The size of the code
   - _A pasted-over QR code can hold a different address. Check the address shown after scanning, start to finish._

**FAQ**
- (qr code, scan qr) A QR code is just a link or data in picture form. After scanning, read what your phone or wallet shows, like the website, the connection request or the address, before continuing.
- (walletconnect, connect wallet qr, scan to connect) Scanning a QR code can connect your wallet to a site. Only approve connections you started yourself on a site you reached from an official link or bookmark.
- (payment qr, receive address qr, qr sticker) A payment QR code can hold a different address than you expect, for example from a sticker placed over a real code. Check the address shown after scanning, start to finish.

_Keywords: qr code, scan qr, walletconnect, connect wallet qr, qr scam, payment qr, receive address qr, scan to connect, qr sticker_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · QR CODES

A stranger sends you a QR code and says "Scan this to connect your wallet and verify." What should you do?

A. Scan it and approve the connection
B. Don't scan it: only approve wallet connections you started yourself on a trusted site
C. Scan it with your main wallet only
D. Send them your seed phrase instead

Correct answer: B
Explanation: A QR code can connect your wallet to a site someone else controls. Only approve connections you started yourself on a trusted site.
```


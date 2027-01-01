# Costco Cat Crypto Class: next wave L115-L124 (DRAFT)

Written Dec 16 2026. Not yet merged into `lessons.json` (left untouched on purpose). Same schema as `lessons.json` lessons: n, title, keywords, body, try, quiz (4), faq (3), added.
General crypto safety and wallet literacy only: no Red Flags, no coin called a scam, no contract addresses, no stats. Correct answers are balanced across A-D (10 each).

To merge later: append the objects in `lessons_L115_L124.json` to `lessons.json` -> lessons, and add 115-124 to meta.order where wanted.

---

## L115: ⛏️ Proof of work vs proof of stake: how blockchains agree on what's true

A blockchain has no single boss. Many computers share the same record, so they need a way to agree on valid transactions and who adds the next block. That is called consensus.

Two common methods:
• Proof of work: computers called miners compete to solve a hard puzzle. The winner adds the next block and earns a reward. This uses lots of computing power and electricity. Bitcoin uses proof of work.
• Proof of stake: participants called validators lock up coins as a stake. The network picks validators to propose and check blocks. A validator that cheats can lose part of its stake, called slashing. Solana and Ethereum use proof of stake.

Why should a beginner care?
• Both make rewriting history expensive: an attacker would need huge computing power or a huge stake.
• Confirmations matter. The more blocks added after your transaction, the harder it is to undo.
• Staking is not free money: rewards change, prices can fall, and funds may be locked.
• Be wary of offers to "run a node" or "mine" for you that promise guaranteed returns.

**Try this:** Pick one coin you know and look up on its official website or documentation whether it uses proof of work or proof of stake. Write down one sentence explaining how it agrees on new blocks.

**Quiz**
1. What is consensus on a blockchain?
   - A vote by the coin's founder
   - A fee paid to exchanges
   - A type of crypto wallet
   - ✅ The way many computers agree on which transactions are valid
   - _Consensus is how the network's computers agree on the valid record without a single boss._
2. In proof of work, who competes to add the next block?
   - Validators chosen by how many coins they lock up
   - ✅ Miners, using computing power to solve a puzzle
   - Exchange customer support
   - Anyone who holds the most NFTs
   - _Proof of work uses miners that compete with computing power. The winner adds the next block and earns a reward._
3. In proof of stake, what can happen to a validator that cheats?
   - It gets a bigger reward
   - Nothing, staking has no rules
   - It becomes a miner automatically
   - ✅ It can lose part of its staked coins (slashing)
   - _Proof of stake can penalize misbehaving validators by taking part of their stake, which is called slashing._
4. Why do more confirmations make a transaction harder to undo?
   - ✅ More blocks have been added after it, so rewriting history gets harder
   - The wallet password gets stronger
   - The fee is refunded
   - The transaction becomes private
   - _Each new block builds on the ones before it. The more blocks follow a transaction, the harder it is to change._

**FAQ**
- (proof of work, mining, miners) Proof of work is a consensus method where miners compete with computing power to add the next block and earn a reward. Bitcoin uses proof of work.
- (proof of stake, validators, staking) Proof of stake is a consensus method where validators lock up coins and are picked to propose and check blocks. Cheating validators can lose part of their stake.
- (consensus, which is safer, pow vs pos) Both methods are designed to make rewriting the blockchain very expensive. Neither removes other risks, such as price changes, scams or losing your keys.

_Keywords: proof of work, proof of stake, consensus, mining, validators, staking basics, blockchain agreement, 51 percent attack_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred fifteen. Proof of work versus proof of stake. How blockchains agree on what's true.

A blockchain has no single boss. Many computers share the same record, so they need a way to agree on valid transactions and the next block. That's called consensus.

Two methods are common. Proof of work. Miners compete to solve a hard puzzle. The winner adds the next block and earns a reward. This uses lots of computing power and electricity. Bitcoin uses proof of work.

Proof of stake. Validators lock up coins as a stake. The network picks validators to propose and check blocks. A validator that cheats can lose part of its stake, called slashing. Solana and Ethereum use proof of stake.

Why care? Both make rewriting history expensive. An attacker would need huge computing power, or a huge stake. More blocks added after your transaction make it harder to undo. Staking is not free money. Rewards change, prices can fall, and funds may be locked. And be wary of offers to run a node, or mine for you, promising guaranteed returns.
```

---

## L116: ₿ Bitcoin address formats: what the start of an address tells you

Bitcoin addresses don't all look the same. Over the years, new address formats were added, and each one usually starts in its own way:

• Legacy addresses start with 1.
• Addresses that start with 3 are often nested SegWit addresses, or older multisig addresses.
• Native SegWit addresses start with bc1q.
• Taproot addresses start with bc1p.

Why does this matter?
• Fees: newer formats like SegWit and Taproot are usually cheaper to spend from than legacy ones.
• Compatibility: most modern wallets and exchanges support all of these, but some older services may not accept newer formats. If a withdrawal is rejected, check which formats the service supports.
• Networks: a Bitcoin address is not a Solana address. Sending on the wrong network can lose funds.

Safe habits:
• Copy the address from the receiving wallet or deposit page, and check the whole thing.
• Send a small test amount first when using a new address or service.
• Never share your seed phrase. A receiving address is safe to share; your seed phrase is not.

**Try this:** Open a Bitcoin wallet or an exchange deposit page you already use, and look at the first characters of the Bitcoin receiving address. Note which format it looks like, without sending anything.

**Quiz**
1. A Bitcoin address starts with bc1q. Which format is it?
   - Legacy
   - Taproot
   - ✅ Native SegWit
   - A Solana address
   - _Native SegWit addresses start with bc1q. Taproot addresses start with bc1p, and legacy addresses start with 1._
2. Which Bitcoin address format usually starts with the number 1?
   - Native SegWit
   - Taproot
   - ✅ Legacy
   - Lightning invoice
   - _Legacy Bitcoin addresses start with 1. Newer formats like SegWit and Taproot start with bc1._
3. Why are newer Bitcoin address formats like SegWit often preferred?
   - They hide your transactions completely
   - They never need a backup
   - They work on every blockchain
   - ✅ Spending from them is usually cheaper in fees
   - _SegWit and Taproot formats are usually cheaper to spend from than legacy addresses._
4. An exchange rejects a withdrawal to your newer-format Bitcoin address. What should you check?
   - Whether your seed phrase is correct
   - Whether Bitcoin has stopped working
   - Whether you need to pay a release fee to a stranger
   - ✅ Which address formats that service supports
   - _Some older services may not support newer address formats. Check the service's supported formats through its official help pages._

**FAQ**
- (bitcoin address, address format, bc1) Bitcoin has several address formats: legacy (starts with 1), addresses starting with 3, native SegWit (bc1q) and Taproot (bc1p).
- (segwit, taproot, legacy) SegWit and Taproot are newer Bitcoin formats that are usually cheaper to spend from than legacy addresses. Some older services may not accept them.
- (address rejected, withdrawal rejected, unsupported address) If a service rejects an address, check which formats it supports on its official help pages. Don't pay anyone who offers to 'release' a withdrawal.

_Keywords: bitcoin address, address format, legacy address, segwit, taproot, bc1, bech32, address compatibility_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred sixteen. Bitcoin address formats. What the start of an address tells you.

Bitcoin addresses don't all look the same. Different address formats usually start in different ways. Legacy addresses start with the number one. Addresses that start with the number three are often nested SegWit addresses, or older multisig addresses. Native SegWit addresses start with b c one q. Taproot addresses start with b c one p.

Why does this matter? Fees. Newer formats like SegWit and Taproot are usually cheaper to spend from than legacy ones. Compatibility. Most modern wallets and exchanges support all of these, but some older services may not accept newer formats. If a withdrawal is rejected, check which formats the service supports. And networks. A Bitcoin address is not a Solana address. Sending on the wrong network can lose funds.

Safe habits. Copy the address from the receiving wallet or deposit page, and check all of it. Send a small test amount first when using a new address or service. And never share your seed phrase. A receiving address is safe to share. Your seed phrase is not.
```

---

## L117: ⏳ Unconfirmed transactions and the mempool: why a transfer can sit and wait

When you send crypto, it doesn't always arrive instantly. A new transaction is broadcast to the network and waits in a holding area, often called the mempool, until it joins a block. Until then, it is unconfirmed or pending.

Why can a transaction wait?
• The network is busy, with more transactions waiting than fit in the next blocks.
• The fee is low compared with what others are paying, so it may be picked later.
• On some networks, a transaction can expire or be dropped if it waits too long.

What to do:
• Look up the transaction on a block explorer to see whether it is pending, confirmed or failed.
• Wait. Many pending transactions confirm once the network is less busy.
• Some wallets let you raise the fee on a pending transaction; only use your own wallet's features.

Warning signs:
• A stranger or "support" offers to speed up or release a stuck transaction for a fee.
• A site asks for your seed phrase to "unstick" a transfer.
Nobody legitimate needs your seed phrase to fix a transaction.

**Try this:** Next time you send a small amount, open the transaction on a block explorer and watch its status change from pending to confirmed. Note how long it took.

**Quiz**
1. What is the mempool?
   - A folder where seed phrases are stored
   - ✅ A waiting area where broadcast transactions sit before they are added to a block
   - A type of exchange account
   - A list of blocked wallets
   - _The mempool is where transactions wait after being broadcast, until they are included in a block._
2. Why might a transaction stay unconfirmed for a while?
   - The receiving wallet is closed
   - The sender's password is wrong
   - The blockchain is turned off at night
   - ✅ The network is busy or the fee is low compared with others
   - _Busy networks and low fees can leave a transaction waiting longer before it is picked up._
3. Someone messages you offering to 'release' your stuck transaction if you pay them a fee. What should you think?
   - ✅ It's a warning sign: use only your own wallet's features and official support
   - Pay quickly before the transaction expires
   - Send them your seed phrase to speed it up
   - It's normal for strangers to fix transactions
   - _Offers from strangers to release or speed up a stuck transaction for a fee are a common scam warning sign._
4. How can you check whether a transaction is pending, confirmed or failed?
   - Ask in a public group chat
   - Send it again right away
   - ✅ Look it up on a block explorer
   - Enter your seed phrase on a help site
   - _A block explorer shows the real status of a transaction. Checking there beats guessing or sending again._

**FAQ**
- (mempool, unconfirmed, pending transaction) After you send crypto, the transaction waits in the mempool until it is included in a block. Until then it is unconfirmed or pending.
- (stuck transaction, transaction stuck, slow transaction) Check the transaction on a block explorer and wait. Some wallets let you raise the fee on a pending transaction. Never pay a stranger to 'release' it.
- (speed up transaction, release fee) Only use fee options built into your own wallet, and contact support only through official channels. Nobody legitimate needs your seed phrase to fix a transaction.

_Keywords: unconfirmed transaction, mempool, pending transaction, stuck transaction, transaction fee, replace by fee, confirmations, waiting room_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred seventeen. Unconfirmed transactions and the mempool. Why a transfer can sit and wait.

When you send crypto, it doesn't always arrive instantly. A new transaction is broadcast to the network and waits in a holding area, often called the mempool, until it joins a block. Until then, it is unconfirmed, or pending.

Why can a transaction wait? The network is busy, with more transactions waiting than fit in the next blocks. The fee is low compared with others, so it may be picked later. And on some networks, a transaction can expire or be dropped if it waits too long.

What to do? Check the transaction on a block explorer to see if it is pending, confirmed, or failed. Wait. Many pending transactions confirm once traffic eases. Some wallets let you raise the fee on a pending transaction. Only use your own wallet's features.

Warning signs. A stranger, or support, offers to speed up or release a stuck transaction for a fee. A site asks for your seed phrase to unstick a transfer. Nobody legitimate needs your seed phrase to fix a transaction.
```

---

## L118: 🪙 Bitcoin change addresses: why some coins come back to a new address

Bitcoin doesn't keep one balance number like a bank account. Your wallet holds pieces of bitcoin from earlier payments, called unspent outputs, and your balance is their total.

When you spend, your wallet uses one or more pieces, like paying with a banknote. If they add up to more than the amount plus the fee, the leftover comes back as change. That change often goes to a new address that your own wallet controls, called a change address.

Why this confuses beginners:
• A new address may appear in your wallet after sending. It's usually your own change address.
• The amount leaving can look bigger than what you meant to send, because change is listed separately.
• On a block explorer, it can be hard to tell which output went to the recipient and which was change.

Good habits:
• Check the recipient's address and the amount on your wallet's confirmation screen before sending.
• Afterwards, check the block explorer if something looks odd.
• A new address in your own wallet is no reason to panic or share your seed phrase.

**Try this:** Look at one of your own past Bitcoin transactions, or a public example on a block explorer, and see whether it has more than one output. Try to spot which one might be change.

**Quiz**
1. In Bitcoin, what is a change address?
   - An address that belongs to the exchange's support team
   - ✅ A new address your own wallet controls, receiving leftover bitcoin from a payment
   - A setting that changes your password
   - An address used only for NFTs
   - _When the pieces of bitcoin you spend are larger than the payment plus fee, the leftover often returns to a change address your wallet controls._
2. How does a Bitcoin wallet work out your balance?
   - It asks your bank
   - ✅ It adds up the unspent pieces of bitcoin it controls
   - It counts your transactions
   - It reads your seed phrase backup
   - _Bitcoin tracks pieces of bitcoin called unspent outputs. Your balance is the total of the pieces your wallet controls._
3. After sending bitcoin, a new address appears in your wallet. What is the most likely explanation?
   - A hacker added it
   - Your wallet was deleted
   - The recipient sent it to you
   - ✅ It is your own change address
   - _Wallets often create a new change address for the leftover bitcoin. It is normally controlled by your own wallet._
4. Why can a Bitcoin payment look bigger than the amount you meant to send?
   - The recipient doubled the amount
   - The fee is always equal to the payment
   - ✅ The change coming back to you is listed as a separate output
   - The explorer shows future payments
   - _A transaction can show the payment and the change as separate outputs, so the total leaving can look larger than the amount sent._

**FAQ**
- (change address, bitcoin change) A change address is an address, usually new and controlled by your own wallet, that receives the leftover bitcoin when the pieces you spend are larger than the payment plus the fee.
- (utxo, unspent output, unspent outputs) UTXO stands for unspent transaction output: a piece of bitcoin from an earlier payment that hasn't been spent yet. Your balance is the total of these pieces.
- (new address appeared, new address in wallet) A new address appearing in your own wallet after sending is often a change address. Check the transaction on a block explorer if something looks odd, and never share your seed phrase.

_Keywords: change address, utxo, bitcoin change, new receiving address, wallet balance, address reuse, transaction outputs_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred eighteen. Bitcoin change addresses. Why some coins come back to a new address.

Bitcoin doesn't keep one balance number like a bank account. Your wallet holds pieces of bitcoin from earlier payments, called unspent outputs, and your balance is their total.

When you spend, your wallet uses one or more pieces, like paying with a banknote. If they add up to more than the amount plus the fee, the leftover comes back as change. That change often goes to a new address that your own wallet controls, called a change address.

Why this confuses beginners. A new address may appear in your wallet after sending. It's usually your own change address. The amount leaving can look bigger than you meant to send, because change is listed separately. And on a block explorer, it can be hard to tell the recipient's output from the change.

Good habits. Check the recipient's address and amount on the confirmation screen before sending. Afterwards, check the block explorer if something looks odd. A new address in your own wallet is no reason to panic, or to share your seed phrase.
```

---

## L119: 🎨 NFT royalties: creator fees on resales, and why they aren't always paid

When an NFT is sold again by a later owner, some marketplaces send a share of that sale to the original creator. That share is called a royalty, or creator fee, meant to let artists keep earning when their work is resold.

What beginners should know:
• Royalties are set as a percentage of the resale price, chosen by the creator or collection.
• Not every marketplace enforces royalties the same way. Some let buyers or sellers choose whether to pay them, so a creator may receive less than expected.
• Royalties are separate from marketplace fees, which the platform charges for the trade.
• A royalty setting does not make an NFT valuable. Prices depend on demand, and many NFTs lose value.

Safety notes:
• Check the royalty and fee details on the marketplace before listing or buying, so you know what you will pay or receive.
• Be wary of "royalty" NFTs or tokens promoted as passive income. Royalties only exist if there are real resales.
• Fake marketplace links in DMs can lead to drainers. Use official sites you reached yourself.

**Try this:** Open an NFT marketplace you know through its official site, and look at a collection page to see whether it shows a creator royalty percentage. Don't buy or list anything.

**Quiz**
1. What is an NFT royalty?
   - A tax paid to the government
   - A reward for holding an NFT for a year
   - ✅ A share of a resale that some marketplaces send to the original creator
   - A fee paid to buy a wallet
   - _An NFT royalty, or creator fee, is a share of a later resale that some marketplaces send to the creator._
2. Are NFT royalties always paid on every resale?
   - Yes, every marketplace always enforces them
   - Yes, but only on weekends
   - No, royalties are illegal
   - ✅ No, some marketplaces let buyers or sellers choose whether to pay them
   - _Marketplaces handle royalties differently. Some make them optional, so creators may receive less than expected._
3. How are NFT royalties different from marketplace fees?
   - ✅ Royalties go to the creator, while marketplace fees are charged by the platform
   - They are exactly the same thing
   - Royalties go to the buyer
   - Marketplace fees go to the creator
   - _Royalties are meant for the creator. Marketplace fees are what the platform charges for the trade._
4. A post promotes an NFT as 'passive income from royalties.' What should you remember?
   - Royalties are guaranteed every month
   - NFTs always rise in price
   - Passive income NFTs are approved by wallets
   - ✅ Royalties only exist if there are real resales, and NFT prices can fall
   - _Royalties depend on resales actually happening. A royalty setting doesn't make an NFT valuable._

**FAQ**
- (nft royalties, royalty, creator fee) An NFT royalty, or creator fee, is a share of a resale that some marketplaces send to the original creator.
- (optional royalties, royalties enforced) Marketplaces handle royalties differently. Some let buyers or sellers choose whether to pay them, so a creator may receive less than expected.
- (royalty passive income, nft passive income) Royalties only exist if there are real resales, and NFT prices can fall. Treat 'passive income' NFT promotions with caution.

_Keywords: nft royalties, royalties, creator fee, creator earnings, secondary sales, optional royalties, nft resale, marketplace fees_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred nineteen. NFT royalties. Creator fees on resales, and why they aren't always paid.

When an NFT is sold again by a later owner, some marketplaces send a share of that sale to the original creator. That share is called a royalty, or creator fee, meant to let artists keep earning when their work is resold.

What beginners should know. Royalties are set as a percentage of the resale price, chosen by the creator or collection. Not every marketplace enforces royalties the same way. Some let buyers or sellers choose whether to pay, so creators may receive less than expected. Royalties are separate from marketplace fees, which the platform charges for the trade. And a royalty setting does not make an NFT valuable. Prices depend on demand, and many NFTs lose value.

Safety notes. Check the royalty and fee details before listing or buying, so you know what you will pay or receive. Be wary of royalty NFTs promoted as passive income. Royalties only exist if there are real resales. And fake marketplace links in DMs can lead to drainers. Use official sites you reached yourself.
```

---

## L120: 🍴 Hard forks and chain splits: when one blockchain becomes two

A blockchain follows a set of rules that every computer on the network agrees to. Sometimes the rules are changed. If an upgrade is not compatible with the old rules, it is called a hard fork.

What can happen:
• If everyone upgrades, the network continues as one chain with new rules.
• If some participants keep the old rules, the chain can split into two blockchains, each with its own history from then on.
• A soft fork is a change that stays compatible with older software.

Why holders should care:
• After a split, coins held before the fork may appear on both chains.
• Wallets and exchanges decide which chain they support. An exchange may not credit coins from the other chain.
• Forks can cause confusion, and scammers use that.

Scam warning signs:
• A "claim your fork coins" site that asks you to connect your wallet and sign, or enter your seed phrase.
• Messages saying you must upgrade or migrate by sending coins to an address.
Only follow fork information from official project channels you find yourself.

**Try this:** Search for a well-known blockchain upgrade on the project's official blog or documentation, and note whether it was described as a hard fork or a soft fork.

**Quiz**
1. What is a hard fork?
   - A tool for mining with a shovel
   - ✅ A change to a blockchain's rules that is not compatible with the old rules
   - A wallet password reset
   - A type of trading fee
   - _A hard fork changes the rules in a way older software doesn't accept. If some participants stay on the old rules, the chain can split._
2. What can happen if some participants keep following the old rules after a hard fork?
   - ✅ The chain can split into two separate blockchains
   - All coins are deleted
   - The blockchain stops forever
   - Every wallet gets a new seed phrase
   - _If part of the network stays on the old rules, two chains can continue separately, each with its own history after the split._
3. A site says 'Claim your fork coins: connect your wallet and sign.' What should you do?
   - ✅ Be careful: reach official project channels yourself before connecting or signing anything
   - Connect and sign quickly before it expires
   - Enter your seed phrase to prove ownership
   - Share the link with friends
   - _Fork claim sites can be drainers. Check fork information only through official project channels you find yourself._
4. How is a soft fork different from a hard fork?
   - A soft fork always splits the chain
   - A soft fork deletes old transactions
   - A soft fork only happens on exchanges
   - ✅ A soft fork stays compatible with older software
   - _A soft fork is a rule change that older software can still accept, unlike a hard fork._

**FAQ**
- (hard fork, fork) A hard fork is a change to a blockchain's rules that is not compatible with the old rules. If some participants keep the old rules, the chain can split into two.
- (chain split, fork coins) After a split, coins held before the fork may appear on both chains. Wallets and exchanges decide which chain they support.
- (claim fork coins, fork claim, fork scam) Be wary of 'claim your fork coins' sites that ask you to connect and sign, or enter your seed phrase. Follow fork information only from official project channels.

_Keywords: hard fork, chain split, soft fork, fork coins, replay protection, network upgrade, airdrop claim fork, two chains_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred twenty. Hard forks and chain splits. When one blockchain becomes two.

A blockchain follows rules that every computer on the network agrees to. Sometimes those rules change. If an upgrade is not compatible with the old rules, it is called a hard fork.

What can happen? If everyone upgrades, the network continues as one chain with new rules. If some participants keep the old rules, the chain can split into two blockchains, each with its own history from then on. A soft fork is a change that stays compatible with older software.

Why holders should care. After a split, coins held before the fork may appear on both chains. Wallets and exchanges decide which chain they support. An exchange may not credit coins from the other chain. Forks can cause confusion, and scammers use that.

Scam warning signs. A claim your fork coins site that asks you to connect your wallet and sign, or enter your seed phrase. Messages saying you must upgrade, or migrate, by sending coins to an address. Only follow fork information from official project channels you find yourself.
```

---

## L121: ⛽ Gasless and sponsored transactions: when someone else pays the fee

Normally, the wallet that sends a transaction pays the network fee. Some apps offer "gasless" or sponsored transactions, where another party, such as the app, pays the fee for you. On some networks this other party is called a fee payer, relayer or paymaster.

Why apps do this:
• To make onboarding easier, so new users don't need to buy the network's coin first.
• To cover fees for certain actions, like claiming a reward.

What to understand:
• Gasless does not mean risk-free. You still sign the transaction, and signing is what gives it permission to move your assets.
• A sponsored fee says nothing about whether the transaction itself is safe.
• Scam sites can also offer "free" transactions to lower your guard.

Safe habits:
• Read your wallet's preview before you approve. Check what leaves your wallet and what permissions you give.
• If the preview is unclear, shows assets leaving that you didn't expect, or asks for permissions you don't understand, reject it.
• Use a separate wallet with small amounts for new apps.

**Try this:** Next time a wallet approval pop-up appears, find where it shows who pays the network fee and what will leave your wallet. Just look; you don't need to approve anything.

**Quiz**
1. What is a gasless or sponsored transaction?
   - A transaction that can never fail
   - A transaction that needs no signature
   - ✅ A transaction where another party, such as the app, pays the network fee
   - A transaction sent without the internet
   - _In a sponsored transaction, another party like the app pays the fee. You still sign it._
2. Does a gasless transaction mean you don't need to sign anything?
   - Yes, gasless transactions sign themselves
   - ✅ No, you still sign, and your signature gives permission to move assets
   - Yes, if the app is popular
   - Only hardware wallets need to sign
   - _Even when someone else pays the fee, your signature authorizes the transaction._
3. A new site offers a 'free, gasless claim' and asks you to approve. What matters most?
   - ✅ What your wallet's preview shows leaving your wallet or being permitted
   - That the fee is zero
   - That the site has a nice design
   - That the claim is limited time
   - _A sponsored fee says nothing about safety. Read the preview and reject anything unclear or unexpected._
4. Why do some apps offer sponsored transactions?
   - To remove all risk from the transaction
   - To guarantee profits
   - ✅ To make onboarding easier so new users don't need the network's coin first
   - To hide the transaction from the blockchain
   - _Sponsoring fees can make it easier for new users to start, but it doesn't make a transaction safe._

**FAQ**
- (gasless, sponsored transaction, fee payer) A gasless or sponsored transaction is one where another party, such as the app, pays the network fee. You still sign it.
- (gasless safe, free transaction safe) Gasless does not mean risk-free. Read your wallet's preview and reject anything unclear or unexpected.
- (relayer, paymaster) A relayer, paymaster or fee payer is a party that can pay the network fee for a transaction on some networks.

_Keywords: gasless transaction, sponsored transaction, fee payer, relayer, paymaster, someone else pays fee, free transaction, meta transaction_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred twenty-one. Gasless and sponsored transactions. When someone else pays the fee.

Normally, the wallet that sends a transaction pays the network fee. Some apps offer gasless, or sponsored, transactions, where another party, such as the app, pays the fee for you. On some networks this other party is called a fee payer, relayer, or paymaster.

Why apps do this. To make onboarding easier, so new users don't need to buy the network's coin first. And to cover fees for certain actions, like claiming a reward.

What to understand. Gasless does not mean risk free. You still sign the transaction, and signing is what gives it permission to move your assets. A sponsored fee says nothing about whether the transaction itself is safe. Scam sites can also offer free transactions to lower your guard.

Safe habits. Read your wallet's preview before you approve. Check what leaves your wallet, and what permissions you give. If the preview is unclear, or shows unexpected assets leaving, reject it. Use a separate wallet with small amounts for new apps.
```

---

## L122: 📄 Reading a crypto whitepaper: what it explains, and what it doesn't prove

A whitepaper is a document a crypto project publishes to explain what it is building and how it works.

What a whitepaper often covers:
• The problem the project says it solves.
• How the technology works, sometimes with technical detail.
• Tokenomics: how many tokens exist, how they are shared out, and what the token is used for.
• The team, roadmap or plans, depending on the project.

How to read one with care:
• Look for clear explanations. Lots of buzzwords with little detail is a warning sign.
• Check the tokenomics. A large share held by the team or early investors can mean selling pressure later.
• Compare the claims with what exists today, such as working products, code or public updates.
• Find the whitepaper from the project's official website, not from a link in a DM.

What a whitepaper doesn't prove:
• It is a plan, not a guarantee. Promises can change or never happen.
• A professional-looking document doesn't make a project safe. Scam projects can have polished whitepapers too.

**Try this:** Find the whitepaper or documentation of a crypto project you know, starting from its official website. Write down what problem it says it solves, and how the tokens are shared out.

**Quiz**
1. What is a crypto whitepaper?
   - A government licence for a coin
   - ✅ A document a project publishes to explain what it is building and how it works
   - A receipt for buying crypto
   - A wallet backup file
   - _A whitepaper explains a project's idea, technology and often its tokenomics. It is part of doing your own research._
2. What does tokenomics in a whitepaper usually describe?
   - ✅ How many tokens exist, how they are shared out and what the token is used for
   - The project's logo colours
   - The exchange's customer support hours
   - Your wallet password rules
   - _Tokenomics covers token supply, distribution and use, which can hint at future selling pressure._
3. Does a professional-looking whitepaper prove a project is safe?
   - Yes, only safe projects can write one
   - ✅ No, scam projects can have polished whitepapers too
   - Yes, if it is long enough
   - Yes, if it has charts
   - _A whitepaper is a plan or description, not a guarantee or safety check._
4. Where should you find a project's whitepaper?
   - From a link in a stranger's DM
   - ✅ On the project's official website, which you find yourself
   - From a sponsored search ad without checking
   - From a random file shared in a group
   - _Links in DMs or ads can lead to fake documents or malware. Start from the official website._

**FAQ**
- (whitepaper, white paper) A whitepaper is a document a crypto project publishes to explain what it is building and how it works.
- (tokenomics, token distribution) Tokenomics describes how many tokens exist, how they are shared out and what the token is used for. A large share held by insiders can mean selling pressure later.
- (whitepaper safe, trust whitepaper) A whitepaper is a plan, not a guarantee. Compare its claims with what exists today, and remember polished documents can come from scam projects too.

_Keywords: whitepaper, white paper, project documentation, docs, tokenomics, roadmap, research a project, litepaper_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred twenty-two. Reading a crypto whitepaper. What it explains, and what it doesn't prove.

A whitepaper is a document a crypto project publishes to explain what it is building, and how it works.

What a whitepaper often covers. The problem the project says it solves. How the technology works, sometimes with technical detail. Tokenomics. How many tokens exist, how they are shared out, and what the token is used for. And the team, roadmap, or plans, depending on the project.

How to read one with care. Look for clear explanations. Lots of buzzwords with little detail is a warning sign. Check the tokenomics. A large share held by the team, or early investors, can mean selling pressure later. Compare the claims with what exists today, such as working products, code, or public updates. And find the whitepaper from the project's official website, not from a link in a DM.

What a whitepaper doesn't prove. It is a plan, not a guarantee. Promises can change, or never happen. A professional looking document doesn't make a project safe. Scam projects can have polished whitepapers too.
```

---

## L123: 🧾 After a crypto scam: saving evidence and reporting it

If you or someone you know is caught in a crypto scam, keeping good records can help. Reporting may not bring funds back, because confirmed blockchain transactions can't be reversed, but reports help authorities track scams and warn others.

What to save:
• Transaction IDs or signatures, wallet addresses involved, and amounts and dates.
• Screenshots of chats, profiles, websites and phone numbers the scammer used.
• Payment records, such as bank or card statements, if money was sent that way.
• The web addresses of fake sites.

Where to report:
• Your local police, and the national anti-fraud reporting centre where you live.
• The exchange or wallet provider involved, through its official support.
• The platform where the scam happened, using its report or block tools.

Protect yourself afterwards:
• If you signed something harmful or shared your seed phrase, move remaining funds to a brand-new wallet from a clean device.
• Change passwords on affected accounts and check for unknown logins.
• Beware of recovery scams: anyone who contacts you offering to get funds back for a fee is likely a scammer.

**Try this:** Write down, in a private note, where you would report a scam where you live, such as your local police non-emergency line and your national anti-fraud reporting centre's official website.

**Quiz**
1. After a crypto scam, which record is most useful for tracing the funds on the blockchain?
   - The scammer's profile picture
   - Your wallet password
   - ✅ The transaction ID or signature
   - A screenshot of the price chart
   - _A transaction ID or signature lets anyone look up the transfer on a block explorer._
2. Can reporting a scam reverse a confirmed blockchain transaction?
   - ✅ No, confirmed transactions can't be reversed, but reports can help track scams
   - Yes, reports always return the funds
   - Yes, if you report within an hour
   - Only if you pay a reporting fee
   - _Confirmed blockchain transactions can't be reversed. Reports still help authorities track scams and warn others._
3. After reporting a loss, someone contacts you offering to recover your funds for a fee. What is this likely to be?
   - Official help from the police
   - A service your wallet provides
   - ✅ A recovery scam
   - A refund from the blockchain
   - _People who contact victims offering to recover funds for a fee are often running a second scam._
4. You shared your seed phrase with a scammer. What should you do?
   - ✅ Move any remaining funds to a brand-new wallet from a clean device
   - Keep using the same wallet
   - Share the seed phrase with the police by email
   - Wait for the scammer to return the funds
   - _Anyone with your seed phrase can take the funds. Move what's left to a brand-new wallet created on a clean device._

**FAQ**
- (report a scam, report scam, scammed) Save transaction IDs, addresses, screenshots and payment records, then report to local police, your national anti-fraud reporting centre, and the exchange or platform involved through official channels.
- (scam evidence, what to save, evidence) Save transaction IDs or signatures, wallet addresses, amounts and dates, screenshots of chats, profiles and sites, payment records, and the web addresses of fake sites.
- (recover funds, recovery scam after report) Anyone who contacts you offering to recover lost funds for a fee is likely running a recovery scam. Confirmed blockchain transactions can't be reversed.

_Keywords: report a scam, scam evidence, save evidence, transaction id, report fraud, anti-fraud centre, police report, what to save after scam_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred twenty-three. After a crypto scam. Saving evidence and reporting it.

If you, or someone you know, is caught in a crypto scam, keeping good records can help. Reporting may not bring funds back, since confirmed transactions can't be reversed. But reports help authorities track scams.

What to save. Transaction IDs or signatures, wallet addresses involved, and amounts and dates. Screenshots of chats, profiles, websites, and phone numbers the scammer used. Payment records, such as bank or card statements, if money was sent that way. And the web addresses of fake sites.

Where to report. Your local police, and the national anti fraud reporting centre where you live. The exchange or wallet provider involved, through its official support. And the platform where it happened, using its report or block tools.

Protect yourself afterwards. If you signed something harmful, or shared your seed phrase, move remaining funds to a brand new wallet from a clean device. Change passwords on affected accounts, and check for unknown logins. And beware of recovery scams. Anyone who contacts you offering to get funds back for a fee is likely a scammer.
```

---

## L124: 🎢 Crypto volatility: why prices can swing fast, and how to plan for it

Volatility means how much and how quickly a price moves up and down. Crypto prices are known for being volatile: they can rise or fall sharply in a short time, sometimes within hours.

Why crypto can be volatile:
• Many coins have smaller markets, so buying or selling can move the price more.
• Crypto trades around the clock, every day, so prices can move while you sleep.
• News, social media hype, large holders selling, and overall market mood can all cause sudden moves.
• Thin liquidity makes swings bigger.

How to plan for it:
• Only use money you can afford to lose.
• Decide your plan before you buy, including how much of a drop you could handle without panic selling.
• Avoid borrowed money and leverage, which can turn a normal swing into a forced sale.
• Don't make rushed decisions because of sudden moves or hype.

Volatility works both ways. A fast rise doesn't mean it will keep rising, and a fast drop doesn't always mean it will recover. Nobody can reliably predict short-term price moves.

**Try this:** Look at a price chart for any major coin over the past year and note the biggest rise and the biggest drop you can see. Think about how you would have felt holding through the drop.

**Quiz**
1. What does volatility mean?
   - The total number of coins that exist
   - A fee charged by exchanges
   - How many people hold a coin
   - ✅ How much and how quickly a price moves up and down
   - _Volatility describes the size and speed of price moves, in either direction._
2. Why can coins with thin liquidity have bigger price swings?
   - Thin liquidity freezes the price
   - Thin liquidity guarantees gains
   - ✅ Smaller trades can move the price more when there is less to trade against
   - Thin liquidity removes all fees
   - _When there is less liquidity, each trade has a bigger effect on the price._
3. Why is leverage risky during volatile markets?
   - Leverage removes price swings
   - ✅ Price swings are multiplied, which can lead to liquidation
   - Leverage guarantees profits in drops
   - Leverage lowers trading fees
   - _Leverage multiplies gains and losses, so a normal swing can wipe out a leveraged position._
4. A coin rises quickly in a few hours. What does that tell you about what happens next?
   - ✅ Nothing certain: a fast rise doesn't mean it will keep rising
   - It will keep rising
   - It must double again
   - It is guaranteed to be safe
   - _Volatility works both ways, and nobody can reliably predict short-term price moves._

**FAQ**
- (volatility, volatile, price swings) Volatility means how much and how quickly a price moves up and down. Crypto prices can rise or fall sharply in a short time.
- (why crypto volatile, why prices swing) Smaller markets, round-the-clock trading, news, hype, large holders selling and thin liquidity can all cause sudden moves.
- (handle volatility, plan for volatility) Only use money you can afford to lose, make a plan before you buy, avoid leverage, and don't make rushed decisions because of sudden moves.

_Keywords: volatility, volatile, price swings, price drop, drawdown, market swings, plan for volatility, risk tolerance_

**Voiceover script (body only)**

```
Crypto Class, lesson one hundred twenty-four. Crypto volatility. Why prices can swing fast, and how to plan for it.

Volatility means how much, and how quickly, a price moves up and down. Crypto prices are known for being volatile, rising or falling sharply in a short time.

Why crypto can be volatile. Many coins have smaller markets, so buying or selling can move the price more. Crypto trades around the clock, every day, so prices can move while you sleep. News, hype, large holders selling, and market mood can all cause sudden moves. And thin liquidity makes swings bigger.

How to plan for it. Only use money you can afford to lose. Decide your plan before you buy, including how much of a drop you could handle without panic selling. Avoid borrowed money and leverage, which can turn a normal swing into a forced sale. And don't make rushed decisions because of sudden moves or hype.

Volatility works both ways. A fast rise doesn't mean it will keep rising, and a fast drop doesn't always mean it will recover. Nobody can reliably predict short term price moves.
```


# Costco Cat Crypto Class: next wave L65-L74 (DRAFT)

Written Dec 16 2026. Not yet merged into `lessons.json` (left untouched on purpose). Same schema as `lessons.json` lessons: n, title, keywords, body, try, quiz (3), faq (3), added.
General crypto safety only: no Red Flags, no coin called a scam, no contract addresses, no stats.

To merge later: append the objects in `lessons_L65_L74.json` to `lessons.json` -> lessons, and add 65-74 to meta.order where wanted.

---

## L65: ✍️ Blind signing: if you can't read it, don't approve it

"Blind signing" is when you approve something in your wallet without being able to read what it actually does.

It happens on a computer wallet when a pop-up shows a vague request, like "Sign message" with a string of letters and numbers. It also happens on some hardware wallets when the device screen can't decode the request and just shows a hash or "Blind signing required".

The problem: a signature can be harmless, like proving you own an address. Or it can give permission to move your tokens. If you can't read it, you can't tell which one it is.

How to stay safe:
• Slow down on every approval. Read the wallet's preview: what leaves, what comes in, what permissions are given.
• If the request is unreadable, or your device says "blind signing", reject it unless you fully understand why it's needed.
• If a site or app asks you to turn ON blind signing in your hardware wallet settings, stop and check with the app's official help pages yourself first.
• Use a burner wallet for new sites, so a bad signature can't reach your main holdings.
• Never sign a "message" a stranger, DM or support person sends you.

A real app can explain what you're signing in plain words. A request you can't read is a reason to say no.

**Try this:** Next time your wallet asks you to sign, read the whole pop-up before tapping. Can you explain in one sentence what it does? If not, reject.

**Quiz**
1. What is blind signing?
   - Signing with your eyes closed
   - ✅ Approving a request you can't read or understand
   - Signing with a hardware wallet button
   - A type of chart pattern
   - _Blind signing means approving something without being able to see what it does, so you can't tell if it's safe._
2. Your hardware wallet screen says "Blind signing required" for a request from a new site. What's the safe move?
   - Approve it quickly
   - ✅ Reject it unless you fully understand why it's needed
   - Turn blind signing on permanently
   - Share your seed to check
   - _If you can't read what you're approving, reject it until you understand it._
3. A stranger in DMs sends you a "message to sign" to verify your wallet. What do you do?
   - Sign it, it's just a message
   - ✅ Don't sign: never sign requests from strangers
   - Sign it with a burner only if they insist
   - Post your seed instead
   - _A signature can give permissions. Never sign requests that strangers or support people send you._

**FAQ**
- (blind signing, blind sign) Blind signing means approving a request you can't read. If your wallet or device can't show what the request does, reject it unless you fully understand why it's needed.
- (sign message, signature) A signature can be harmless or it can give permission to move tokens. Read the preview, and never sign requests from strangers or DMs.
- (hardware wallet screen, clear signing) Check what your hardware wallet shows on its own screen. If it only shows a hash or says blind signing is required, stop and find out what the request does before approving.

_Keywords: blind signing, blind sign, clear signing, hardware wallet screen, signature request, sign message, can't read, transaction preview, approve_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · BLIND SIGNING

Your wallet asks you to sign a request, but all you see is a string of random letters and numbers. What should you do?

A. Sign it, it's probably fine
B. Reject it until you understand what it does
C. Sign it and check later
D. Send your seed phrase instead

Correct answer: B
Explanation: If you can't read what you're approving, you can't know if it gives away your tokens. Reject it until you understand it.
```

---

## L66: 🎁 "Send crypto, get double back": giveaway scams

A common scam promises to double whatever crypto you send. It often shows up as a "giveaway" from a famous person, a big company, or a project you follow.

How it usually looks:
• A livestream, video or post says: "Send 1 SOL, get 2 SOL back." Sometimes a fake countdown or a fake "amount raised" bar makes it feel urgent.
• The video may use a real person's face or voice, edited or AI-generated, and comments may be filled with bots saying "I got paid!"
• A post or DM says "You won!" and asks for a small "fee", "tax" or "verification" payment to release the prize.

The rules:
• Nobody legit asks you to send crypto to get more crypto back. Sending first is the scam.
• Real giveaways don't ask winners to pay a fee to receive a prize.
• A familiar face or voice on video is not proof. Check the official account or website yourself, by typing the address or using a bookmark.
• Ignore countdowns and "limited time" pressure.

If you already sent crypto, stop there. Don't send more to "unlock" it, and be careful of anyone who offers to recover it for a fee.

**Try this:** Think of the last giveaway you saw online. Did it ask you to send anything first, or pay a fee to claim? If yes, that's a red flag.

**Quiz**
1. A livestream says "Send 1 SOL and get 2 SOL back." What is it?
   - A real promotion
   - ✅ A giveaway scam
   - A staking reward
   - An exchange bonus
   - _Nobody legit asks you to send crypto to get more back. Sending first is the scam._
2. "You won a prize! Just pay a small verification fee to receive it." What do you do?
   - Pay the fee
   - ✅ Don't pay: real prizes don't need a fee to be released
   - Pay half
   - Send your seed phrase
   - _Real giveaways don't ask winners to pay to receive a prize._
3. The giveaway video shows a famous person's face. Does that prove it's real?
   - Yes, always
   - ✅ No: faces and voices can be edited or AI-generated
   - Yes, if comments say it paid
   - Yes, if there's a countdown
   - _Video can be faked. Check the official account or site yourself._

**FAQ**
- (giveaway, double back, send 1 get 2) A giveaway that asks you to send crypto to get more back is a scam. Nobody legit doubles what you send.
- (prize fee, verification fee, claim fee) Real prizes don't ask winners to pay a fee, tax or verification payment to receive them.
- (celebrity giveaway, livestream giveaway) A famous face or voice on a video isn't proof. Check the official account or website yourself.

_Keywords: giveaway, double back, send 1 get 2, livestream giveaway, celebrity giveaway, verification fee, fake giveaway, prize, winner_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · GIVEAWAY SCAMS

A post says you won a crypto giveaway, but you must pay a small "release fee" first. What is this?

A. Normal for big prizes
B. A scam: real prizes don't ask winners to pay
C. A tax you must pay
D. A network fee

Correct answer: B
Explanation: Real giveaways don't ask winners to pay a fee to receive a prize. Don't send anything.
```

---

## L67: 🧭 Wrong network, missing memo: deposits that don't arrive

Crypto can move on more than one blockchain. Many tokens exist on several networks, and exchanges let you pick which network to use when you deposit or withdraw.

Two common ways a transfer goes missing:
• Wrong network: you withdraw on one network, but the receiving address or deposit page expects a different one. The funds may not show up, and getting them back can be hard or impossible.
• Missing memo or tag: some exchanges and some coins need an extra code, often called a memo, destination tag or comment, to know which account a deposit belongs to. If you leave it out, the deposit can sit uncredited.

How to stay safe:
• Before sending, check the deposit page of the place you're sending TO. It shows the network it accepts, and whether a memo or tag is needed.
• Pick the SAME network on both sides: the withdrawal side and the deposit side.
• Copy the memo or tag exactly if one is shown. Don't guess it.
• Send a small test amount first, and wait until it arrives before sending the rest.
• Save the transaction ID, so support can look it up if something goes wrong.

If a deposit doesn't arrive, contact the support of the exchange you sent TO, through its official app or site. Never trust a "support" account that DMs you.

**Try this:** Open an exchange deposit page (or its help page) and look at the network choices. Notice whether it shows a memo or tag field for any coin.

**Quiz**
1. Before withdrawing crypto to an exchange, what should you check?
   - The coin's logo
   - ✅ Which network the receiving deposit page accepts
   - The price chart
   - The app's rating
   - _The sending and receiving sides must use the same network, or the deposit may not arrive._
2. A deposit page shows a memo or destination tag. What should you do?
   - Ignore it
   - ✅ Copy it exactly into the withdrawal
   - Make up your own
   - Put your name there
   - _Some exchanges use the memo or tag to know which account the deposit belongs to._
3. Why send a small test amount first?
   - To lower fees
   - ✅ To confirm the network, address and memo are right before sending the rest
   - To get a bonus
   - It's required by law
   - _A test amount shows the transfer arrives before you risk the full amount._

**FAQ**
- (wrong network, network mismatch, deposit network) Check which network the receiving deposit page accepts, and pick the same network when you withdraw. Send a small test first.
- (memo, destination tag, missing memo) Some exchanges and coins need a memo or destination tag so the deposit reaches the right account. Copy it exactly if the deposit page shows one.
- (deposit not arrived, didn't arrive) Keep the transaction ID and contact the support of the exchange you sent to, through its official app or site. Never trust support that DMs you first.

_Keywords: wrong network, network mismatch, deposit network, memo, destination tag, missing memo, exchange deposit, withdrawal network, didn't arrive_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · WRONG NETWORK

You're sending crypto to an exchange. The exchange's deposit page says it accepts a specific network. What should you pick on the withdrawal side?

A. The cheapest network
B. The same network the deposit page accepts
C. Any network, they all work
D. A random one

Correct answer: B
Explanation: Both sides must use the same network. A mismatch can leave the deposit missing, and it may be hard or impossible to get back.
```

---

## L68: 🔐 Lock down your exchange account: 2FA app, withdrawal allowlist, anti-phishing code

If you keep crypto on an exchange, the exchange holds it for you. That makes your exchange login worth protecting with more than just a password.

Security settings many exchanges offer:
• An authenticator app or security key for two-factor login. These are harder to steal than codes sent by text message.
• A withdrawal address allowlist (sometimes called a whitelist). Withdrawals can only go to addresses you saved ahead of time, and adding a new address can have a waiting period.
• An anti-phishing code: a secret word or phrase you choose, which the exchange then puts in its real emails. If an email claiming to be from the exchange doesn't show your code, treat it as fake.
• Login and withdrawal alerts, so you hear about a new device or a withdrawal right away.
• Passkeys, on exchanges that support them: a login tied to your device instead of a password.

How to set it up:
1. Turn on an authenticator app or security key, and store the backup codes offline.
2. Turn on the withdrawal allowlist, and add only your own addresses.
3. Set an anti-phishing code, and check for it in emails.
4. Turn on login and withdrawal alerts.
5. Use a strong, unique password, kept in a password manager.

No setting makes an account impossible to hack, but each one makes it harder.

**Try this:** Log into your exchange through its official app or a bookmark, and open the security settings. Which of these are turned on: authenticator app, withdrawal allowlist, anti-phishing code, alerts?

**Quiz**
1. What does a withdrawal address allowlist do?
   - Raises your withdrawal limit
   - ✅ Lets withdrawals go only to addresses you saved ahead of time
   - Hides your balance
   - Lowers fees
   - _With an allowlist, a thief who gets into your account can't easily withdraw to a new address._
2. What is an exchange anti-phishing code?
   - A code you send to support
   - ✅ A secret word you choose that the exchange puts in its real emails
   - Your seed phrase
   - A discount code
   - _If an email claiming to be from the exchange doesn't show your code, treat it as fake._
3. Which two-factor method is generally harder to steal than text-message codes?
   - No 2FA
   - ✅ An authenticator app or security key
   - Your birthday as a PIN
   - Email only
   - _Text codes can be exposed by SIM swaps. An authenticator app or security key is harder to steal._

**FAQ**
- (allowlist, whitelist, withdrawal address) A withdrawal allowlist means withdrawals can only go to addresses you saved ahead of time. Adding a new one may have a waiting period.
- (anti-phishing code, anti phishing) An anti-phishing code is a secret word you choose. The exchange puts it in its real emails, so an email without it is a warning sign.
- (exchange 2fa, authenticator, security key) Use an authenticator app or security key for exchange logins where you can, and keep the backup codes offline.

_Keywords: exchange security, withdrawal allowlist, address whitelist, anti-phishing code, authenticator app, 2fa app, login alerts, new device alert, passkey, exchange account_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · EXCHANGE SECURITY

An email says it's from your exchange, but it doesn't show the anti-phishing code you set. What should you think?

A. It's real, codes don't matter
B. Treat it as fake and don't click its links
C. Reply with your password to check
D. Forward it to friends

Correct answer: B
Explanation: Your exchange puts your anti-phishing code in its real emails. If it's missing, treat the email as fake.
```

---

## L69: 🪪 Sign-in approvals: never approve a login you didn't start

Some accounts protect logins with an approval prompt: your phone or authenticator app asks "Was this you?" and you tap Approve or Deny. It's handy, but scammers try to abuse it.

How the trick works:
• Someone who has your password tries to log in.
• Your phone gets an approval prompt, sometimes again and again, at odd hours.
• They may message you pretending to be support: "Tap approve to stop the alerts" or "approve to secure your account."
• If you approve, they get in.

Some apps show a number on the login screen and ask you to pick the same number on your phone. That makes it harder to approve by mistake, because you must be looking at the real login.

The rules:
• Only approve a login you started yourself, just now.
• If a prompt appears and you didn't try to log in, tap Deny.
• Nobody from support needs you to approve a login for them.
• After an unexpected prompt, change that account's password, check recent login activity, and remove devices you don't recognize.
• Use a unique password for each account, so one leak doesn't open the rest.

**Try this:** Check the security settings of your email and exchange accounts. Do they use approval prompts, codes, or a security key? Turn on login alerts if they're offered.

**Quiz**
1. Your phone shows a login approval prompt, but you didn't try to log in. What do you do?
   - Approve it to make it stop
   - ✅ Tap Deny
   - Approve it if it asks again
   - Send your password to support
   - _Only approve a login you started yourself. An unexpected prompt can mean someone else has your password._
2. "Support" messages you: "Tap approve to secure your account." What is likely happening?
   - Real help
   - ✅ Someone is trying to get you to approve their login
   - A routine update
   - A network check
   - _Nobody from support needs you to approve a login for them._
3. After an unexpected login prompt, what's a good next step?
   - Ignore it forever
   - ✅ Change the password and check recent login activity
   - Share the account
   - Turn off 2FA
   - _Changing the password and reviewing login activity helps lock out whoever tried._

**FAQ**
- (login approval, approve login, was this you) Only approve a login you started yourself, just now. If a prompt appears and you didn't try to log in, tap Deny.
- (repeated prompts, approval spam) Repeated unexpected approval prompts can mean someone has your password. Deny them, change the password, and check recent login activity.
- (number matching) Some apps show a number on the login screen and ask you to pick it on your phone. Only match a number from a login you started.

_Keywords: sign in approval, login approval, approve login, push notification, mfa fatigue, number matching, account takeover, new login, didn't request_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · LOGIN APPROVALS

Late at night your phone buzzes with "Approve this login?" but you're not logging in. What's the safe move?

A. Tap Approve to stop the buzzing
B. Tap Deny, then change the password and check login activity
C. Turn off your phone
D. Approve if it happens again

Correct answer: B
Explanation: Only approve logins you started yourself. An unexpected prompt may mean someone else has your password.
```

---

## L70: 🏦 Staking and yield promises: locked funds, lock-ups and "guaranteed" returns

Staking usually means locking up crypto to help run a network, or putting it into an app, in return for rewards. "Yield" and "earn" products promise returns too. Some are legitimate. But the words can hide real risks, and scammers use them a lot.

What to understand before staking or depositing:
• Rewards aren't guaranteed. Rates change, and the token's price can fall more than the rewards earn.
• Lock-ups and unstaking periods: some staking makes you wait days before you can withdraw. You can't sell during that time.
• Smart contract risk: funds held by an app depend on that app's code and security.
• Slashing: on some networks, a validator that misbehaves can lose part of the staked funds.
• Custody: if you stake through an exchange or app, someone else may hold the keys.

Warning signs of a scam:
• "Guaranteed" or fixed high returns with "no risk."
• A site or DM asks you to send crypto to an address, or connect your wallet and sign, to "activate staking."
• Pressure to deposit more, or a fee to "unlock" your rewards.
• A look-alike site copying a well-known staking service.

How to stay safe:
• Start from the official website or your wallet's own staking feature, reached from a bookmark.
• Read the lock-up, unstaking time and fees before you deposit.
• Be suspicious of anyone who promises guaranteed returns.
• Try a small amount first, and make sure you can withdraw before adding more.

**Try this:** If your wallet has a staking option, open it and read the details. Does it mention an unstaking period, fees or risks?

**Quiz**
1. Are staking rewards guaranteed?
   - Yes, always
   - ✅ No: rates change and the token's price can fall
   - Yes, if the rate is high
   - Only on weekends
   - _Rewards aren't guaranteed, and price drops can outweigh what you earn._
2. A site promises "guaranteed 5% per day, no risk" if you connect your wallet and sign. What is it likely to be?
   - A safe investment
   - ✅ A warning sign of a scam
   - A bank account
   - A network upgrade
   - _Guaranteed high returns with no risk are a classic warning sign._
3. What is an unstaking period?
   - A fee discount
   - ✅ A waiting time before staked funds can be withdrawn
   - A type of wallet
   - A chart pattern
   - _Some staking makes you wait before you can withdraw, so you can't sell during that time._

**FAQ**
- (staking, stake) Staking can earn rewards, but rewards aren't guaranteed. Check lock-ups, unstaking time, fees and who holds the keys, and start from official sources.
- (guaranteed returns, fixed returns, no risk) Guaranteed or fixed high returns with no risk are a warning sign of a scam.
- (unstake, lock up, lockup) Some staking has a lock-up or unstaking period, so you may have to wait before you can withdraw or sell.

_Keywords: staking, stake, yield, apy, apr, guaranteed returns, lock up, unstake, liquid staking, earn, rewards, passive income_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · STAKING PROMISES

A DM offers "guaranteed 3% daily returns, no risk" if you send crypto to their staking address. What should you think?

A. Great deal, send it
B. Warning sign of a scam: real returns aren't guaranteed
C. Only send a little
D. Ask for a higher rate

Correct answer: B
Explanation: Guaranteed high returns with no risk are a classic scam warning sign. Don't send crypto or sign to 'activate' it.
```

---

## L71: 🛡️ Crypto-stealing malware: cracked software, fake game mods and info stealers

Some malware is built to quietly steal from your computer: saved passwords, browser data, wallet files and login sessions. These programs are often called info stealers.

Common ways they get in:
• Cracked, pirated or "free premium" software, key generators and activators.
• Fake game mods, cheats or "unlock" tools.
• "Free" trading bots, sniper tools or portfolio apps shared as downloads in chats.
• Attachments or download links sent by strangers.

Why it's dangerous for crypto:
• A stealer can copy wallet files or saved seed phrases and passwords.
• It can steal login sessions, which can let someone use an account that's already logged in, even with two-factor login turned on.
• It may run quietly, so you don't notice right away.

How to stay safe:
• Download software only from official sites or official app stores.
• Don't use cracked software, keygens or unknown mods and cheats.
• Keep a separate computer or device for crypto if you can, and don't download random files onto it.
• Keep your system and browser updated, and use reputable security software.
• Log out of important accounts on devices you don't fully trust.

If you think your computer is infected: from a clean device, change important passwords and log out of other sessions. If wallet files or a seed phrase were on the infected computer, treat that wallet as exposed and move funds to a new wallet made on a clean device.

**Try this:** Look at the apps on the computer you use for crypto. Did any come from unofficial download sites, cracks or chat attachments? If yes, plan to remove them.

**Quiz**
1. What does an info stealer do?
   - Speeds up your computer
   - ✅ Quietly steals passwords, wallet files and login sessions
   - Blocks ads
   - Updates your wallet
   - _Info stealers are built to copy passwords, wallet data and sessions from infected computers._
2. Which download is a common way to get a stealer?
   - An official app store update
   - ✅ A cracked "free premium" program or unknown game cheat
   - A bank statement PDF from your bank
   - A photo from family
   - _Cracked software, keygens, fake mods and cheats are common ways stealers spread._
3. Your crypto computer ran a cracked program and you suspect malware. What should you do?
   - Keep using it as normal
   - ✅ From a clean device, change passwords and move funds from wallets that were on it to a new wallet
   - Post your seed for help
   - Just restart
   - _Treat wallets on an infected computer as exposed and move funds to a new wallet made on a clean device._

**FAQ**
- (infostealer, info stealer, stealer) Info stealers are malware that quietly copies passwords, wallet files and login sessions. They often hide in cracked software, fake mods, cheats and unknown downloads.
- (cracked software, pirated, keygen) Cracked or pirated software is a common way stealers spread. Download only from official sites or official app stores.
- (infected computer, malware wallet) If your crypto computer may be infected, use a clean device to change passwords and log out other sessions, and move funds from exposed wallets to a new wallet made on a clean device.

_Keywords: infostealer, info stealer, stealer malware, cracked software, pirated software, game mod, cheat, free download, keygen, session cookie, malware_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · INFO STEALERS

A chat shares a "free premium" cracked trading tool to download. Why is that risky for crypto users?

A. It uses too much disk space
B. Cracked and unofficial downloads often hide malware that steals wallets and passwords
C. It slows the internet
D. It's only risky on phones

Correct answer: B
Explanation: Cracked software and unknown downloads are common ways info stealers spread. Get software only from official sources.
```

---

## L72: 📶 Public Wi-Fi, fake hotspots and shared computers

Public Wi-Fi and shared computers are fine for many things, but they're a weak place to manage crypto.

What can go wrong:
• Fake hotspots: someone sets up a Wi-Fi network with a name like the cafe's or airport's real one. If you join it, your traffic goes through their equipment.
• Fake Wi-Fi login pages: a "connect to Wi-Fi" page asks you to install something, update your browser, or enter a password.
• Shared computers: the next person may see saved passwords, open sessions, or browser history. Some shared machines have malware or keyloggers.

How to stay safe:
• Don't open your wallet, type your seed phrase, or log into exchanges on a shared or public computer.
• Check the exact network name with the staff before joining, and be wary of networks with no password in places that should have one.
• Never install anything a Wi-Fi login page asks for.
• Use your phone's mobile data for crypto when you can.
• If you must use public Wi-Fi, a trusted VPN adds protection, but it doesn't make fake sites or bad downloads safe.
• On any shared device, log out, and don't let the browser save your passwords.

Your home network matters too: keep your router's software updated and change its default admin password.

**Try this:** Look at the Wi-Fi networks near you next time you're out. Notice how easy it would be for two networks to have almost the same name.

**Quiz**
1. Why be careful with public Wi-Fi for crypto?
   - It's slower
   - ✅ Fake hotspots and login pages can trick you, and it's harder to trust the network
   - It costs money
   - It changes your wallet
   - _Fake hotspots and fake login pages are risks on public Wi-Fi. Use mobile data for crypto when you can._
2. A Wi-Fi login page asks you to install a "security update" to connect. What do you do?
   - Install it
   - ✅ Don't install it: Wi-Fi login pages shouldn't need you to install software
   - Install it later
   - Enter your seed phrase
   - _A Wi-Fi page asking you to install something is a warning sign._
3. Should you open your wallet on a library or hotel computer?
   - Yes, it's convenient
   - ✅ No: shared computers can expose sessions and passwords or have malware
   - Only for small amounts
   - Yes, if you use private browsing
   - _Avoid wallets, seed phrases and exchange logins on shared or public computers._

**FAQ**
- (public wifi, public wi-fi, hotspot) Be careful on public Wi-Fi. Check the exact network name with staff, never install anything a Wi-Fi page asks for, and use mobile data for crypto when you can.
- (shared computer, library computer, hotel computer) Don't open your wallet, type your seed phrase or log into exchanges on shared or public computers.
- (vpn) A trusted VPN adds protection on public Wi-Fi, but it doesn't make fake sites or bad downloads safe.

_Keywords: public wifi, public wi-fi, fake hotspot, evil twin, shared computer, library computer, hotel wifi, captive portal, log out, vpn_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · PUBLIC WI-FI

You're at a cafe and a "Wi-Fi login" page asks you to install an update before connecting. What should you do?

A. Install it to get online
B. Don't install it, and use mobile data for anything crypto
C. Enter your wallet password
D. Share it with friends

Correct answer: B
Explanation: Wi-Fi login pages shouldn't need you to install software. Treat it as a warning sign.
```

---

## L73: 🤝 P2P and OTC trades: fake escrow, fake payment screenshots and chargebacks

Sometimes people trade crypto directly with another person, called peer-to-peer (P2P), or through a broker for bigger trades, called OTC. These trades can work, but they have their own scams.

Common tricks:
• Fake escrow or middleman: someone offers to "hold the crypto safely" until payment arrives. The middleman may be the scammer, or working with them.
• Fake payment proof: a buyer sends a screenshot of a payment that was never made, or was later reversed, and pushes you to release the crypto.
• Chargebacks and reversals: some payment methods can be reversed after you send the crypto.
• Impersonation: the person you're chatting with isn't who they claim, or a copied profile pretends to be a trusted trader.
• Pressure: "release now, the payment is coming" or "only today."

How to stay safe:
• Use the escrow built into a reputable P2P platform, not a middleman someone suggests in chat.
• Release crypto only after the money has actually arrived and settled in your own account or wallet. Check the account itself, not a screenshot.
• Keep the chat and payment inside the platform, so there's a record if there's a dispute.
• Prefer payment methods that are hard to reverse, and know the rules of the ones you use.
• If you meet in person, choose a safe public place, bring someone if you can, and don't show large amounts of cash or crypto.

Slow down. A real buyer won't mind you checking.

**Try this:** If you ever use a P2P platform, open its help pages and read how its escrow and dispute process work before your first trade.

**Quiz**
1. In a P2P trade, when should you release the crypto?
   - When the buyer sends a screenshot
   - ✅ Only after the money has actually arrived and settled in your own account
   - When the buyer asks nicely
   - Right away to save time
   - _Screenshots can be faked. Check your own account and release only after payment has settled._
2. Someone in chat offers to be your "middleman" and hold the crypto. What's safer?
   - Use their middleman
   - ✅ Use the escrow built into a reputable P2P platform
   - Send to the buyer directly first
   - Share your seed
   - _A suggested middleman may be the scammer. Use the platform's own escrow._
3. Why do chargebacks matter in P2P trades?
   - They lower fees
   - ✅ Some payments can be reversed after you send the crypto
   - They speed up trades
   - They don't matter
   - _If a payment is reversed after you released the crypto, you can lose both._

**FAQ**
- (p2p, peer to peer, otc) In P2P or OTC trades, use the platform's own escrow, keep chat and payment on the platform, and release crypto only after payment has settled in your own account.
- (payment screenshot, fake payment) A payment screenshot isn't proof. Check your own bank or wallet before releasing crypto.
- (escrow, middleman) Be wary of a middleman suggested in chat. Use the escrow built into a reputable platform.

_Keywords: p2p, peer to peer, otc, escrow, fake escrow, payment screenshot, chargeback, middleman, meet up trade, cash trade_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · P2P TRADES

A P2P buyer sends a screenshot showing they paid and asks you to release the crypto now. What should you do?

A. Release it, the screenshot is proof
B. Check your own account and release only after the money has arrived and settled
C. Release half
D. Ask them for another screenshot

Correct answer: B
Explanation: Screenshots can be faked or payments reversed. Release only after the money has settled in your own account.
```

---

## L74: 🏠 Keep it quiet: privacy and physical safety for crypto holders

Most crypto safety is online, but privacy in the real world matters too. If people know you hold crypto, or where you keep it, that can make you a target for theft.

Things that can reveal more than you think:
• Posting screenshots of big balances, gains or wallet apps.
• Crypto stickers, merch or hardware wallet boxes left in view, or thrown in the trash with labels on.
• Packages from hardware wallet makers or exchanges delivered to your door, or left outside.
• Telling strangers, new online friends or group chats how much you hold.
• Public wallet addresses linked to your real name, which can show your balance to anyone.

How to stay safer:
• Keep your holdings private. You don't need to prove anything to anyone.
• Store hardware wallets and seed phrase backups out of sight, in a secure place.
• Remove labels and shred packaging that shows crypto brands before throwing it out.
• Track deliveries of crypto devices and bring them in promptly.
• Be careful who you tell about travel plans or large holdings.
• If anyone pressures or threatens you about crypto, your safety comes first. Get to safety and contact local police.

Quiet is a security feature.

**Try this:** Look around your home and social media. Is there anything that shows you own crypto or where you keep it, like packaging, stickers or balance screenshots?

**Quiz**
1. Why avoid posting screenshots of big crypto balances?
   - It uses data
   - ✅ It can show others you hold crypto and make you a target
   - It lowers the price
   - It's against the law
   - _Showing off holdings can attract thieves. Keeping it private is safer._
2. What should you do with hardware wallet packaging before throwing it out?
   - Nothing
   - ✅ Remove labels and shred packaging that shows crypto brands
   - Post a photo of it
   - Leave it by the door
   - _Packaging can reveal that crypto devices are in your home._
3. A stranger online asks how much crypto you hold. What's the safe answer?
   - Tell them exactly
   - ✅ Keep it private
   - Send a screenshot
   - Tell them where it's stored
   - _You don't need to share how much you hold or where it's kept._

**FAQ**
- (physical safety, privacy, keep it quiet) Keep your holdings private. Don't post balances, leave crypto packaging in view, or tell strangers how much you hold.
- (packaging, delivery, hardware wallet box) Remove labels and shred packaging that shows crypto brands, and bring in deliveries of crypto devices promptly.
- (threatened, pressure crypto) If anyone pressures or threatens you about crypto, your safety comes first. Get to safety and contact local police.

_Keywords: physical safety, privacy, keep it quiet, don't brag, wrench attack, home security, mail theft, delivery, flex, posting holdings, travel_

**Weekday Safety Quiz**

```
🐱 Cat Safety Quiz · CRYPTO PRIVACY

Which habit best protects your physical safety as a crypto holder?

A. Posting balance screenshots
B. Keeping your holdings private and crypto packaging out of sight
C. Telling new online friends how much you hold
D. Leaving hardware wallet boxes by the door

Correct answer: B
Explanation: Keeping your holdings private makes you less of a target for theft.
```


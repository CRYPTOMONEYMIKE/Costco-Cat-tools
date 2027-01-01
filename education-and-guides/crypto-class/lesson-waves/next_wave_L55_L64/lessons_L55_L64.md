# Costco Cat Crypto Class: next wave L55-L64 (DRAFT)

Written Dec 16 2026. Not yet merged into `lessons.json` (left untouched on purpose). Same schema as `lessons.json` lessons: n, title, keywords, body, try, quiz (3), faq (3), added.
General crypto safety only: no Red Flags, no coin called a scam, no contract addresses, no stats.

To merge later: append the objects in `lessons_L55_L64.json` to `lessons.json` -> lessons, and add 55-64 to meta.order where wanted.

---

## L55: 📦 Hardware wallet checks: tampered boxes and pre-filled seed cards

A hardware wallet keeps your keys offline. But it only protects you if the device and its setup are genuine.

How scammers tamper with them:
• Second-hand or resold devices that were set up (or changed) before they reach you.
• A "recovery sheet" in the box with a seed phrase already printed on it. Whoever printed it can empty that wallet.
• Fake "replacement device" or "security upgrade" parcels that show up unasked.

The big rule: a genuine new hardware wallet creates its OWN seed phrase on the device's screen during setup. You write it down yourself on the blank card. It never comes pre-printed.

How to stay safe:
• Buy from the maker's official store or a reseller listed on the maker's official site.
• Check the box and seals the way the maker's own instructions describe.
• Set it up with the maker's official app, reached from the official site, and update the firmware there.
• Never type the seed phrase into a computer, phone or website. It belongs on paper or metal, and on the device only.
• Ignore any parcel, email or call saying you need to "move" your funds to a new device.

If anything feels off, don't use it. Contact the maker's official support, which you find yourself.

**Try this:** Look up your hardware wallet maker's official list of authorized resellers. Was your device bought from one of them?

**Quiz**
1. Your new hardware wallet arrives with a seed phrase already printed on a card. What do you do?
   - Use it, it saves time
   - ✅ Don't use it: a real device generates its own seed on its screen
   - Type it into the app to check it
   - Post it in support chat
   - _A pre-printed seed means someone else already knows it. Don't put any funds on that wallet._
2. Safest place to buy a hardware wallet?
   - The cheapest marketplace listing
   - A stranger in a DM
   - ✅ The maker's official store or its listed resellers
   - Any auction site
   - _Buying from the maker or an authorized reseller lowers the chance of a tampered device._
3. A parcel arrives with a "replacement device" you never asked for. What's the safe move?
   - Set it up right away
   - Move your funds to it
   - ✅ Don't use it, and check with the maker's official support yourself
   - Enter your seed to test it
   - _Unrequested "replacement" devices are a known trick. Verify with official support you find yourself._

**FAQ**
- (hardware wallet, cold wallet) A hardware wallet keeps your keys offline. Buy it from the maker or an authorized reseller, and set it up so it generates a fresh seed phrase on its own screen.
- (seed card, pre printed, recovery sheet) A real hardware wallet never comes with a seed phrase already printed. If yours did, don't use it and contact the maker's official support.
- (second hand, used hardware wallet, resold) Second-hand hardware wallets are risky because you can't know what was done to them. A new device from an official source is safer.

_Keywords: hardware wallet, cold wallet, ledger, trezor, tampered, seed card, resold, second hand, unboxing, new device_

---

## L56: 🤖 Fake "verify you're human" bots in Telegram and Discord

You join a group and a bot says: "Verify you're human to get in." Some of these "verify" bots are traps.

Two common tricks:
• The phone-and-code trick: a "verification" page asks for your phone number and then the login code Telegram sends you. That code logs THEM into your account. Now they can message your contacts and groups as you.
• The paste-a-command trick: the "captcha" tells you to press some keys and paste something into your computer (like the Run box or a terminal) to "finish verifying." That pastes a hidden command that installs malware, which can steal wallets and passwords.

The rules:
• A real verification is a simple click or a small puzzle inside the app. It never needs your login code, your seed phrase or a wallet connection.
• Never share a login code with anyone or any page. Not support, not a bot, not a friend.
• Never paste anything into Run, PowerShell or a terminal because a website or bot told you to.
• Turn on Telegram's two-step verification (a password on top of the code).

If you already did one of these: log out of other sessions in your Telegram settings, change your password, and scan your computer. If you pasted a command, treat your wallets on that computer as exposed and move your funds to a new wallet made on a clean device.

**Try this:** Open Telegram Settings > Privacy and Security. Check that two-step verification is on, and look at your active sessions.

**Quiz**
1. A "verify" bot page asks for your phone number and the code Telegram just sent you. What is happening?
   - Normal verification
   - ✅ Someone is trying to log into your account
   - A free airdrop
   - A speed test
   - _That login code lets whoever has it sign into your account. Never share it._
2. A "captcha" tells you to paste a command into your computer's Run box. What should you do?
   - Do it, it's a captcha
   - ✅ Close it: real captchas never ask that
   - Paste it into a terminal instead
   - Ask the bot for a shorter command
   - _Pasting commands a site gives you can install malware that steals wallets._
3. What does a real group verification need?
   - Your seed phrase
   - Your login code
   - A wallet connection
   - ✅ Just a simple click or small puzzle in the app
   - _Real verification never needs codes, seeds or wallet connections._

**FAQ**
- (verify bot, verification bot, safeguard) Real verification is a simple tap or puzzle inside Telegram. If a bot sends you to a page that asks for your phone number, login code, seed phrase or a wallet connection, stop.
- (login code, telegram code) Never share a Telegram login code with anyone or any page. It lets them sign in as you. Turn on two-step verification.
- (paste command, powershell, run box) Never paste a command into Run, PowerShell or a terminal because a site or bot told you to. That's how a lot of wallet-stealing malware gets installed.

_Keywords: verify bot, verification, captcha, safeguard, telegram bot, discord bot, verify human, powershell, paste command, log in code_

---

## L57: 💼 Fake job offers and coding tests that hide malware

"We love your profile. Great pay, remote, crypto project. Just finish this quick coding test." Fake job offers are a popular way to get malware onto your computer.

How it usually goes:
• A friendly recruiter contacts you on LinkedIn, X, Telegram or Discord.
• They send a "take-home test" or project to download and run, or ask you to install a special meeting or "assessment" app.
• Running it installs malware that looks for wallet extensions, saved passwords and seed phrases.

Warning signs:
• The offer is great, fast, and comes to you out of nowhere.
• They need you to run their code or install their app on YOUR main computer.
• The company's site, staff and history are hard to confirm, or the recruiter's account is new.
• Pressure: "finish it in the next hour."

How to stay safe:
• Check the company and the recruiter through official channels you find yourself.
• Never run an unknown project on the computer where your wallets live. If you're a developer and must review code, use a separate, clean machine or a throwaway virtual machine with no wallets or logins.
• Never install a "meeting" app from a link in a chat. Use the real app from its official site.
• Real employers never need your seed phrase or wallet access.

**Try this:** Write down where your wallets live (which computer, which browser). Make a rule: no unknown downloads or test projects on that device, ever.

**Quiz**
1. A recruiter asks you to download and run a coding test on your main computer. Biggest risk?
   - You might fail the test
   - ✅ Hidden malware stealing wallets and passwords
   - Slow internet
   - Nothing
   - _Fake coding tests are a known way to deliver wallet-stealing malware._
2. You're a developer and must review a stranger's project. Where?
   - On your main laptop with your wallet
   - ✅ On a separate clean machine or throwaway virtual machine with no wallets
   - On your phone
   - Anywhere, code is safe
   - _Keep unknown code far from the device that holds your wallets and logins._
3. Does a real employer need your seed phrase?
   - Yes, for payroll
   - Only for crypto jobs
   - ✅ Never
   - Only after the interview
   - _No real job ever needs your seed phrase or wallet access._

**FAQ**
- (job offer, recruiter, job scam) Verify the company and recruiter yourself through official channels. Be very careful with surprise offers that need you to download or run something.
- (coding test, take home, repo) Never run a stranger's project on the computer where your wallets live. Use a separate clean machine or a throwaway virtual machine.
- (meeting app, interview app) Only install meeting apps from their official website, never from a link a recruiter sends in chat.

_Keywords: job offer, recruiter, coding test, interview, job scam, take home, repo, github, web3 job, hiring_

---

## L58: ☁️ Cloud backups: why a seed phrase photo isn't safe

"I'll just take a quick photo of my seed phrase, so I don't lose it." That photo may not stay on your phone.

Why digital copies are risky:
• Phones often back up photos, screenshots and notes to the cloud automatically.
• Once it's in the cloud, anyone who gets into that account can find it. That includes phishing, a reused password, or a SIM swap.
• Some malware scans photos and files on a device, looking for text that looks like a seed phrase.
• Old phones, synced laptops and shared family albums can hold copies you forgot about.

Safer backup habits:
• Write your seed phrase on paper, or stamp it in metal. Keep it somewhere safe and private.
• No screenshots, photos, notes apps, emails, chats or cloud documents.
• Consider a second offline copy in a different safe place, in case of fire or flood.

Cleaning up an old digital copy:
• Deleting it is not enough. It may still be in a "recently deleted" folder, in backups, or already copied.
• If your seed phrase was ever saved digitally, the safest fix is to make a brand-new wallet, back it up on paper, and move your funds there.

**Try this:** Search your photos and notes for words like "seed", "recovery" or "phrase". If you find a copy, plan to move to a new wallet.

**Quiz**
1. Why is a screenshot of your seed phrase risky?
   - It's blurry
   - ✅ Phones often back photos up to the cloud, where it can be found
   - It uses storage
   - It isn't risky
   - _Automatic cloud backup can put your seed where an account takeover reveals it._
2. You find an old photo of your seed phrase. What's the safest fix?
   - Delete it and move on
   - ✅ Make a new wallet, back it up on paper, and move your funds
   - Rename the file
   - Move it to another album
   - _Copies may already exist in backups. A fresh wallet is the safe fix._
3. Best way to back up a seed phrase?
   - Email it to yourself
   - Cloud notes
   - ✅ Written on paper or stamped in metal, stored offline
   - A private chat with yourself
   - _Offline backups are much harder to steal remotely._

**FAQ**
- (icloud, google drive, cloud backup) Don't store your seed phrase in any cloud service. Photos, notes and files can sync automatically and be found if the account is broken into.
- (seed photo, screenshot seed) A photo or screenshot of your seed phrase is a digital copy. If it ever existed, the safest fix is a new wallet with a paper backup.
- (deleted seed photo, delete screenshot) Deleting may not remove every copy, since backups and "recently deleted" folders can keep it. Move your funds to a new wallet to be safe.

_Keywords: cloud, icloud, google drive, google photos, screenshot, photo, backup, seed photo, notes app, cloud backup_

---

## L59: 🧩 Browser extensions: hijacked add-ons and fake wallet updates

Your wallet extension lives in your browser, right next to every other extension you've installed. Any of them can become a problem.

How extensions go bad:
• Copycat wallet extensions in the store with the real name and icon.
• A normal extension (a coupon tool, PDF tool, theme) gets sold or hacked, and an update adds code that spies on pages or swaps addresses.
• Fake "wallet update" pop-ups or emails telling you to re-install or "re-sync" your wallet by entering your seed phrase.

The big rule: a real wallet update never asks for your seed phrase. Updates happen through the browser's extension store, not through a pop-up or an email link.

How to stay safe:
• Install your wallet extension only through the link on the wallet maker's official website.
• Keep extensions to the minimum. Remove the ones you don't use.
• Think about using a separate browser profile just for crypto, with only your wallet installed.
• If an extension suddenly asks for new permissions, like "read and change all your data on all websites", stop and check why.

If you entered your seed phrase into a fake update, treat it as stolen: make a new wallet on a clean device and move your funds.

**Try this:** Open your browser's extension page. Remove any extension you don't recognize or don't use, and check that your wallet came from the official site.

**Quiz**
1. A pop-up says your wallet needs an update and asks for your seed phrase. What is it?
   - A normal update
   - ✅ A scam: real updates never ask for your seed
   - A security check
   - A bonus
   - _Wallet updates come through the extension store and never need your seed phrase._
2. Why can an extension you've had for years become risky?
   - It can't
   - ✅ It can be sold or hacked and get a harmful update
   - Extensions expire
   - Only new ones are risky
   - _An old, trusted extension can change owners or be compromised._
3. A simple way to cut extension risk?
   - Install more security extensions
   - ✅ Use a separate browser profile for crypto with only your wallet
   - Disable updates
   - Use any wallet from search results
   - _Fewer extensions near your wallet means fewer chances for one to go bad._

**FAQ**
- (extension, browser extension, add on) Keep extensions to a minimum, install your wallet only from the maker's official site link, and consider a separate browser profile just for crypto.
- (wallet update, fake update, re sync) Real wallet updates come through the browser's extension store. Any update pop-up, email or page that asks for your seed phrase is a scam.
- (new permissions, read and change) If an extension suddenly asks for broad new permissions, stop and check why. Remove it if you're not sure.

_Keywords: extension, browser extension, add on, chrome extension, fake update, wallet update, hijacked extension, plugin, browser_

---

## L60: 🧾 Tax-season phishing: fake CRA and IRS crypto letters

Tax season brings a wave of fake messages about crypto taxes. They use fear ("you owe") or greed ("claim your refund").

What fakes look like:
• A text or email saying you owe tax on crypto and must pay right now or face arrest.
• A "refund" link that asks for your banking details, or a site that asks you to connect your wallet.
• A letter or email asking you to "verify your crypto holdings" by sending your seed phrase or wallet details.
• A caller who wants payment in crypto, gift cards or prepaid cards.

What the real agencies say:
• The CRA and the IRS say they don't ask for payment in gift cards, prepaid cards or cryptocurrency.
• No tax agency needs your seed phrase or private keys, ever.
• Threats of instant arrest are a classic scam sign.

How to stay safe:
• Don't click links in tax messages. Go to the official agency website or your online account yourself, by typing the address.
• If a call worries you, hang up and call the agency back on a number from its official site.
• Keep your own records of your crypto trades, so you know what's real.

This is general safety info, not tax advice. For your own taxes, talk to a qualified tax professional.

**Try this:** Bookmark your country's official tax agency website from a search you typed yourself, and log in there instead of through any link.

**Quiz**
1. A text says you owe crypto tax and must pay in crypto today or be arrested. What is it?
   - Probably real
   - ✅ A classic scam: threats and crypto payment demands
   - A reminder
   - A refund
   - _Real tax agencies don't demand instant payment in crypto under threat of arrest._
2. A "tax office" email asks you to verify holdings by sending your seed phrase. What do you do?
   - Send it
   - ✅ Ignore it: no tax agency needs your seed phrase
   - Send half
   - Reply asking why
   - _Nobody legitimate ever needs your seed phrase._
3. Safest way to check a tax notice?
   - Click the link in the message
   - Call the number in the message
   - ✅ Go to the official site or your account yourself
   - Ask in a random group
   - _Reach the agency on your own, not through the message's link or number._

**FAQ**
- (cra, irs, tax scam) The CRA and IRS say they don't ask for payment in gift cards, prepaid cards or crypto, and no tax agency needs your seed phrase. Check any notice by going to the official site yourself.
- (tax refund, refund link) Don't click refund links in texts or emails. Log in to your official tax account directly to see real refunds.
- (crypto tax advice) This class shares general safety info only. For your own crypto taxes, talk to a qualified tax professional.

_Keywords: cra, irs, tax, tax scam, tax letter, tax refund, tax phishing, audit, tax season, fake tax_

---

## L61: 🪙 Token extensions: permanent delegates, transfer hooks and hidden fees

On Solana, newer tokens can use the Token-2022 program, which adds "extensions". Many are useful. A few can be used against holders, so it helps to know what they do.

Extensions to know:
• Permanent delegate: one address can move or burn tokens from ANY holder's wallet, at any time. Your tokens can be taken without your signature.
• Transfer hook: a separate program runs every time the token moves. It can be harmless, or it can be set up to block selling.
• Transfer fee: a cut is taken on every transfer. It can be small, or high enough to eat most of a trade.
• Default frozen accounts: new holders' accounts start frozen and need the issuer to unfreeze them.

Why it matters: a clean chart doesn't show these. Some honeypots let you buy but not sell because of a hook, a fee or freezing.

How to check:
• Use a scanner such as RugCheck, and look for extensions listed on the token.
• On Solscan, open the token page and check whether it uses Token-2022 and which extensions are on it.
• If you see a permanent delegate, a transfer hook you can't explain, or a big transfer fee, be very careful.
• Test with a tiny buy and sell first if you're unsure.

An extension isn't automatically a scam. It's a power someone holds. Ask who holds it and why.

**Try this:** Open any token's page on a scanner and find out whether it uses Token-2022 extensions. Write down which ones you see.

**Quiz**
1. What can a permanent delegate do?
   - Nothing
   - ✅ Move or burn tokens from any holder's wallet without their signature
   - Only add liquidity
   - Change the logo
   - _It's a strong power, so check who holds it._
2. A token lets you buy but blocks selling. Which extension could be involved?
   - Metadata
   - ✅ A transfer hook
   - Bigger logo
   - Mint revoked
   - _A transfer hook runs on every transfer and can be set up to block sells._
3. Is every token with extensions a scam?
   - Yes
   - ✅ No, but each power should be understood: who holds it and why
   - Only on weekends
   - Only if the chart is red
   - _Extensions are tools. Know what they allow before you buy._

**FAQ**
- (token 2022, token extensions) Token-2022 is a newer Solana token program with optional extensions. Check a token's extensions on a scanner like RugCheck or on its Solscan page before buying.
- (permanent delegate) A permanent delegate can move or burn tokens from any holder's wallet without their signature. Treat it as a big risk unless there's a clear, trusted reason.
- (transfer hook, transfer fee, honeypot) A transfer hook runs code on every transfer and can block sells; a transfer fee takes a cut each time. A tiny test buy and sell can reveal problems.

_Keywords: token 2022, token extensions, permanent delegate, transfer hook, transfer fee, extensions, honeypot, default frozen, token program_

---

## L62: 👥 Multisig: wallets that need more than one key

A normal wallet has one key. Whoever has that key controls everything. A multisig (multi-signature) wallet needs more than one key to approve a transaction.

How it works:
• You set the number of signers and how many must approve. Example: 2-of-3 means any 2 of 3 keys can send funds.
• One stolen key alone can't empty it.
• Losing one key doesn't lock you out, if the others can still approve.

Who it's for:
• Projects and communities holding a shared treasury.
• Families or partners who want shared control.
• Anyone holding larger amounts who wants extra protection.

Good habits:
• Keep each key on a different device, ideally hardware wallets, in different places.
• Don't let one person hold enough keys to approve alone.
• Each signer reads what they're approving. Don't sign just because the others did.
• Write down the setup (signers, threshold, where the backups are) and keep it offline.
• Practice with a small amount first.

For projects: a public multisig treasury, with known signers, is a good trust sign. But check how many keys are needed, and who holds them. A 1-of-1 "multisig" is still one key.

**Try this:** If a project you follow says its treasury is a multisig, look for how many signers there are and how many must approve.

**Quiz**
1. What does 2-of-3 multisig mean?
   - 2 wallets, 3 coins
   - ✅ Any 2 of 3 keys must approve a transaction
   - 3 people, 2 passwords
   - It costs 2 to 3 times more
   - _Any two of the three keys can approve._
2. Why is multisig safer than one key?
   - It's faster
   - ✅ One stolen key alone can't move the funds
   - It hides the balance
   - It has no fees
   - _An attacker needs more than one key._
3. A project says it has a multisig, but it's 1-of-1. What does that mean?
   - Very safe
   - ✅ It's still effectively one key in control
   - Twice as safe
   - It can't send funds
   - _Check the threshold, not just the word "multisig"._

**FAQ**
- (multisig, multi sig) A multisig wallet needs more than one key to approve a transaction, for example 2-of-3. One stolen key alone can't empty it.
- (treasury, team wallet) For a project treasury, a multisig with known, separate signers is a good sign. Check how many approvals are needed and who holds the keys.
- (multisig keys, signers) Keep each multisig key on a different device and in a different place, and make sure no single person holds enough keys to approve alone.

_Keywords: multisig, multi sig, 2 of 3, shared wallet, treasury, signers, team wallet, multisignature_

---

## L63: 💘 Romance and "investment mentor" scams

It often starts with a "wrong number" text, a dating match, or a friendly stranger online. Weeks of nice chats. Then: "I've been making great money on this crypto platform. Let me show you."

How it works:
• They build trust slowly, sometimes over weeks or months.
• They send you to a trading site or app that looks real, and shows big gains.
• You may even withdraw a little at first, so it feels safe.
• When you put in more and try to withdraw, there's suddenly a "tax", "fee" or "unlock deposit" to pay first. The money never comes out.

Warning signs:
• Someone you've never met in person brings up crypto investing.
• They always have a reason not to video call or meet.
• Guaranteed or very steady high returns.
• A platform you can't find in trusted reviews, or that came from their link.
• You have to pay a fee before you can withdraw your own money.

How to stay safe:
• Never invest through a platform or app someone you met online sends you.
• Never send more money to "unlock" a withdrawal.
• Talk to someone you trust before sending money. Scammers ask you to keep it secret.
• If it's happened, stop paying, save the chats, report it to your local police and fraud reporting centre, and beware of "recovery" services (see the recovery scams lesson).

**Try this:** Talk with a friend or family member about this lesson. Agree that you'll check with each other before sending money to anyone met online.

**Quiz**
1. An online friend you've never met shows you big gains on a crypto platform. What's the safe move?
   - Join with a small amount
   - ✅ Don't invest through a platform they send you
   - Ask for their login
   - Send them funds to trade for you
   - _This is the classic setup for an investment scam._
2. A platform says you must pay a fee before you can withdraw. What does that usually mean?
   - Normal banking
   - ✅ A scam: the money likely won't come out
   - A bonus
   - A tax refund
   - _Paying to "unlock" a withdrawal is a major red flag. Stop paying._
3. The person asks you to keep your investing secret from family. Why?
   - Privacy law
   - ✅ So nobody warns you it's a scam
   - It boosts returns
   - It's normal
   - _Secrecy keeps you away from people who'd spot the scam._

**FAQ**
- (romance scam, pig butchering, dating scam) Be very careful when someone you met online brings up crypto investing. Never use a platform or app they send you, and talk to someone you trust first.
- (withdrawal fee, unlock fee, cant withdraw) If a platform demands a fee, tax or deposit before you can withdraw, stop paying. That's a common scam sign. Save the evidence and report it.
- (wrong number, new friend) Friendly "wrong number" texts that turn into investment talk are a known scam pattern. Don't move money for anyone you haven't verified.

_Keywords: romance scam, pig butchering, dating, mentor, investment platform, wrong number, new friend, trading platform, withdrawal fee_

---

## L64: 🗝️ Crypto inheritance: a plan your family can follow

If something happened to you, could your family find and recover your crypto? Without a plan, it can be lost forever. With a careless plan, it can be stolen.

What a simple plan covers:
• A list of what you have: which wallets, which exchanges, roughly what's in them. No seed phrases on this list.
• Where the backups are: "seed phrase backup is in the home safe", for example.
• How to recover: short, plain steps someone non-technical could follow, and the official websites to use.
• Who to trust: a person you name who knows the plan exists.

Things to avoid:
• Don't put your seed phrase in a will. Wills can be read by others, and some become public records.
• Don't email the plan or keep it in the cloud.
• Don't hand anyone a full seed phrase "just in case" while you're still using the wallet.

Helpful extras:
• Exchange accounts: many exchanges have a process for family members after a death. Note which exchanges you use.
• Larger amounts: a multisig with a trusted person, or professional estate advice, can help.
• Review the plan once a year, and after big changes.

This is general safety info, not legal advice. For a will or estate plan, talk to a qualified professional.

**Try this:** Write a one-page list of your wallets and exchanges (no seed phrases), plus where your backups are. Store it somewhere safe and offline.

**Quiz**
1. Should your seed phrase go in your will?
   - Yes, that's the safest
   - ✅ No: wills can be read by others and some become public
   - Only the first 12 words
   - Only if typed
   - _Keep the seed phrase separate and secure. Let the plan say where it is, not what it is._
2. What belongs on your inheritance list?
   - Your full seed phrases
   - ✅ Which wallets and exchanges you use, and where backups are kept
   - Your passwords in plain text
   - Nothing, it's not needed
   - _A good list helps family find things without exposing secrets._
3. How often should you review your plan?
   - Never
   - ✅ About once a year and after big changes
   - Every hour
   - Only after a bull run
   - _Wallets and holdings change, so update the plan._

**FAQ**
- (inheritance, estate, will) Make a simple offline plan: what you hold, where the backups are, how to recover, and who knows the plan exists. Never put your seed phrase in a will.
- (family recover, if something happens) Without a plan, crypto can be lost forever. Name a trusted person, keep clear recovery steps offline, and review them yearly.
- (estate advice, lawyer) This class shares general safety info only. For a will or estate plan, talk to a qualified professional.

_Keywords: inheritance, estate, will, family, if something happens, executor, dead man, legacy, heirs, estate plan_


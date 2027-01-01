---
title: "What Is a Durable Nonce Scam on Solana? Costco Cat ($CCAT)"
seo_title: "What Is a Durable Nonce Scam on Solana? Costco Cat ($CCAT)"
meta_description: "How a durable nonce lets a signed Solana transaction wait for days, how drainers abuse it, and how to check your wallet. Learn with Costco Cat ($CCAT). NFA."
slug: what-is-a-durable-nonce-scam-on-solana-costco-cat
excerpt: "How a durable nonce lets a signed Solana transaction wait for days, how drainers abuse it, and how to check your wallet. Learn with Costco Cat ($CCAT). NFA."
cover_image: 9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg
---

![Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, surrounded by gold coins](https://static.wixstatic.com/media/9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg)

Most Solana transactions have a short life. If a signed transaction doesn't land quickly, it expires and can't be used. A **durable nonce** removes that time limit, so a transaction you signed today can still be sent days or weeks later. 🕰️ Scammers and wallet drainers can abuse that, which is why people call it a "sign now, drain later" trap.

This guide explains what a durable nonce is, how it differs from a normal transaction, how drainers use it, the warning signs, and how to check your wallet on Solscan. It does not predict prices, and it does not tell you what to buy.

Costco Cat ($CCAT) is a community meme coin on Solana and is not affiliated with Costco Wholesale.

## The simple version: explained like you're 13 🧾

Picture a paper check. Normally, a check has a short window, and if nobody cashes it in time, it stops working.

Now picture a check with **no expiry date**. You sign it and hand it over. Nothing happens today, so you forget about it. Weeks later, the person holding it walks into the bank and cashes it whenever they want. 😬

A durable nonce works like that no-expiry check. The signature you gave is still good later, and the person holding the signed transaction picks the moment it goes through.

## Normal blockhash expiry vs a durable nonce

Every normal Solana transaction includes a **recent blockhash**, a value tied to a recent block. The network only accepts that transaction for about **150 slots** after that blockhash, which is usually well under a minute. If it doesn't land in that window, it expires. See [What Is an Expired Solana Transaction? Costco Cat ($CCAT)](https://www.costcocat.com/post/what-is-an-expired-solana-transaction-costco-cat). ✅

A durable nonce transaction swaps that recent blockhash for a value stored in a special on-chain account called a **nonce account**. According to Solana's developer docs:

- A nonce account is owned by the System Program and stores a **nonce authority** (who can advance the nonce), the stored nonce value, and a fee rate.
- A durable nonce transaction must start with an **AdvanceNonceAccount** instruction, signed by the nonce authority.
- The transaction stays valid until the nonce is advanced. When it is processed, the nonce changes, so the same signed transaction can't be used twice.
- If the nonce authority advances the nonce, any transaction signed against the old value stops working.

Durable nonces are a real feature, built for offline signing, hardware wallets, and approvals that take a long time to collect. The problem is not the feature. The problem is a signed transaction that someone else is holding. ⚠️

## How drainers abuse durable nonces

A [wallet drainer](https://www.costcocat.com/post/what-is-a-wallet-drainer-costco-cat) usually wants you to sign something. With a durable nonce, the drainer doesn't have to use your signature right away.

- **Sign a nonce transaction.** A fake claim page, airdrop, mint, or "verify wallet" prompt asks you to approve what looks like a harmless step. Hidden inside is a transaction built on a durable nonce that moves your SOL or tokens, or changes control of your accounts. Because it doesn't expire, the drainer can send it later, when your wallet holds more, or when you've stopped paying attention. 🎣
- **Hand over nonce authority.** A transaction can change who controls a nonce account. If a scammer becomes the nonce authority, you may not be able to cancel a waiting signed transaction yourself by advancing the nonce.
- **Wait for the right moment.** Nothing leaves your wallet at signing time, so the wallet preview may not show a loss. The damage shows up later, when the stored transaction is sent.

The same "sign now, use later" idea was used in a large April 2026 attack on a Solana trading protocol, where signers approved transactions that were submitted later. Everyday wallet users can be targeted with the same trick through fake sites and prompts.

### A related trap: wallet owner takeover

Some drainers also hide a System Program **Assign** instruction, which changes which program owns your wallet account. It moves no SOL at signing time, so a preview can show no balance change. Afterward, another program controls the SOL in that account. A durable nonce can be combined with this kind of hidden instruction, which is why checking who owns your wallet account matters too. 🚨

## Warning signs 👀

Be extra careful if you see any of these:

- A site or DM asks you to "verify," "claim," "sync," or "validate" your wallet, especially with a countdown or a promise of free tokens.
- Your wallet shows a transaction with an **Advance Nonce**, **Initialize Nonce**, or **Authorize Nonce** instruction that you didn't expect.
- A prompt asks you to sign something that shows no balance change, or that you can't read clearly.
- Someone says a signed transaction is "just a signature" and can't do anything later.
- A "support" account offers to fix or recover your wallet if you sign or connect again.

If you didn't start the request, reject it. For more on this habit, read [How to Avoid Signing Unexpected Prompts: Costco Cat ($CCAT)](https://www.costcocat.com/post/how-to-avoid-signing-unexpected-prompts-costco-cat).

## How to check your wallet for nonce accounts on Solscan 🔎

You only need your public wallet address. Never type your seed phrase or private key to check.

1. **Copy your public wallet address** from your own wallet app.
2. **Open it on Solscan.** Paste the address into Solscan's search box and open the account page.
3. **Look through recent transactions.** Open the transactions list and check the instructions in recent transactions for **Advance Nonce**, **Initialize Nonce**, or **Authorize Nonce**. If you see one you don't remember approving, treat it as a warning sign.
4. **Open any nonce account involved.** Click the nonce account address in that transaction. Check who is listed as the nonce authority. If it isn't your wallet, someone else may control that nonce.
5. **Check who owns your wallet account.** On your wallet's account page, the owner should be the System Program. If it shows a different program, your wallet account may have been taken over.
6. **Act if something looks wrong.** Stop signing on that wallet, move any tokens you still control to a new wallet made from a new recovery phrase, and don't trust anyone who DMs you a fix.

Solscan labels can change, so if you can't find a field, look at the instruction names inside each transaction instead.

## Technical details 🧠

For readers who want the deeper mechanics:

- **Nonce account contents.** Solana's docs describe an initialized nonce account as storing the authority pubkey, the durable nonce value (a hash derived from a recent blockhash), and the fee rate from when the nonce was last advanced.
- **Detection.** The runtime treats a transaction as a nonce transaction when its first instruction is the System Program's AdvanceNonceAccount, with the nonce account as the first account and writable.
- **One use per nonce value.** After a nonce transaction is processed, the stored nonce changes, so a transaction signed with the old value can't be submitted again.
- **Failed execution still advances the nonce.** If a nonce transaction passes validation but an instruction fails, the nonce is still advanced and fees are still collected.
- **Cancelling.** Advancing the nonce makes transactions signed against the old value invalid. Only the nonce authority can do that.
- **Future changes.** Solana's docs note that durable nonces may be deprecated in a future release. Until then, they still work, so the safety advice still applies.

## Frequently asked questions

### What is a durable nonce on Solana?
It is a stored value in a nonce account that replaces the recent blockhash in a transaction, so the transaction doesn't expire after about 150 slots and stays valid until the nonce is advanced.

### Why is a durable nonce a scam risk?
Because a signed durable nonce transaction can wait. A drainer can get you to sign one and send it later, after you've forgotten about it.

### Does a wallet preview always show a durable nonce drain?
Not always. Nothing may move at signing time, and some hidden instructions, like owner reassignment, show no balance change. Read the instructions, not just the balance preview.

### Can I cancel a durable nonce transaction I signed?
If you are still the nonce authority, advancing the nonce makes transactions signed against the old value invalid. If someone else controls the nonce authority, you may not be able to.

### Do I need to connect my wallet to check for nonce activity?
No. Solscan only needs your public wallet address. Never share your seed phrase or private key to check.

---

## About Costco Cat ($CCAT)

Costco Cat ($CCAT) is a community meme coin on Solana and is not affiliated with Costco Wholesale. 🐱

Rewards are paid in $COST from the 2% tax paid by balance, plus 15% of supply to holders at bond. Rewards depend on trading activity and are not guaranteed.

Official contract address: `EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`. Official Telegram: [https://t.me/costcopussycat](https://t.me/costcopussycat). 📲

**NFA:** This guide is for educational and safety purposes only and is not financial advice. Always do your own research, and never share your recovery phrase or private key with anyone.

---
title: "What Is a Program Derived Address? Costco Cat ($CCAT)"
seo_title: "What Is a Program Derived Address? Costco Cat ($CCAT)"
meta_description: "A program derived address (PDA) is a Solana address run by a program, not a private key. See why it matters for wallet safety with Costco Cat ($CCAT). NFA."
slug: what-is-a-program-derived-address-costco-cat
excerpt: "A program derived address (PDA) is a Solana address run by a program, not a private key. See why it matters for wallet safety with Costco Cat ($CCAT). NFA."
cover_image: 9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg
---

![Costco Cat ($CCAT) mascot in sunglasses and a red safety vest on a stack of boxes in a Warehouse, surrounded by gold coins](https://static.wixstatic.com/media/9d1798_7328f6b4e18f4ee0938adaa5450e62a9~mv2.jpg)

## The simple version: explained like you're 13 🔐

Picture the lockers at school. Your own locker has a lock that only you can open, because only you know the combination.

Now picture a supply locker that belongs to the school. No student has the key. The locker still holds things, but only the school's own rules decide what goes in or comes out. 🏫

A **program derived address**, or **PDA**, is like that school locker. It is a Solana address that no person holds the key to. A program controls it, and only that program's rules can move what it holds.

This guide explains what a PDA is, where you might see one on Solscan, why you should never send tokens to a PDA someone DMs you, and how to check which program owns an address. It uses Costco Cat ($CCAT) as the example. It does not predict prices, and it is not a safety score.

Costco Cat ($CCAT) is a community meme coin on Solana and is not affiliated with Costco Wholesale.

## What is a program derived address?

Most Solana wallet addresses come with a private key. Whoever holds that key can sign for the address.

A PDA is different. It is worked out from a program's address, called its **program ID**, plus a few chosen values called **seeds**. The result is an address that sits outside the range of normal key addresses, so **no private key exists for it**. To learn what a program ID is, read [What Is a Solana Program ID? Costco Cat ($CCAT) Guide](https://www.costcocat.com/post/what-is-a-solana-program-id-costco-cat). ✅

Because there is no key, nobody can sign for a PDA the normal way. Instead, the program it was derived from can act for it when its own rules allow. That makes PDAs useful for holding funds that a program manages, such as tokens locked in a pool or held in escrow.

A PDA is not a token mint. The official Costco Cat ($CCAT) contract is the mint EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH, which identifies the token itself.

## Where PDAs show up on Solscan 🔎

You may run into PDAs without noticing, because they look like any other long Solana address. Common examples:

- **Associated token accounts.** The token account your wallet normally uses for a given token is a PDA derived from your wallet address, the token program, and the mint. See [What Is an Associated Token Account? Costco Cat ($CCAT)](https://www.costcocat.com/post/what-is-an-associated-token-account-costco-cat).
- **Pool vaults.** A trading pool keeps its tokens in vault accounts that the pool's program controls, so trades follow the program's rules.
- **Escrow accounts.** Some apps hold tokens or SOL in an escrow account run by a program until a trade or deal is finished.

On Solscan, open an address and look at its account details. If the address is a PDA, no private key controls it, and the **Owner** field shows the program that controls the account. 👀

## Why you should never send tokens to a PDA someone DMs you ⚠️

Because a PDA is run by a program, whoever controls that program's settings controls what happens to the funds inside it. If a stranger sends you an address and tells you to send tokens there, you cannot tell from the address alone which program runs it or who set it up.

Watch out for messages like these:

- A "support" account says your tokens must be moved to a "verification," "vault," or "escrow" address.
- Someone promises an airdrop, reward, or unlock if you send tokens or SOL to an address first.
- A DM gives you an address and says it is "safe" because it is a program address or a PDA.

Sending tokens is not something you can undo. If you did not start the request, do not send anything. Official Costco Cat ($CCAT) team members will not DM you an address to send tokens to. 🚨

## How to check which program owns an address

You only need the public address. Never type your seed phrase or private key to check.

1. **Copy the public address** you want to check.
2. **Paste it into Solscan's search box** and open its account page.
3. **Find the Owner field.** It shows the program that controls the account. For a normal wallet, that is the System Program. For a token account, it is a token program. For many PDAs, it is the app's own program.
4. **Check whether the owner is a program you recognize.** If you do not know the program, do not send anything to the address.
5. **Look at recent transactions** to see what the account has been used for. To read what a transaction actually did, see [How to Decode a Solana Transaction: Costco Cat ($CCAT)](https://www.costcocat.com/post/how-to-decode-a-solana-transaction-costco-cat).

Solscan labels can change, so if you cannot find a field, look at the account details and the program names inside each transaction instead.

## Frequently asked questions

### What is a program derived address in simple words?
It is a Solana address that no person holds the key to. It is worked out from a program ID and seeds, and only that program's rules can move what it holds.

### Does a PDA have a private key?
No. A PDA is chosen so that it is not a normal key address, so no private key exists for it. The program it was derived from acts for it instead.

### Is an associated token account a PDA?
Yes. The associated token account your wallet normally uses for a token is a PDA derived from your wallet address, the token program, and the mint.

### Is the official $CCAT contract a PDA?
The official contract is the mint EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH, which identifies the token. Always copy it from costcocat.com or another official Costco Cat ($CCAT) page.

### Should I send tokens to a PDA if someone DMs it to me?
No. You cannot tell from the address alone which program controls it or who set it up, and a transfer cannot be undone. Official team members will not DM you an address to send tokens to.

---

## About Costco Cat ($CCAT)

Costco Cat ($CCAT) is a community meme coin on Solana and is not affiliated with Costco Wholesale. 🐱

Rewards are paid in $COST from the 2% tax paid by balance, plus 15% of supply to holders at bond. Rewards depend on trading activity and are not guaranteed.

Official contract address: `EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`. Official Telegram: [https://t.me/costcopussycat](https://t.me/costcopussycat). 📲

**NFA:** This guide is for educational and safety purposes only and is not financial advice. Always do your own research, and never share your recovery phrase or private key with anyone.

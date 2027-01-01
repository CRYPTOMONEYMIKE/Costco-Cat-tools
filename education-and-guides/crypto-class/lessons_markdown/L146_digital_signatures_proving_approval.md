# L146: ✒️ Digital signatures: how your wallet proves you approved something without revealing your private key

DRAFT, written Dec 16 2026. Nothing posted, uploaded or scheduled.

## 1. Telegram Crypto Class lesson post (11 AM PT Crypto Class topic)

```
📚 Crypto Class #146

✒️ Digital signatures: how your wallet proves you approved something without revealing your private key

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

🧪 Try this: Next time your wallet asks you to approve something, pause and look for three things: which site asked, what the request will do, and whether it is a transaction or a message. Write down what you found, without approving anything you don't understand.

Costco Cat ($CCAT) Crypto Class · Education only. NFA, DYOR. Not affiliated with Costco Wholesale.
```

## 2. Weekday Safety Quiz (10 AM PT weekday Cat Safety Quiz, General chat)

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

## 3. Lesson quiz and FAQ (3 questions + 3 FAQ, same schema as lessons.json)

1. What does a digital signature on a crypto transaction prove?
   A. ✅ That the key holder approved that specific transaction, without revealing the private key
   B. That the transaction can be reversed
   C. That the sender's identity was checked by a bank
   D. That the private key was shared with the network
   Answer: A. A digital signature is made with the private key and proves the key holder approved that specific transaction or message. The private key itself is never revealed.
2. Can someone work out your private key from a digital signature?
   A. Yes, every signature shows the key
   B. Yes, if they know your public address
   C. ✅ No, a signature proves approval without revealing the private key
   D. Only on weekends
   Answer: C. Anyone can check a signature against your public key, but nobody can work out your private key from it.
3. A website asks your wallet to sign a message to prove you control your address. What should you do?
   A. Sign right away, because messages can't do anything
   B. Share your seed phrase instead
   C. Sign it and post the signature publicly
   D. ✅ Read the message first, because some messages can give permissions
   Answer: D. Signed messages can sometimes give permissions. Read any message before signing, and treat it with the same care as a transaction.

**FAQ**
- (digital signature, wallet signature) A digital signature is data made with your private key that proves the key holder approved a specific transaction or message, without revealing the private key.
- (verify signature, public key check) The network checks a signature against your public key. If it matches, the network accepts that the key holder approved it.
- (sign a message, signed message) Wallets can sign plain messages, for example to prove you control an address. Read any message before signing, because some messages can give permissions.

_Keywords: digital signature, signature, sign a transaction, private key signature, public key, verify a signature, prove ownership, wallet signature, signature request, signed message_

## 4. Mike-voiceover video script (lesson body ONLY, no sign-off)

213 words, about 79 s at the clone voice's measured pace (about 2.6-2.8 words/s on L55-L59). Mike's real recorded sign-off is spliced on after the last line. Plain TTS text: `scripts/L146_tts.txt`.

```
Crypto Class, lesson one hundred and forty-six. Digital signatures. How your wallet proves you approved something without revealing your private key.

When you approve a transaction, your wallet creates a digital signature. It is data made with your private key that proves the approval came from the key holder, without showing the private key itself.

How does it fit together? Your private key is the secret. It stays inside your wallet and is never sent with a transaction. Your public address can be shared, so people can send you crypto. When you approve, your wallet uses the private key to sign that specific transaction. The network checks the signature against your public key. If it matches, the network accepts that the key holder approved it.

Why does it matter? Anyone can check a signature, but nobody can work out your private key from it. And a signature you didn't mean to give can still count as approval.

Wallets can also sign a plain message, to prove you control an address. Read any message before you sign it, because some messages can give permissions.

Check what your wallet shows before you approve, and never share your seed phrase.

A digital signature lets you prove approval without giving away the secret that controls your funds.
```

## 5. Scene-by-scene visual cues

| # | Starts at (voice cue) | Visual |
|---|---|---|
| 1 | "Crypto Class..." | Title card: CRYPTO CLASS #146: DIGITAL SIGNATURES, mascot holding a signed approval slip |
| 2 | "When you approve a transaction..." | Wallet pop-up with an APPROVE button |
| 3 | "It is data made with your private key..." | Private key icon inside the wallet making a signature stamp |
| 4 | "How does it fit together..." | Card: HOW IT FITS TOGETHER |
| 5 | "Your private key is the secret..." | Locked box labelled PRIVATE KEY staying inside the wallet |
| 6 | "Your public address can be shared..." | Public address on a card being handed to a friend |
| 7 | "The network checks the signature against your public key..." | Network checking a signature against a public key, green check |
| 8 | "Why does it matter..." | Card: WHY IT MATTERS |
| 9 | "nobody can work out your private key from it..." | Signature shown, private key still hidden behind a lock |
| 10 | "Wallets can also sign a plain message..." | Wallet showing a message signing request |
| 11 | "Check what your wallet shows before you approve..." | Checklist: site, what moves, transaction or message |
| 12 | "A digital signature lets you prove approval..." | Mascot: PROVE APPROVAL, KEEP THE SECRET |
| end | (after last line of body) | Splice Mike's real recorded sign-off clip here. No sign-off text is in the script. |

## 6. YouTube metadata (Costco Cat YouTube, Private until Mike's 👍)

**Title:** Digital Signatures: How Your Wallet Proves You Approved Something | Crypto Class #146

**Description:**
```
When you approve a crypto transaction, your wallet creates a digital signature. Learn how signatures prove approval without revealing your private key, how the network checks them, and why signed messages deserve the same care as transactions.

In this video:
• What a digital signature is
• Private keys, public keys and addresses
• How the network checks a signature
• Signed messages and good habits before you approve

Homework: Next time your wallet asks you to approve something, pause and look for three things: which site asked, what the request will do, and whether it is a transaction or a message. Write down what you found, without approving anything you don't understand.

More beginner lessons: see the "Crypto Class: Beginner Lessons" playlist.

Official links:
Website: https://costcocat.com
X: https://x.com/costcopussycat
Telegram: https://t.me/costcopussycat

Admins never DM you first. Never share your seed phrase.
Not affiliated with Costco Wholesale.
NFA (not financial advice). DYOR.
```

**Tags:** Costco Cat, CCAT, crypto safety, crypto for beginners, crypto class, digital signature, signature, sign a transaction, private key signature, public key

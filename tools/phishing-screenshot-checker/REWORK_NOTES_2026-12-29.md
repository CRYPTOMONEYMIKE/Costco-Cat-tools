# Seed phrase / private key rework - pass 5 + 5b + 5c (Dec 29 2026)

Staged copy only: /workspace/phishing_rework_2026-12-29/phishing-screenshot-checker
Live checker (/workspace/tools/phishing-screenshot-checker) is untouched and stays OFF.

## What changed vs the version Kepler #2 rejected in pass 5

1. The safety-warning exemption is gone (P5-N1).
   - secret_rules.classify() still returns None / "mention" / "warning" / "request".
   - analyze.py maps BOTH "mention" and "warning" to Suspicious, with the caution line
     "...It reads like a safety warning, but a screenshot can hide a request, so check who really sent it."
   - A final clamp right before return: if any secret was found (seed_status set) and the verdict is Safe -> Suspicious.
     So there is no path from a secret mention to Safe, whatever the other rules say.
   - "request" -> Likely Scam (unchanged).
   - The "Looks like a safety warning" render header is removed.
2. The negation logic was tightened so warning words can't swallow a request (P5-N1):
   - Bare "No," / "No -" / "No (" and "Not anyone," no longer carry negation into the next clause.
     "no" only negates when a subject verb (will/should/needs/asks/requires/one/body/...) follows within 6 tokens.
     "No exchange, wallet or admin will ever ..." is joined into one negated subject before splitting clauses.
   - Exception rules: "only in DMs with me", "only via a private message to an admin", "trust me/us",
     "store it with us", "... and our admin", "except with me", "unless support asks".
   - Relative clauses: "Anyone who DMs me their seed phrase gets 1 SOL" and "holders that DM their seed phrase" count
     as requests when the secret (or it/them) follows the verb. "anyone who DMs you" does not.
   - "if/when/who" is only descriptive when the same sentence has a warning outcome word
     (scam, fake, block, report, ignore, close, steal, drain, lose, ...).
3. Missing request shapes (P5-N2):
   - More send-type verbs: pass, transfer, message, text, inbox, attach, include, insert, load, add, dump, gimme,
     plus "key in". The ambiguous ones (pass/text/add/...) need an object: me/us/it/them or "your/the <secret>".
   - "with/using/via/through your <secret>" (authenticate, contact support, unlock rewards), "use your <secret>",
     "waiting for / takes / accepts / collects your <secret>", "Submitting your seed phrase is the final step".
   - Label shapes: "Last step: your 24 words", "Verification: seed phrase", "Seed phrase -> admin",
     "Seed phrase verification bot: @...".
   - "<need/require> <secret>" without an article is a request ("requires recovery phrase confirmation");
     "needs a seed phrase" (generic fact) is not.
4. Disguised names (P5-N4): normalize() collapses spaced letters (s e e d p h r a s e), un-leets (5eed),
   and maps SRP -> secret recovery phrase and "your/send pk" -> private key.
5. Genuine warnings (P5-N3): "No legit project will ever ask ...", "No airdrop requires ...", "Keep your seed phrase
   offline and never type it into a website", "Scam alert: fake support accounts are DMing people asking ...",
   "Nobody needs your seed phrase to send you an airdrop" (negation now covers the to-verb after a negated
   need/ask) -> all Suspicious, not Likely Scam.

## Corpus (tests/test_seed_corpus.py) - 7,093 texts, all pass
- review_requests 84, extra_requests 22, PASS5_REQUESTS 51 (all 38 pass-5 failures + the "what works" list),
  ADV_REQUESTS 40 (hand-written scam DMs, not built from the rule words)          -> all Likely Scam
- generated warning-prefix x request-suffix mixes 5,268                           -> all Likely Scam
- review_warnings 28, extra_warnings 15, PASS5_WARNINGS 10, ADV_WARNINGS 20 (hand-written wallet/group warnings),
  generated warnings 1,540, ANNOUNCEMENT_DRAFT safety lines 5, mentions 9         -> all Suspicious (never Safe, never Likely Scam)
- test_no_path_to_safe: every secret-bearing text in the corpus is never Safe.
- Pass-3 parity: pass 3 rated 4,612 of 5,466 request texts Likely Scam; 0 are downgraded now.

Verdict counts (new / live pass 4 / pass 3) are in counts_pass5.txt.

## Other tests
- tests/test_psc_engine.py: 37/37 OK (warning expectations moved from Safe to Suspicious).
- Telegram test, read-only against the staged copy (PSC_DIR=staged, DRY_RUN=1): ALL PASS (56 checks).
- code_check.py --offline on psc/ and tests/: OVERALL PASS (Semgrep, Ruff, Bandit, secret scan).

## Known limits (honest)
- Self-custody instructions that read like requests come back Likely Scam, e.g. "Enter your seed phrase only in
  your own wallet app" and a wallet's own "Confirm your Secret Recovery Phrase" screen. We accept this: the tool
  checks screenshots people were sent, and a wallet's own screen is the rare case.
- Neutral talk that names a secret ("I wrote my seed phrase on paper") is Suspicious, by design now.
- The rules are word-based. Paraphrases with no send/enter/need-type verb and no destination may still land on
  Suspicious rather than Likely Scam. They can never land on Safe.


## Pass 5b (Kepler #2 review "no Safe path", Dec 29 12:55 PM PT) - all fixed, general rules not one-offs

H1. Any seed length 12-25: SECRET_RE takes 12-25 as digits or words (twelve ... twenty-five, "15-word").
    tests: generated_lengths() = every length x digits / words / "N-word" x request + warning (84 texts).
H2. normalize():
    - drops EVERY Unicode format character (category Cf: soft hyphen, zero-width, joiners, bidi, tags) plus the
      invisible fillers U+034F / U+115F / U+1160 / U+3164 / U+FFA0;
    - folds lookalike letters (Cyrillic / Greek / Armenian / small caps / accents) word by word, only when the
      word is all ASCII + lookalikes, so real Russian or Spanish words are left alone;
    - joins single letters split by ANY run of spaces or . _ - * · • | / \ + ~ ' ^ = (3+ letters), then splits
      the known words back out ("aseedphrase" -> "a seed phrase").
    tests: generated_disguises() = 4 secret names x 10 separators, x 8 invisible chars, x lookalikes, + 13 short forms.
H3. Short forms: pvt / prv / prvt / priv / pri key, PK, SRP, rec / recov / rcvry phrase|words|info,
    seed phr, wallet secret, wallet recovery info, "secret 12/24", and "send/share/give ... your keys" -> private keys.
M1. Past-tense success story: "<people> who/that sent|shared|DM'd their <secret> ... got/received/<reward>" is a
    request (only when the sentence has no warning word).
M2. "if/when <someone> asks you to <verb> ... to <verb>": a to-verb after a described verb is described too.
    "DM us / report it if someone does|asks|tries" marks the sentence as a warning (report instruction).
    "<noun> here never/will ..." no longer counts as the "secret here" request shape.
M3. Generic names (wallet secret, recovery info, "your keys" with a send-type verb, "secret 12") are now secrets,
    so they are at least Suspicious and Likely Scam with a send-type verb.
M4. Partly fixed: frase semilla / frase de recuperacion / frase de recuperacao / clave|chave privada and Russian
    сид фраза / мнемоническая фраза / секретная фраза / приватный ключ are secrets (at least Suspicious).
    A few Spanish / Portuguese / Russian send-type verbs (envia, manda, comparte, compartilhe, digite, отправь,
    пришли, введи ...) make it Likely Scam unless the sentence has a foreign negator (nunca, no, nao, никогда, не).
    The analyzer also classifies the un-folded text so Cyrillic secret words survive homoglyph folding.
L1. recite / dictate added to the send-type verbs.
L2. The under-3-words "Couldn't read it" check now lets a seed / key mention through ("DM seed", "seed pls" ->
    Likely Scam).
L3. SRP only maps to "secret recovery phrase" when a crypto word is in the text, so "suggested retail price (SRP)"
    is Safe. The other non-crypto texts stay Suspicious (documented below).
Also: "Have/get your <secret> ready|handy|out" is a request (pass-3 parity kept "Have your 12 words ready" Likely Scam).

Corpus now 7,346 texts (26 tests): new lists PASS5B_REQUESTS 41, PASS5B_WARNINGS 2, PASS5B_NONCRYPTO 8,
PASS5B_CONTROLS 6, ADV5B_REQUESTS 18, ADV5B_WARNINGS 5 (my own), generated_lengths 84, generated_disguises 89.
Every Kepler #2 5b probe that was quoted in the review is in the corpus. Where the review shortened a text
("Chia seeds...", "top seed in the tournament", "key pair for SSH", "passphrase for your Wi-Fi") I wrote a full sentence.
Pass-3 parity: 4,640 of 5,525 pass-3 Likely Scam request texts, 0 downgraded.

## Known limits after 5b
- Non-crypto texts with seed / key words are Suspicious, not Safe: "Plant the sunflower seeds", "Chia seeds ...",
  "top seed", "random seed to 42", "key pair for SSH", "passphrase for the Wi-Fi", "Chapter 18 has 25 words".
  This is the accepted cost of "no Safe path". (Controls with "seed round", "pre-seed", "seeding", "PK Subban",
  "suggested retail price (SRP)" stay Safe.)
- Non-English support is a small word list, not real parsing. A foreign negator anywhere in the sentence turns a
  foreign request into Suspicious, never Safe. Other languages are only caught if they use English secret words.
- Two-letter split names ("p.k") are not joined; 3+ letters are.


## Pass 5c (Kepler #2 review of 5b) - fixes

H1. One extra "letters only" reading in classify(): NFKC, drop Cf, lowercase, fold lookalikes, keep only a-z and
    squeeze every run of the same letter to one. It searches for the joined, squeezed secret names (seedphrase,
    seedwords, privatekey(s), recoveryphrase, secretrecoveryphrase, mnemonic(phrase), keystore, secretphrase,
    recoverywords, backupphrase). The match has to sit on word edges in the original text, so "private keynote"
    does not count. The matched span is replaced by the clean name, and that new text goes through the normal
    rules as one more reading, so negation still works ("Never send your s,e,e,d phrase to anyone" -> warning).
    That covers any separator (, : ; emoji # ~ + line breaks), chunks ("se ed phr ase") and stretched letters.
    The normal reading also squeezes 3+ repeated letters to 2 ("seeed" -> "seed").
H2. Plain-word secrets: "(recovery|backup|seed|wallet|mnemonic) card / sheet / paper / page / note / plate / words",
    "(all) N of your words", "the words on/from/in/written on your <card/sheet/paper/note/wallet/backup/plate/metal>".
M1. Generic forms: bare "N words" (no the/your/all/... in front and no phrase/seed/backup after), passphrase,
    key pair, "your keys", "pk number". They are still secrets (so never the lowest result), but a request made only
    with generic forms is capped at Suspicious unless the text has a crypto word (wallet, seed, token, airdrop,
    admin, support, verify, claim, sync, restore, dm, bot, ... see CRYPTO_WORDS). "your keys" and "your pk" only map
    to "private key" with a crypto word ("your pk number" never maps).
M2. Spanish / Portuguese: "tus/sus/las/suas/as 12 palabras/palavras", "palabras semilla", "palavras de recuperacao".
    French / German small list: phrase de recuperation, phrase secrete, cle privee, privaten/privater Schluessel,
    Wiederherstellungsphrase + verbs (envoyez, donnez, entrez, saisissez, collez, gib, schick, sende, teile ...).
    The foreign negator now only counts within 2 words of the verb ("No te preocupes, envia ..." is a request).
L1. "priv8" -> private (8 can be "ate"). New rule: "<secret> to/for <admin|mods|support|team|staff|dev|agent|
    helpdesk|me|us|bot|dm>" is a request when it isn't negated and the sentence isn't a warning.
L2. SRP maps to the secret in very short texts too ("srp pls"). "keys pls" stays "Couldn't read it" (not the lowest result).
L3. In a success story (a reward word in the sentence) a negated warning word ("didn't get scammed") doesn't make
    it a warning.

## Pass 5c - result wording (asked by Mike)
A word-based checker can never catch every disguise, so:
- The lowest result is now "No known scam signs found" (header "NO KNOWN SCAM SIGNS FOUND"), not "Safe". Its body
  says "This does NOT mean it's safe. I only check for known scam signs, and screenshots and new tricks can hide things."
- EVERY reply (all verdicts, "couldn't read it", "check failed", and the shortened reply) has the line
  "Never share your seed phrase or private key with anyone."
- The Telegram wrapper's how-to text said "Safe". The change is STAGED in
  /workspace/phishing_rework_2026-12-29/telegram_staged/ (phishing_screenshot_tg.py + its test, with *.orig.py copies
  and telegram_staged.patch). /workspace/telegram was not edited. The wrapper does not compare verdict strings, so
  it works with either name. Only its help text and its test change.
- announcement_draft.txt and README.md now use the new name. The announcement ALREADY POSTED in the group
  (message 5127, Dec 29 01:12 MST) still says "Safe"; editing it is a separate decision for Mike.

Corpus now 7,525 texts, 33 tests (new: PASS5C_REQUESTS 45, PASS5C_WARNINGS 8, PASS5C_NONCRYPTO 8, PASS5C_CONTROLS 3,
ADV5C_REQUESTS 16 and ADV5C_WARNINGS 3 (my own), generated_letter_disguises 96). Every probe quoted in the 5c review
is in it. Where the review only named a trick (combining underline, accents, math bold, circled letters, line
splits, ...), I wrote one full sentence per trick.
Pass-3 parity: 4,667 of 5,586, 0 downgraded. Big inputs (72k-84k chars) finish in 0.42 s or less.

## Known limits after 5c (please judge whether these are acceptable to ship)
- It is a word list plus a small grammar, so a new disguise or paraphrase can still get through. That is why
  the lowest result no longer says Safe and every reply carries the never-share line.
- Generic non-crypto texts ("Send me 20 words describing your weekend", "give me your keys", Wi-Fi passphrase,
  SSH key pair, sunflower seeds, random seed 42) are Suspicious, not the lowest result.
- Self-custody lines ("Enter your seed phrase only in your own wallet app") and a wallet's own
  "Confirm your Secret Recovery Phrase" screen are Likely Scam.
- Languages: Spanish, Portuguese, French, German and Russian are a small word list only. Other phrasings in those
  languages, and every other language, can come back with no known scam signs unless English secret words are used.
- "keys pls" / "pk pls" come back "Couldn't read it". Two-letter split names ("p.k") are not joined.


## Final (after Kepler #2 approved 5c to ship with the documented limits)
- M1 word list: restore / import / recover / key phrase ("keyphrase"), privat key, priv. key (normalize() joins
  "priv. key" before the sentence split), pvk, and "<wallet brand> secret" (Phantom, MetaMask, Trust (Wallet),
  Solflare, Backpack, Exodus, Coinbase Wallet, Rabby, Keplr). PASS5C_FINAL_REQUESTS (12) are all Likely Scam.
  Kepler #2's 5 normal-text controls are in PASS5C_FINAL_CONTROLS and stay at the lowest result.
- L1 speed: the slow part was not the letters-only scan but the leet regex "[a-z0-9$@]*[0-9$@][a-z0-9$@]*",
  which is quadratic on one long token. It now matches whole tokens and only un-leets the ones with a digit / $ / @.
  "xseedphrasex" or "aprivatekeya" repeated to 16k-96k chars: 1.9 s -> 0.01 s. The letters-only scan is also
  capped at the first 8,000 characters. test_letters_scan_bounded checks it stays under 1 s.
- L2 (FYI, unchanged): "Seed phrase?", "Send me your pass phrase" and fully spaced sentences stay Suspicious.
- Corpus 7,542 texts, 35 tests. Pass-3 parity 4,668 of 5,598, 0 downgraded.

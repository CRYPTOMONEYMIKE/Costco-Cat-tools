# Costco Cat ($CCAT): SEO target search terms
Research run: Sat Oct 24, 2026, 6:47–7:31 PM PDT. Read-only; nothing on costcocat.com was changed.
Every cell below comes from data pulled in this run. Anything that couldn't be pulled is marked **NOT MEASURED**.

## Sources (all raw files in /workspace/wix/kw/)
| Data | Source | When (PDT) | Raw file |
|---|---|---|---|
| Autocomplete (demand evidence) | Google `suggestqueries.google.com` (web + `ds=yt` YouTube), Bing `api.bing.com/osjson.aspx`, DuckDuckGo `duckduckgo.com/ac` | Oct 24, 6:47 PM and 6:49 PM | ac1.json (57 seeds), ac2.json (30 seeds) |
| Web rankings (top 10) | DuckDuckGo HTML results (`html.duckduckgo.com/html`, region us-en, ads removed) | Oct 24, 7:02–7:31 PM | serp.json |
| YouTube rankings | youtube.com/results (hl=en, gl=US), parsed ytInitialData | Oct 24, 7:02 PM | yt.json |
| Ownership check | YouTube oEmbed: video PgZAdoz_Ysk = channel "EARLY 4LPH4" (@EARLY4LPH4) | Oct 24 | (curl output) |
| Existing site data | /workspace/wix/seo_sweeps.md (sweeps from Oct 23 and Oct 24) | Oct 23–24 | |

**Couldn't be measured, and why:**
- **Google web rankings:** google.com/search returns an empty page to scripted fetches.
- **Search Console:** no connector and no exports in /workspace/wix/.
- **Search volumes:** no free source returns numbers. Autocomplete only shows that a query exists, not how big it is.
- **Brave Search:** HTTP 429 rate-limit.
- **Bing result pages:** fetched results ignored most of the query words (for example, "what does publicly named dev mean in crypto" returned dictionary pages for "does"), so they were discarded as unreliable.
- **DuckDuckGo bot challenge:** DDG showed a challenge for 7 terms. I did not solve it, and those terms are marked NOT MEASURED.
- **Engine caveat:** DDG rankings are mostly built on Bing's index. Google rankings may differ.

**How to read the autocomplete column:**
- **"suggested":** the engine offered the term when a shorter seed was typed. This is the strongest evidence.
- **"echo":** the engine returned the typed query itself as a suggestion. This is weaker, but engines only echo queries they know.
- **"none":** no engine returned it.

## Classification key
- **ALREADY WINNING:** our site or socials hold positions 1–3 on DDG.
- **WINNABLE SOON:** there is demand evidence, and small sites or channels already hold top-10 spots, or we're already at positions 4–10.
- **LONG SHOT:** the top 10 is all big aggregators, exchanges or media (CoinGecko, CoinMarketCap, Binance, Forbes, Kraken and so on), or the searcher wants something else.
- **NO DEMAND EVIDENCE:** no autocomplete on any engine.

## Master table
"Ours" means costcocat.com, x.com/CostcoPussyCat, x.com/early4lph4, YouTube @EARLY4LPH4, or the Early4lph4 Instagram. "DDG top 10" lists the domains in rank order.

### Brand terms
| Term | Autocomplete | DDG top 10 (domains, in order) | Ours in DDG top 10 | Competitors | Class |
|---|---|---|---|---|---|
| costco cat coin | none (all four engines complete "costco cat" to catering, cat food, cat trees and so on) | costcocat.com, costcocat.com/blog, binance, catcoin.io (only 4 results returned) | **#1 home, #2 blog** | weak | **ALREADY WINNING**, but no demand evidence |
| costco cat crypto | none | costcocat.com, costcocat.com post, x.com/early4lph4, coingecko, youtube (ours), x.com/early4lph4, CMC, CMC, bitmart, binance | **#1, #2, #3 (X), #5 (YouTube PgZAdoz_Ysk), #6 (X)** | mixed | **ALREADY WINNING**, but no demand evidence |
| costco cat token | none | costcocat.com, customerservice.costco.com, binance, hub.costco.com, coingecko, facebook, costcocat.com/blog, coingecko, crypto.com | **#1, #7** | Costco's own pages appear | **ALREADY WINNING**, but no demand evidence |
| costco cat meme coin | none | costcocat.com, costcocat.com/blog, CMC, coingecko (Costco stonks), coingecko (cat-themed category), mrnasdog, reddit, coingecko, x trending, instagram | **#1, #2** | weak | **ALREADY WINNING**, but no demand evidence |
| costco cat ccat | none | costcocat.com, youtube (ours, PgZAdoz_Ysk), instagram reel De4x9sPE0jF ("Early4lph4 AKA $CCAT"), x.com/early4lph4, sameday.costco.com, x.com/CostcoPussyCat, costcocat.com/blog, facebook | **#1, #2, #3, #4, #6, #7** | none | **ALREADY WINNING** |
| costco cat solana | none | costcocat.com, instagram reel (ours), coingecko SOLCAT, x.com/CostcoPussyCat, CMC, coinbase, solanacompass, solanatracker, solcat.co | **#1, #2 (IG), #4 (X)** | weak | **ALREADY WINNING** |
| costco pussy cat | none | x.com/CostcoPussyCat ×7, solscan (our CA) | **#1–#7 plus solscan #8** | none | **ALREADY WINNING** (X only; the site isn't in the top 10) |
| ccat meme coin | none | coingecko, CMC, cryptonews, CMC, kraken, sharpe.ai, coincat.world, coingecko, **costcocat.com**, catcoin.com | **#9** | big aggregators | **WINNABLE SOON** (already on page 1) |
| ccat coin | Google echo (+ "ccat coinbase") | NOT MEASURED (DDG challenge) | NOT MEASURED | – | NOT MEASURED |
| ccat crypto | Google echo | CMC, crypto.com, CMC, binance, apespace, htx, coindesk, crypto.com, okx, coincat.world | none | big. Another token, "Crypto Cat (CCAT)", is listed on CoinMarketCap and BitMart | **LONG SHOT** (name collision) |
| ccat token | none | binance, CMC, CMC, coingecko, coingecko, coinbase, crypto.com, geckoterminal, livecoinwatch, github | none | big | **LONG SHOT** |
| ccat solana | none | NOT MEASURED | NOT MEASURED | – | **NO DEMAND EVIDENCE** |
| $ccat | all four engines return it, but every suggestion is the CCAT aptitude exam ("ccat test", "ccat exam date 2026") | ccat.us, criteriacorp, coostransit, prepopedia, … (all about the exam or other organisations) | none | exam-prep sites | **LONG SHOT** (wrong intent) |

### Costco-word terms (trademark caution)
| Term | Autocomplete | DDG top 10 | Ours | Competitors | Class |
|---|---|---|---|---|---|
| costco meme coin | Google echo (+ "costco hot dog meme coin") | coingecko Costco stonks, CMC Costco Hot Dog, livecoinwatch, dexscreener, x trending, coingecko, **costcocat.com**, plings, coinpaprika, decrypt | **#7** | Costco Hot Dog token pages and aggregators | **WINNABLE SOON**, with trademark caution |
| costco crypto coin | Google suggested (from "costco crypto") | CMC Costco Hot Dog, x trending, livecoinwatch, coingecko, crypto.com "Costco Wholesale Corporation", coingecko COST Robinhood token, thecoinomist, plings, coingecko xStock | none | big; the searcher means Costco's own or tokenised stock | **LONG SHOT**. Don't target: it implies an official Costco coin |

### Category terms
| Term | Autocomplete | DDG top 10 | Ours | Competitors | Class |
|---|---|---|---|---|---|
| embercurve / embercurve coin / token / solana / launchpad / ember curve crypto | Google suggested 8 completions for "embercurve" (crypto, coin, token, price, launchpad, chart, solana, news). Bing and DDG: none | "embercurve": embercurve.fun, coingecko, x, embercurve.fun, embercurve.net, embercurve.shop, arkm, gate, distribution-embercurve.com, onetouchinvest. The token/solana/launchpad variants add jup.ag, coincodex, solanacompass, cryptorank, tokens-embercurve.com, embercurves.fun, emberpad.fun | none | **small and look-alike domains hold several spots** | **WINNABLE SOON** |
| cat meme coin solana | Google suggested (from "cat meme coin") | CMC, CMC, catcoin.com, coingecko, coingecko, mexc, **catesolana.com**, **cate.meme**, cryptonews, **shironeko.gg** | none | single-coin project sites hold #7, #8, #10 | **WINNABLE SOON** |
| solana cat meme coin | Google suggested | coingecko, CMC, CMC, catcoin.com, coingecko, mexc, catesolana.com, cryptonews, knowyourmeme, **solanacat.life** | none | single-coin sites hold #7 and #10 | **WINNABLE SOON** |
| solana cat coin | Google echo | coingecko, CMC, CMC, geckoterminal, coingecko, catcoin.com, livecoinwatch, solcat.co, opensea, bitget | none | mostly big | **LONG SHOT** |
| cat meme coin | all four engines | coingecko, CMC, CMC, cryptonews, kraken, coingecko, binance, sharpe.ai, catcoin.com, catcoin.io | none | big | **LONG SHOT** |
| cat crypto coin | all four engines | CMC, CMC, coingecko, forbes, coingecko, binance, cryptonews, catcoin.io, coincodex, forbes | none | big | **LONG SHOT** |
| cat meme coins list / cat themed crypto coins / new cat crypto coin | Google suggested | coingecko, CMC, cryptonews, forbes, kraken, cryptoslate, coingape, tangem, bitget, coindesk | none | big | **LONG SHOT** |
| solana rewards token | Google echo + YouTube echo | solana.com, CMC, solreward.com, solana.com, stakingrewards, sol-incinerator, cryptotoolbox, jup.ag, solflare, github | none | mixed; solreward.com and sol-incinerator are rent-reclaim tools, a different intent | **LONG SHOT on web**; see the YouTube table |
| solana reward token | Google echo (YouTube: "solana token reward") | solreward.com, CMC, solana.com, sol-incinerator, solana.com, solreward.vercel.app, stakingrewards, jup.ag, soltokenlab, github | none | mixed, different intent | **LONG SHOT on web** |
| solana reflection token | Google suggested (as "solana reflection token") | sol-incinerator, stakepoint.app, solanacompass, solanacompass, reflection.click, github, stakepoint, sol-incinerator, dexsharp, solana.stackexchange | none | small tool sites | **WINNABLE SOON**, but only if "reflection" accurately describes how $COST rewards are paid. Check with Mike first |
| meme coin rewards | Google echo (+ "meme coin creator rewards") | NOT MEASURED | – | – | NOT MEASURED |
| meme coin holder rewards | none | forbes ($TRUMP), news.bitcoin.com, memecoinist (pump.fun holder rewards), insumermodel blog, airdropalert, htx, **moneycatmeme.com** ("Money Cat: The Holder Rewards Era"), beincrypto, x, cbsnews | none | news plus one small cat holder-rewards coin at #7 | **NO DEMAND EVIDENCE** (beatable SERP, but nobody autocompletes it) |
| solana tax token / token-2022 transfer fee | Google echo / suggested | smithii, tokentoolbox, solatify, createmycoin, quicknode, solana.com and others (token-creator tools) | none | tool sites; the searcher wants to create a token | **LONG SHOT** (intent mismatch) |
| what does publicly named dev mean in crypto | Google suggested (from "publicly named dev"); also "publicly named dev meaning" | NOT MEASURED (DDG challenge) | – | – | Demand: yes. Competition: **NOT MEASURED** |
| publicly named developer | Google echo | steamcommunity ×2, wikipedia ×2, gamerant, rockpapershotgun, gate, reddit, inverse, gate | none | gaming news (the Webfishing developer story) | **LONG SHOT** (wrong intent) |
| publicly named dev meme coin | none | gate.com blog, reddit, x posts, CMC "Publicly Named" token, youtube, x, facebook ×2, bmic.ai listicle, binance square | none | weak (posts, listicles) | **NO DEMAND EVIDENCE** (beatable SERP) |
| how to buy solana meme coins on phantom | Google + YouTube suggested | mexc, phantom.com, youtube ×2, investor.org, coinbureau, oneunitacademy, shironeko.gg, bybit, tradersunion | none | big (Phantom, exchanges) | **LONG SHOT** |
| how to buy meme coins on solana | Google + YouTube suggested | tradersunion, mexc, zerion, phantom, dextools, gate, coin360, madeonsol, coinbureau, bitdegree | none | big | **LONG SHOT** |
| check if meme coin is safe / rug pull check solana | Google suggested / echo | gate, gmgn, fomo.family, safuscan, tokensniffer, dappradar, solanatracker / rugcheck.xyz, rug.tools, memecheck | none | checker tools | **LONG SHOT** (tool intent) |
| how to spot a rug pull meme coin | Google + YouTube suggested | NOT MEASURED | – | – | NOT MEASURED on web; see the YouTube table |
| legit meme coins / meme coin with utility | Google suggested / echo | cryptonews, dappradar, gate, coinranking, 99bitcoins, investopedia, coingecko, binance | none | big | **LONG SHOT** |
| bonding curve solana | Google echo (+ "solana bonding curve github") | bybit, jetforge, github, gate, madeonsol, github, madeonsol, binance, chaotic.markets, airdropalert | none | mid to big | **LONG SHOT** |
| solana contract address checker | Google suggested | NOT MEASURED | – | – | NOT MEASURED |
| warehouse cat coin / holder rewards crypto / meme coin passive income / publicly named meme coin | none | (warehouse cat coin: NOT MEASURED) | – | – | **NO DEMAND EVIDENCE** |

### YouTube results (youtube.com search, Oct 24, 7:02 PM PDT)
| Query | Autocomplete (YouTube) | Who ranks (views of the top results) | Ours | Class |
|---|---|---|---|---|
| costco cat coin | none | Costco shopping and gold videos plus one CATCOIN video. **EARLY 4LPH4 at #5** ("Earn Costco stock for holding $CCAT…", 2 views) | **#5** | **ALREADY WINNING** (low competition) |
| costco cat crypto | none | small cat-coin channels (85–8.5k views). **EARLY 4LPH4 at #2 and #10** | **#2, #10** | **ALREADY WINNING** |
| costco cat meme coin | none | cat-coin shills, 104–8.9k views | none | **WINNABLE SOON** |
| embercurve | none | CRYPTO VIDEOZ 956, KatochXcrypto 1,256, TrendBits 60, Crypto Finance 205 (all EmberCurve-specific); the rest are general "pay you to hold" videos (656–13k) | none | **WINNABLE SOON** (the direct EmberCurve videos are small) |
| cat meme coin solana / solana cat meme coin | none | 166–14k views; mostly small channels (CRYPTO VIDEOZ, Gossipator, Lamedo) | none | **WINNABLE SOON** |
| solana rewards token | YouTube echo | **#1 is Crypto Pandas, "NEW Solana Rewards Token $NOSHITS Rewards in USDC", 916 views, 11d**; the rest are generic Solana or staking videos | none | **WINNABLE SOON** (the exact-intent competitor is small) |
| cat meme coin / cat crypto coin / ccat coin | yes / yes / none | 104–51k views (Coin Bureau 51k); mostly small shill channels | none | WINNABLE SOON to LONG SHOT |
| how to spot a rug pull meme coin | yes | 1.7k–51k views | none | LONG SHOT |
| how to buy solana meme coins on phantom | yes | 1.7k–657k views (Baird Business 657k, Posty 260k) | none | LONG SHOT |
| how to find legit meme coins / safe meme coin | yes | 17k–517k views (Crypto Vic, Alex Choi, Jesse Eckel) | none | LONG SHOT |
| publicly named dev | none crypto-related (YouTube suggests "webfishing dev publicly named") | gaming drama, 400–900k views | none | LONG SHOT (wrong intent) |

## What we already win (measured)
- **Web (DDG):**
  - costcocat.com is #1 for costco cat coin, crypto, token, meme coin, ccat and solana.
  - It's #7 for "costco meme coin" and #9 for "ccat meme coin".
- **X:**
  - @CostcoPussyCat holds #1–#7 for "costco pussy cat".
  - @early4lph4 posts rank #3 and #6 for "costco cat crypto" and #4 for "costco cat ccat".
- **YouTube:**
  - Video PgZAdoz_Ysk ("Meet the publicly named dev…") ranks on DDG web at #5 for "costco cat crypto" and #2 for "costco cat ccat".
  - On YouTube search, @EARLY4LPH4 is #5 for "costco cat coin" and #2 and #10 for "costco cat crypto".
- **Instagram:** reel De4x9sPE0jF ("How to buy Costco Cat ($CCAT) on Solana") ranks on DDG web at #2 for "costco cat solana" and #3 for "costco cat ccat". So Instagram reels do get indexed.
- **Caveat:** no engine autocompletes any "costco cat …" crypto phrase yet. These wins are real, but there's no measured demand behind them yet.

## Split: who targets what
**Website (Kepler #1: pages and blog posts)**
1. **EmberCurve:** blog post #4 (already planned in seo_sweeps.md). Phrases: "EmberCurve token", "EmberCurve Solana", "EmberCurve launchpad". Use only facts from the Ember page. Several look-alike domains rank (embercurve.net, embercurve.shop, distribution-embercurve.com, tokens-embercurve.com, embercurves.fun). The post could warn readers to use only the official link. Whether those domains are malicious was not verified.
2. **Solana cat meme coins:** a page or post for "cat meme coin solana" and "solana cat meme coin". Single-coin sites (catesolana.com, cate.meme, shironeko.gg, solanacat.life) already hold #7–#10.
3. **"ccat meme coin" / "costco meme coin":** we're on page 1 at #9 and #7. Strengthen with "Costco Cat ($CCAT) meme coin" wording and the not-affiliated line. Never "Costco" alone.
4. **"What does publicly named dev mean in crypto":** an explainer post. Demand is shown in Google autocomplete, but the SERP is NOT MEASURED.
5. **"Solana reflection token":** only if Mike confirms the term is accurate for how $COST rewards are paid.

**YouTube / Instagram (Kepler #2)**
1. EmberCurve explainer video: the direct competitors have 60–1,256 views.
2. Solana cat meme coin video: the competitors are small shill channels.
3. "Solana rewards token" video: the #1 exact-intent result has 916 views.
4. Keep the "Costco Cat ($CCAT)" words in titles. Brand-term YouTube and Instagram results already rank on web search.
5. Skip the "how to buy on Phantom", "legit meme coins" and "safe meme coin" tutorials. The incumbents have 100k–650k views.

## Not worth targeting (data says so)
- **"$ccat" / "ccat" alone:** autocomplete and the SERP are the CCAT aptitude exam.
- **"ccat crypto" / "ccat token":** another token, "Crypto Cat (CCAT)", holds CoinMarketCap and BitMart spots. Always pair CCAT with "Costco Cat".
- **"costco crypto coin" and any Costco-alone phrase:** the searcher means Costco or Costco tokenised stock, and targeting it implies affiliation.
- **Big generic cat-coin lists, Phantom how-tos and rug checkers:** big aggregators and tools dominate them.

## Trademark caution (applies to all of the above)
- Never target "Costco" alone or imply affiliation. Always write "Costco Cat ($CCAT)", plus the not-affiliated line.
- Say "Warehouse", never "Kirkland". No price predictions.
- One observation from the pulled data: our YouTube title "💳Earn Costco stock for holding 🪙$CCAT" names Costco stock directly. Mike may want to check that against his own wording rules.

## Next refresh ideas (not done)
- Re-pull the 7 NOT MEASURED terms when DDG stops challenging.
- Get Google rankings through Search Console once it's connected (that needs Mike).
- Re-run the autocomplete weekly to see whether any "costco cat" crypto phrase starts appearing.

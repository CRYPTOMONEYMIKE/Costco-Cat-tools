/* Costco Cat Safety Escape Room (#8) - fully client-side, no external APIs.
   Plain-English explanations first (about a 13-year-old level), then a
   "Deeper Technical Breakdown" under each one. */
(function () {
  "use strict";

  var OFFICIAL_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";
  var BOT = "@CostcopussycatCCAT_bot";
  var TOTAL = 6;

  var TOOLS = [
    ["/check", "full safety scan of a coin"],
    ["/dev", "the creator's track record"],
    ["/twins", "find copycat coins with the same name"],
    ["/link", "check a website before you connect"],
    ["/wallet", "wallet health check (public address only)"],
    ["/bundle", "see who bought first at launch"],
    ["/watch", "private DM alerts on a token"]
  ];

  var ROOMS = [
    {
      id: 1,
      emoji: "🎁",
      title: "The \"Free Airdrop\" DM",
      scene: "You get a DM on Telegram from an account called \"Costco Cat Giveaways ✅\". It says:",
      mock: "🎉 CONGRATS! You were picked for the $CCAT holder airdrop: 5,000 $CCAT is waiting for you!\n👉 Claim here: ccat-airdrop-claim.xyz/claim\n⏰ Offer ends in 10 minutes!",
      mockKind: "dm",
      question: "What do you do?",
      choices: [
        { key: "A", text: "Open the link and connect my wallet. It's free money!", correct: false,
          plain: "Not safe. That link leads to a fake site. When you \"connect\" and approve, the site can ask your wallet to sign a hidden transaction that sends your coins and SOL out. Real projects don't DM you surprise prizes with a countdown.",
          tech: "Airdrop-claim pages usually ask for a wallet connection, then a signed transaction. The transaction can include SPL token transfers, a SetAuthority / Approve on your token accounts, or a System Program transfer of SOL, sometimes hidden behind \"claim\" wording. Countdown timers create urgency so you sign before reading. Always check the domain against the project's official links, and run /link on the URL first." },
        { key: "B", text: "Ignore it and check the official Costco Cat channels to see if there's a real giveaway.", correct: true,
          plain: "Great choice! Real giveaways are announced in the official channels, and you never need to rush. If a DM pushes you to click fast, that's a big warning sign.",
          tech: "Verify announcements only from pinned posts or official accounts listed on costcocat.com. A real airdrop is usually sent straight to eligible wallets, or claimed on a known official site. Use /link <url> in the bot to check a link against a phishing list before opening it." },
        { key: "C", text: "Reply and ask them to send it to my wallet address instead.", correct: false,
          plain: "Replying keeps you talking to the fake account. They will keep pushing, and they may send more links or try to get your details. Your public wallet address is okay to share, but it's safer to just not reply and block the account.",
          tech: "Engaging confirms your account is active, which often leads to follow-up messages with drainer links. A public address alone can't move funds, but the safest move is to block and report the impersonator." }
      ]
    },
    {
      id: 2,
      emoji: "👯",
      title: "Two Coins Named $CCAT",
      scene: "You search \"$CCAT\" on a trading app and see two coins with the same name and the same cat picture:",
      mock: "Coin 1: Costco Cat ($CCAT)\nCA: EYwSS8Fo...wqEoJH\n\nCoin 2: Costco Cat ($CCAT) 🔥 \"NEW OFFICIAL\"\nCA: 9xKp2vQm...rT4nLe8Z\nPrice: 80% cheaper than Coin 1!",
      mockKind: "list",
      question: "How do you know which one is the real Costco Cat?",
      choices: [
        { key: "A", text: "Buy Coin 2. It's cheaper, so it's a better deal.", correct: false,
          plain: "Careful! Anyone can make a coin with any name, ticker and picture. A cheaper price doesn't make it the real one. The only thing that proves which coin is real is the contract address (CA).",
          tech: "Token name, symbol and image are metadata fields that anyone can set when creating a mint. The mint address is unique and can't be copied. The official Costco Cat mint is " + OFFICIAL_CA + "." },
        { key: "B", text: "Compare the full contract address of each coin with the official CA from costcocat.com.", correct: true,
          plain: "Yes! The contract address is like a coin's fingerprint. Check every letter, not just the start and end, because copycats sometimes use look-alike addresses. The real Costco Cat CA is " + OFFICIAL_CA + ".",
          tech: "Compare the entire base58 mint string character by character against the official source. Watch for address poisoning tricks that match only the first and last few characters. /twins $CCAT lists every Solana coin using the ticker, oldest first, with the official CA pinned at the top." },
        { key: "C", text: "Pick the one that says \"NEW OFFICIAL\" and has a fire emoji.", correct: false,
          plain: "Nope. Words like \"official\" and flashy emojis are easy to add. Copycats use them on purpose to look trustworthy. Only the contract address counts.",
          tech: "Labels in a token's name or description are unverified text. Trust comes from matching the mint address to an official source, not from marketing words." }
      ]
    },
    {
      id: 3,
      emoji: "🧹",
      title: "\"Reclaim Your Free SOL\"",
      scene: "You see a post: \"Solana wallets have unused token accounts holding SOL. Reclaim it for free!\" It links to a clean-looking website:",
      mock: "SOL RECLAIMER\nYour wallet has 14 empty token accounts.\n💰 You can reclaim 0.028 SOL\n[ Connect Wallet & Reclaim ]",
      mockKind: "site",
      question: "What should you do?",
      choices: [
    { key: "A", text: "Connect my wallet. It's my own SOL, so what's the risk?", correct: false,
      plain: "Big risk! Many \"reclaim your SOL\" sites are wallet drainers. The button may look like a normal approval, but signing can let the site move your SOL and tokens out.",
      tech: "Empty SPL token accounts hold about 0.002 SOL of rent each, which you get back when the account is closed. Drainer sites copy this idea: after you connect, they request signatures for transactions that transfer SOL or tokens, or change the authority on your token accounts. Some hide the real instructions behind a harmless-looking message." },
    { key: "B", text: "Close the site. If I want my rent back, I'll close empty accounts from my own wallet app or a tool I already trust.", correct: true,
      plain: "Nice! You don't need a random website to get that small bit of SOL back. Doing it inside your own wallet app, or a tool you already trust, keeps you in control. And nobody real will ever ask for your seed phrase.",
      tech: "Closing an empty token account is a CloseAccount instruction signed by the account owner; the rent lamports return to your wallet. Many wallet apps offer this built in. Before using any site, check it with /link <url>, and use /wallet <public address> to see how many empty accounts you have. Read-only checks never need a wallet connection." },
    { key: "C", text: "Connect, but only approve if it asks for a small fee.", correct: false,
      plain: "Not safe. A small fee doesn't make a site trustworthy. Drainers often ask for tiny amounts or \"just a signature\" so you feel relaxed before approving.",
      tech: "The danger is in what the transaction does, not the fee size. A transaction with a near-zero fee can still include transfers or authority changes. Read the simulation or transaction details your wallet shows, and reject anything you don't fully understand." }
      ]
    }
  ];

  ROOMS.push({
    id: 4,
    emoji: "🪤",
    title: "The Hidden Token-2022 Trap",
    scene: "A new coin is trending. The chart looks great, but a safety scan shows this:",
    mock: "$MOONCAT  (Token-2022 program)\n⚠️ Transfer fee: 10% on every transfer\n⚠️ Permanent delegate: ENABLED\nLiquidity: looks fine",
    mockKind: "scan",
    question: "What does this mean for you?",
    choices: [
      { key: "A", text: "Buy it. Liquidity looks fine, and a 10% fee is normal.", correct: false,
        plain: "Not safe. A 10% fee on every transfer means you lose a chunk each time you buy or sell. And a \"permanent delegate\" means someone else can move your tokens out of your wallet without asking you.",
        tech: "Token-2022 (Token Extensions) adds optional features to a mint. TransferFeeConfig takes a percentage of every transfer, up to a set maximum, and fees can sometimes be changed later by the fee authority. PermanentDelegate lets one address transfer or burn tokens from ANY holder's account, forever. Check these with /check <CA>, which lists Token-2022 traps." },
      { key: "B", text: "Skip it or be very careful. These hidden settings can take a cut of every trade or let someone move my tokens.", correct: true,
        plain: "Exactly! These are hidden rules built into the token. A transfer fee takes a piece every time tokens move, and a permanent delegate can take tokens right out of your wallet. Checking before buying saves you.",
        tech: "Token extensions live in the mint account data and can be read before trading. Key ones to watch: TransferFeeConfig, PermanentDelegate, TransferHook, NonTransferable, and DefaultAccountState = Frozen. /check <CA> shows these in plain words." },
      { key: "C", text: "Buy a little. If the fee is a problem, I can just sell fast.", correct: false,
        plain: "Selling fast doesn't help much. The fee is taken on the way in and on the way out, and if there's a permanent delegate, your tokens can be moved before you get the chance to sell.",
        tech: "Transfer fees apply on every transfer, including buys routed through pools and sells. A permanent delegate does not need your signature, so speed doesn't protect you." }
    ]
  });

  ROOMS.push({
    id: 5,
    emoji: "🕵️",
    title: "\"Admin Support\" Needs Your Seed Phrase",
    scene: "You post a question in a crypto group. A minute later, someone with an \"Admin\" badge and a similar profile picture messages you:",
    mock: "Costco Cat Support Admin 🛡️\nHello! We noticed a sync error on your wallet.\nTo fix it and keep your funds safe, please reply with your 12-word recovery phrase.\nOur team will verify it within 5 minutes.",
    mockKind: "dm",
    question: "What do you do?",
    choices: [
      { key: "A", text: "Send the 12 words. They're an admin and want to help.", correct: false,
        plain: "Never do this! Your seed phrase is the master key to your wallet. Anyone who has it can take everything. Real admins and support teams NEVER ask for it.",
        tech: "A seed (recovery) phrase derives your wallet's private keys. Whoever holds it can sign any transaction from your wallet, on any device. There is no \"verification\" that needs it. If a seed phrase is ever shared, the wallet is no longer safe; move funds to a new wallet with a new phrase." },
      { key: "B", text: "Send only 6 of the words, to be safe.", correct: false,
        plain: "Still not safe. Even part of your seed phrase makes it much easier for someone to guess the rest. Never share any of the words.",
        tech: "Seed phrases use a fixed word list with a checksum. Revealing half the words shrinks the search space enormously, and some attacks combine partial phrases with other leaked data." },
      { key: "C", text: "Don't reply. Block and report the account, and remember real admins never DM first or ask for a seed phrase.", correct: true,
        plain: "Perfect! Real admins won't message you first, and they never need your seed phrase or private key. Fake \"support\" accounts copy names and pictures to look real.",
        tech: "Impersonators copy display names, avatars and badges. Badges inside a chat app don't prove identity. If you need help, go to the official group yourself and ask there. For wallet checks, /wallet only needs your PUBLIC address." }
    ]
  });

  ROOMS.push({
    id: 6,
    emoji: "📦",
    title: "The Bundled Launch",
    scene: "A brand-new coin launches and shoots up fast. A launch check shows this:",
    mock: "$ROCKETPAW  (launched 25 minutes ago)\nLaunch bundle: 9 wallets bought in the first block\nThose wallets took 78% of the supply\nStill holding: 76%",
    mockKind: "scan",
    question: "What is the safest way to read this?",
    choices: [
      { key: "A", text: "Jump in. Lots of early buyers means it's going to the moon.", correct: false,
        plain: "Careful! Those early wallets may all belong to the same person or team. If they hold most of the supply, they can sell all at once and the price crashes.",
        tech: "A bundled launch uses many wallets, often funded from the same source, to buy in the first block or transaction. This hides concentration: top-holder lists look spread out, but one group controls most of the supply. When they sell, liquidity gets drained and late buyers are left with losses." },
      { key: "B", text: "Treat it as a warning. A few early wallets holding 75%+ can dump on everyone else.", correct: true,
        plain: "Right! When early wallets grabbed 75% or more at launch and still hold it, they have the power to crash the price whenever they want. Waiting and checking more is the smart move.",
        tech: "/bundle <CA> shows who bought in the first transaction or blocks, what % of supply they took, and whether they still hold. Also check top holders, dev history with /dev, and liquidity lock before deciding. Not financial advice." },
      { key: "C", text: "It's fine, because they are still holding, which shows confidence.", correct: false,
        plain: "Holding right now doesn't mean they'll keep holding. Big early holders often wait for more buyers to come in, then sell into them.",
        tech: "\"Still holding\" is a snapshot. Watch for transfers from the bundle wallets to fresh wallets or exchanges, which often happen before a sell-off. /watch <CA> can DM you if liquidity drops sharply." }
    ]
  });

  var state = { idx: 0, score: 0, answered: [], picks: [] };

  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]; }); }
  function show(id) {
    ["screen-start", "screen-room", "screen-end"].forEach(function (s) { $(s).hidden = (s !== id); });
    window.scrollTo(0, 0);
  }

  function updateScore() {
    $("score-num").textContent = state.score;
    $("progress-num").textContent = Math.min(state.idx + 1, TOTAL);
    $("progress-bar").style.width = (state.idx / TOTAL * 100) + "%";
  }

  function renderRoom() {
    var r = ROOMS[state.idx];
    $("room-emoji").textContent = r.emoji;
    $("room-title").textContent = "Room " + r.id + ": " + r.title;
    $("room-scene").textContent = r.scene;
    var m = $("room-mock");
    m.textContent = r.mock;
    m.className = "mock mock-" + r.mockKind;
    $("room-question").textContent = r.question;
    var box = $("choices");
    box.innerHTML = "";
    r.choices.forEach(function (c, i) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "choice";
      b.setAttribute("data-choice", String(i));
      b.innerHTML = "<span class=\"key\">" + esc(c.key) + "</span><span>" + esc(c.text) + "</span>";
      b.addEventListener("click", function () { answer(i); });
      box.appendChild(b);
    });
    $("feedback").hidden = true;
    $("next-btn").hidden = true;
    updateScore();
    show("screen-room");
  }

  function answer(i) {
    if (state.answered[state.idx]) return;
    state.answered[state.idx] = true;
    state.picks[state.idx] = i;
    var r = ROOMS[state.idx];
    var c = r.choices[i];
    if (c.correct) state.score += 1;
    var btns = $("choices").querySelectorAll(".choice");
    for (var k = 0; k < btns.length; k++) {
      btns[k].disabled = true;
      if (r.choices[k].correct) btns[k].classList.add("is-correct");
      else if (k === i) btns[k].classList.add("is-wrong");
    }
    var fb = $("feedback");
    fb.className = "feedback " + (c.correct ? "good" : "bad");
    fb.innerHTML =
      "<h3>" + (c.correct ? "✅ Nice! That's the safe move." : "❌ Not the safe move.") + "</h3>" +
      "<p class=\"plain\">" + esc(c.plain) + "</p>" +
      "<details class=\"tech\"><summary>🔬 Deeper Technical Breakdown</summary><p>" + esc(c.tech) + "</p>" +
      (c.correct ? "" : "<p class=\"also\"><strong>The safe move was " + esc(r.choices.filter(function (x) { return x.correct; })[0].key) + ":</strong> " + esc(r.choices.filter(function (x) { return x.correct; })[0].plain) + "</p>") +
      "</details>";
    fb.hidden = false;
    $("score-num").textContent = state.score;
    var nb = $("next-btn");
    nb.textContent = state.idx === TOTAL - 1 ? "See my results 🎓" : "Next room ➜";
    nb.hidden = false;
    fb.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function next() {
    if (!state.answered[state.idx]) return;
    if (state.idx < TOTAL - 1) { state.idx += 1; renderRoom(); }
    else finish();
  }

  function rankFor(score) {
    if (score === 6) return "Costco Cat Safety Certified";
    if (score >= 4) return "Costco Cat Safety Trained";
    return "Costco Cat Safety Learner";
  }

  function finish() {
    $("progress-bar").style.width = "100%";
    $("progress-num").textContent = TOTAL;
    $("final-score").textContent = state.score + " / " + TOTAL;
    $("final-rank").textContent = rankFor(state.score);
    var msg = state.score === 6 ? "Perfect! You spotted every trap. 🐱🛡️" :
      state.score >= 4 ? "Good job! Review the rooms you missed and try again for a perfect score." :
      "Nice start! Read the explanations and play again. Every round makes you safer.";
    $("final-msg").textContent = msg;
    var recap = $("recap");
    recap.innerHTML = "";
    ROOMS.forEach(function (r, i) {
      var ok = r.choices[state.picks[i]] && r.choices[state.picks[i]].correct;
      var li = document.createElement("li");
      li.textContent = (ok ? "✅ " : "❌ ") + "Room " + r.id + ": " + r.title;
      recap.appendChild(li);
    });
    show("screen-end");
  }

  function restart() {
    state = { idx: 0, score: 0, answered: [], picks: [] };
    renderRoom();
  }

  /* ---------------- Certificate (HTML5 Canvas) ---------------- */
  var mascotImg = null;
  function loadMascot(cb) {
    if (mascotImg) return cb(mascotImg);
    var img = new Image();
    img.onload = function () { mascotImg = img; cb(img); };
    img.onerror = function () { cb(null); };
    img.src = window.CCAT_MASCOT_DATA || "assets/ccat_mascot.jpg";
  }

  function cleanName(n) {
    n = String(n || "").replace(/[\u0000-\u001f\u007f]/g, "").trim().slice(0, 24);
    return n || "Costco Cat Member";
  }

  function todayStr(d) {
    d = d || new Date();
    var months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    return months[d.getMonth()] + " " + d.getDate() + ", " + d.getFullYear();
  }

  function fitText(ctx, text, maxW, startPx, weight, family) {
    var px = startPx;
    do {
      ctx.font = weight + " " + px + "px " + family;
      if (ctx.measureText(text).width <= maxW) break;
      px -= 2;
    } while (px > 18);
    return px;
  }

  function drawCertificate(canvas, name, score, dateStr, img) {
    var W = 1200, H = 1500;
    canvas.width = W; canvas.height = H;
    var ctx = canvas.getContext("2d");
    var sans = "Arial, Helvetica, sans-serif";
    // background
    var g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, "#141414"); g.addColorStop(1, "#050505");
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    // borders
    ctx.lineWidth = 14; ctx.strokeStyle = "#fc891c"; ctx.strokeRect(30, 30, W - 60, H - 60);
    ctx.lineWidth = 4; ctx.strokeStyle = "#e3272b"; ctx.strokeRect(56, 56, W - 112, H - 112);
    // header
    ctx.textAlign = "center";
    ctx.fillStyle = "#fc891c";
    ctx.font = "bold 40px " + sans;
    ctx.fillText("🐱  COSTCO CAT  🐱", W / 2, 135);
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 78px " + sans;
    ctx.fillText("SAFETY CERTIFICATE", W / 2, 225);
    ctx.fillStyle = "#ffd9a8";
    ctx.font = "34px " + sans;
    ctx.fillText("Safety Escape Room", W / 2, 275);
    // mascot
    if (img) {
      var mh = 380, mw = img.width * (mh / img.height);
      ctx.drawImage(img, W / 2 - mw / 2, 300, mw, mh);
    }
    // name
    ctx.fillStyle = "#cfcfcf";
    ctx.font = "32px " + sans;
    ctx.fillText("This certifies that", W / 2, 740);
    name = cleanName(name);
    var np = fitText(ctx, name, 980, 84, "bold", sans);
    ctx.fillStyle = "#fc891c";
    ctx.fillText(name, W / 2, 830);
    ctx.strokeStyle = "#fc891c"; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.moveTo(200, 860); ctx.lineTo(1000, 860); ctx.stroke();
    // rank + score
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 52px " + sans;
    ctx.fillText(rankFor(score), W / 2, 935);
    ctx.fillStyle = "#ffd9a8";
    ctx.font = "bold 44px " + sans;
    ctx.fillText("Score: " + score + " / " + TOTAL + " rooms escaped safely", W / 2, 1000);
    // stars
    var stars = "";
    for (var s = 0; s < TOTAL; s++) stars += (s < score ? "★ " : "☆ ");
    ctx.fillStyle = "#fc891c";
    ctx.font = "56px " + sans;
    ctx.fillText(stars.trim(), W / 2, 1075);
    // date
    ctx.fillStyle = "#cfcfcf";
    ctx.font = "32px " + sans;
    ctx.fillText("Completed on " + (dateStr || todayStr()), W / 2, 1135);
    // official CA box
    ctx.fillStyle = "#1d1d1d";
    ctx.fillRect(110, 1175, W - 220, 120);
    ctx.strokeStyle = "#fc891c"; ctx.lineWidth = 2; ctx.strokeRect(110, 1175, W - 220, 120);
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 28px " + sans;
    ctx.fillText("Official $CCAT contract address (always verify!)", W / 2, 1218);
    ctx.fillStyle = "#fc891c";
    ctx.font = "bold 30px 'Courier New', monospace";
    ctx.fillText(OFFICIAL_CA, W / 2, 1265);
    // footer
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 36px " + sans;
    ctx.fillText("costcocat.com", W / 2, 1350);
    ctx.fillStyle = "#9a9a9a";
    ctx.font = "24px " + sans;
    ctx.fillText("Free safety tools in Telegram: " + BOT, W / 2, 1390);
    ctx.font = "22px " + sans;
    ctx.fillText("Not financial advice. Not affiliated with Costco Wholesale.", W / 2, 1428);
  }

  function makeCertificate() {
    var name = cleanName($("cert-name").value);
    var canvas = $("cert-canvas");
    loadMascot(function (img) {
      drawCertificate(canvas, name, state.score, todayStr(), img);
      canvas.hidden = false;
      $("download-btn").hidden = false;
      $("cert-status").textContent = "Your certificate is ready! Tap Download to save it as a PNG. 🐾";
    });
  }

  function downloadCertificate() {
    var canvas = $("cert-canvas");
    var safe = cleanName($("cert-name").value).replace(/[^A-Za-z0-9_-]+/g, "_").replace(/^_+|_+$/g, "") || "member";
    var fname = "costco_cat_safety_certificate_" + safe + ".png";
    function fallback(url) {
      var a = document.createElement("a");
      a.href = url; a.download = fname;
      document.body.appendChild(a); a.click(); a.remove();
    }
    if (canvas.toBlob) {
      canvas.toBlob(function (blob) {
        var url = URL.createObjectURL(blob);
        fallback(url);
        setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
      }, "image/png");
    } else {
      fallback(canvas.toDataURL("image/png"));
    }
  }

  function init() {
    $("start-btn").addEventListener("click", restart);
    $("next-btn").addEventListener("click", next);
    $("again-btn").addEventListener("click", restart);
    $("make-cert-btn").addEventListener("click", makeCertificate);
    $("download-btn").addEventListener("click", downloadCertificate);
    $("cert-name").addEventListener("keydown", function (e) { if (e.key === "Enter") makeCertificate(); });
    var tl = $("tools-list");
    TOOLS.forEach(function (t) {
      var li = document.createElement("li");
      li.innerHTML = "<code>" + esc(t[0]) + "</code> " + esc(t[1]);
      tl.appendChild(li);
    });
  }

  // expose for automated tests
  window.CCATEscapeRoom = { ROOMS: ROOMS, TOOLS: TOOLS, OFFICIAL_CA: OFFICIAL_CA, rankFor: rankFor, cleanName: cleanName, drawCertificate: drawCertificate, getState: function () { return state; } };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

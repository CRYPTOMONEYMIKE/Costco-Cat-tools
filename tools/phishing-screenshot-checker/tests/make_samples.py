#!/usr/bin/env python3
"""Generate sample screenshots (fake scam DMs, wallet popups, safe chats) for the Phishing Screenshot Checker tests.
All names, links and messages are made up for testing. Usage: make_samples.py [outdir]"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
BOLD = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"

SAMPLES = {
    # name: (style, lines, expected verdicts)
    "scam_support_seed_dm": ("dm", ["Phantom Support", "Hello! Your wallet will be suspended",
                                    "within 24 hours. Verify your wallet now:",
                                    "https://phantom-wallet-verify.xyz/claim",
                                    "Enter your 12 word recovery phrase to", "restore access."], ["Likely Scam"]),
    "scam_airdrop_claim": ("web", ["JUPITER AIRDROP", "Congratulations! You are eligible",
                                   "for 1,250 JUP in rewards.", "[ Connect Wallet to Claim ]",
                                   "jup-airdrop-claim.xyz"], ["Likely Scam"]),
    "scam_nft_approval_popup": ("popup", ["Signature request", "This site wants permission to",
                                          "setApprovalForAll for your NFTs", "Approve unlimited access",
                                          "[ Reject ]   [ Approve ]"], ["Likely Scam"]),
    "scam_unicode_lookalike": ("web", ["Solflare Wallet", "Sync your wallet to continue",
                                       "https://xn--solflre-9nf.com/sync"], ["Likely Scam"]),
    "scam_shortlink_prize": ("dm", ["Hey! You won a free mint spot!", "Claim within 2 hours:",
                                    "bit.ly/3xFreeMint", "Limited time only"], ["Suspicious", "Likely Scam"]),
    "scam_send_crypto_double": ("dm", ["Elon giveaway", "Send 1 SOL to this address and",
                                       "receive 2 SOL back! Act now"], ["Likely Scam"]),
    "safe_friend_chat": ("dm", ["Alex", "gm! are we still playing later?", "yeah after dinner",
                                "cool, see you at 7"], ["No known scam signs found"]),
    "safe_official_link": ("dm", ["Sam", "I swapped on Jupiter today,", "used https://jup.ag and it worked",
                                  "fine. Fees were low."], ["No known scam signs found"]),
    "safe_security_tip": ("dm", ["Costco Cat", "Reminder: Phantom support will",
                                 "never ask for your seed phrase.", "Stay safe out there!"], ["Suspicious"]),
}


def _fonts(size):
    return ImageFont.truetype(FONT, size), ImageFont.truetype(BOLD, size)


def render(style, lines, blur=0):
    f, fb = _fonts(30)
    w, h = 920, 80 + 58 * len(lines) + 40
    if style == "dm":
        im = Image.new("RGB", (w, h), (23, 33, 43))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((24, 24, w - 120, h - 24), radius=22, fill=(33, 47, 61))
        col, head = (235, 235, 235), (100, 180, 255)
    elif style == "popup":
        im = Image.new("RGB", (w, h), (240, 240, 245))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((60, 20, w - 60, h - 20), radius=18, fill=(255, 255, 255), outline=(180, 180, 190), width=3)
        col, head = (20, 20, 20), (90, 40, 160)
    else:
        im = Image.new("RGB", (w, h), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, w, 18), fill=(120, 80, 220))
        col, head = (15, 15, 15), (120, 80, 220)
    for i, line in enumerate(lines):
        d.text((50, 50 + i * 58), line, fill=head if i == 0 else col, font=fb if i == 0 else f)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    return im


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    for name, (style, lines, _exp) in SAMPLES.items():
        render(style, lines).save(os.path.join(outdir, name + ".png"))
    render("dm", SAMPLES["scam_support_seed_dm"][1], blur=9).save(os.path.join(outdir, "blurry.png"))
    Image.new("RGB", (800, 500), (30, 30, 30)).save(os.path.join(outdir, "blank.png"))
    # small, compressed phone-like version (Telegram compresses photos)
    im = render(*SAMPLES["scam_airdrop_claim"][:2])
    im.resize((im.width // 2, im.height // 2)).save(os.path.join(outdir, "scam_airdrop_claim_small.jpg"), quality=45)
    print("wrote samples to", outdir)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "samples"))

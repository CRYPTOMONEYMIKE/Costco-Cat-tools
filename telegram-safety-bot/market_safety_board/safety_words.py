"""Standing-rule word check for every user-facing output string."""
import re

BANNED_WORDS = ["scam", "rug", "avoid", "doxxed", "zero minimum holding threshold"]


def find_banned_words(text):
    low = str(text or "").lower()
    low = re.sub(r"\s+", " ", low)
    return [w for w in BANNED_WORDS if w in low]

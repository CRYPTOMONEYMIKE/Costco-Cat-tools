"""Standing-rule word check for every user-facing output string (same list as Phase 9,
plus the AI-giveaway phrases Mike's Dec 18 2026 voice rule rules out)."""
import re

BANNED_WORDS = ["scam", "rug", "avoid", "doxxed", "zero minimum holding threshold"]
AI_GIVEAWAYS = ["delve", "tapestry", "game-changer", "game changer", "in conclusion", "it's important to note",
                "navigate the", "landscape of"]


def find_banned_words(text):
    low = str(text or "").lower()
    low = re.sub(r"\s+", " ", low)
    return [w for w in BANNED_WORDS + AI_GIVEAWAYS if w in low]


_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U00002B00-\U00002BFF\U00002300-\U000023FF]"
)


def count_emojis(text):
    """Count emoji characters (variation selectors and ZWJ are not counted)."""
    return len(_EMOJI_RE.findall(str(text or "")))

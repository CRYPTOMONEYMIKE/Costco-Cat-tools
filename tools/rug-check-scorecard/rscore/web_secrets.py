"""The Rug-Check Scorecard web STOP guard (src/lib/base58.ts looksLikeWalletSecret), exposed like the other tools."""
from .base58 import SECRET_STOP_MESSAGE as STOP_MESSAGE  # noqa: F401
from .base58 import looks_like_wallet_secret  # noqa: F401

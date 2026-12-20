"""Costco Cat ($CCAT) Phase 12A community safety tools.

  * /admincheck <name | @username | DM text>  - Fake Admin / Impersonation Checker (+ review-only group guard)
  * /scamcheck  <pasted DM / email / post>    - Message checker, 0-100 score
  * /sendcheck  <address> [vs <address>]      - Before-You-Send address type + poisoning / clipper compare

Zero API keys, Python standard library only, read-only.
"""

from .admincheck import (
    DEFAULT_ADMIN_ROSTER,
    admincheck_reply,
    analyze_admincheck,
    check_member_impersonation,
    normalize_admins,
    skeleton,
)
from .scamcheck import analyze_scamcheck, default_url_checker, defang_url, scamcheck_reply
from .sendcheck import analyze_sendcheck, classify_address, compare_addresses, sendcheck_reply

__all__ = [
    "DEFAULT_ADMIN_ROSTER", "admincheck_reply", "analyze_admincheck", "check_member_impersonation",
    "normalize_admins", "skeleton", "analyze_scamcheck", "default_url_checker", "defang_url",
    "scamcheck_reply", "analyze_sendcheck", "classify_address", "compare_addresses", "sendcheck_reply",
]

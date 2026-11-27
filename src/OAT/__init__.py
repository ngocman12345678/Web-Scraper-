"""OWASP Automated Threats (OAT) — Defensive reference implementations for FastAPI/Python."""

from OAT.oat_002_token_cracking import VoucherTokenGuard
from OAT.oat_004_018_fingerprinting import AntiFingerprintingMiddleware
from OAT.oat_007_008_credential_defense import CredentialDefenseGuard
from OAT.oat_011_scraping_defense import SignedUrlManager, validate_pagination_bounds
from OAT.oat_014_015_dos_scan_defense import RequestHardeningMiddleware
from OAT.oat_016_017_019_spam_skewing import FormAntiSpamGuard, UniqueActionGuard
from OAT.oat_021_inventory_defense import InventoryHoldManager
from OAT.rate_limiter import SlidingWindowRateLimiter

__all__ = [
    "AntiFingerprintingMiddleware",
    "CredentialDefenseGuard",
    "FormAntiSpamGuard",
    "InventoryHoldManager",
    "RequestHardeningMiddleware",
    "SignedUrlManager",
    "SlidingWindowRateLimiter",
    "UniqueActionGuard",
    "VoucherTokenGuard",
    "validate_pagination_bounds",
]

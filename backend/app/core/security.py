"""Security primitives for password hashing, session tokens, env flags, and login rate limiting."""
import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from collections import defaultdict
from typing import Dict, List, Tuple

SESSION_COOKIE_NAME = "lecture_nav_session"

SCRYPT_N = 16384
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _positive_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    return value if value > 0 else default


def allow_registration() -> bool:
    return _bool_env("ALLOW_REGISTRATION", True)


def allow_user_uploads() -> bool:
    return _bool_env("ALLOW_USER_UPLOADS", True)


def session_ttl_hours() -> int:
    return _positive_int_env("SESSION_TTL_HOURS", 24)


def session_remember_days() -> int:
    return _positive_int_env("SESSION_REMEMBER_DAYS", 30)


def cookie_secure() -> bool:
    return _bool_env("COOKIE_SECURE", False)


def hash_password(password: str) -> str:
    """Hash a password with stdlib scrypt and a 16-byte random salt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=SCRYPT_DKLEN,
    )
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a stored scrypt hash in constant time."""
    if not stored_hash or not password:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n = int(parts[1])
        r = int(parts[2])
        p = int(parts[3])
        salt = bytes.fromhex(parts[4])
        expected = bytes.fromhex(parts[5])
        computed = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=n,
            r=r,
            p=p,
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(computed, expected)


# Precomputed once so unknown-username logins spend the same CPU time as valid ones.
_DUMMY_PASSWORD_HASH = hash_password("lecture-nav-constant-time-dummy-secret")


def verify_dummy_password(password: str) -> None:
    """Run scrypt verification against a dummy hash to equalize unknown-user timing."""
    verify_password(password, _DUMMY_PASSWORD_HASH)


def hash_session_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest used as the primary key in the sessions table."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_session_token() -> Tuple[str, str]:
    """Generate a new (raw_token, sha256_hex) pair."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_session_token(raw)


def generate_bootstrap_password() -> str:
    """Generate a 16-character URL-safe password for first-boot admin seeding."""
    return secrets.token_urlsafe(12)


def normalize_username(raw: str) -> str:
    return raw.strip().lower()


def derive_display_name(username: str) -> str:
    """Derive a human-friendly fallback display name from an email or username."""
    local = username.split("@", 1)[0] if "@" in username else username
    words = [w for w in re.split(r"[._\-\s]+", local) if w]
    if not words:
        return "Workspace User"
    return " ".join(w[0].upper() + w[1:] for w in words)


def derive_initials(display_name: str) -> str:
    words = [w for w in display_name.strip().split() if w]
    if len(words) >= 2:
        return f"{words[0][0]}{words[-1][0]}".upper()
    if len(words) == 1:
        return words[0][:2].upper()
    return "US"


class LoginRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by (client_ip, normalized_identifier)."""

    def __init__(self, max_attempts: int = 10, window_seconds: float = 60.0):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._attempts: Dict[Tuple[str, str], List[float]] = defaultdict(list)

    def _prune(self, key: Tuple[str, str], now: float) -> List[float]:
        cutoff = now - self.window_seconds
        recent = [ts for ts in self._attempts.get(key, []) if ts > cutoff]
        if recent:
            self._attempts[key] = recent
        else:
            self._attempts.pop(key, None)
        return recent

    def check_allowed(self, key: Tuple[str, str]) -> bool:
        now = time.monotonic()
        with self._lock:
            recent = self._prune(key, now)
            return len(recent) < self.max_attempts

    def record_failure(self, key: Tuple[str, str]) -> None:
        now = time.monotonic()
        with self._lock:
            recent = self._prune(key, now)
            recent.append(now)
            self._attempts[key] = recent

    def clear(self, key: Tuple[str, str]) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def reset_all(self) -> None:
        with self._lock:
            self._attempts.clear()


login_rate_limiter = LoginRateLimiter()

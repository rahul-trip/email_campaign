"""Password rules (Phase 6b, changed 2026-12-09): the common rule people know. At least 8
characters, at most 128, with an uppercase letter, a lowercase letter, a digit and a special
character, and not a known common password. Eight is a floor; NIST SP 800-63B-4 prefers length and
breached-password checks to composition rules (risk register). Only new passwords are checked; a
sign-in never is. Nothing here calls the network. web4/src/pages/public/shared.tsx mirrors this."""

from __future__ import annotations

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()

MIN_LENGTH = 8
MAX_LENGTH = 128

# A few of the most common long passwords and patterns; length already rules out most lists.
_COMMON = frozenset(
    {
        "passwordpassword", "123456789012345", "1234567890123456", "qwertyuiopasdfgh",
        "password1", "password12", "password123", "passw0rd", "p@ssw0rd", "p@ssword1", "password1!",
        "qwerty123", "qwerty123!", "qwerty1234", "welcome1", "welcome123", "admin123", "admin1234",
        "letmein123", "iloveyou1", "abc12345", "abcd1234", "12345678", "123456789", "1q2w3e4r",
        "changeme1", "changeme123", "zaq12wsx", "football1", "monkey123", "dragon123",
        "iloveyouiloveyou", "passwordpassword1", "welcome12345678", "adminadminadmin",
        "letmeinletmein1", "changemechangeme", "abcdefghijklmnop", "qwertyqwertyqwerty",
        "000000000000000", "111111111111111", "password1234567", "correcthorsebatterystaple",
    }
)  # fmt: skip


def _is_special(c: str) -> bool:
    """Any printable character that is not a letter or digit; a space counts."""
    return not c.isalnum() and c.isprintable()


def _missing(password: str) -> list[str]:
    found = {
        "an uppercase letter": any(c.isupper() for c in password),
        "a lowercase letter": any(c.islower() for c in password),
        "a number": any(c.isdigit() for c in password),
        "a special character": any(_is_special(c) for c in password),
    }
    return [name for name, ok in found.items() if not ok]


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def password_problem(password: str, *, email: str = "") -> str | None:
    """Why this password is not acceptable, in one plain sentence, or None if it is."""
    if len(password) > MAX_LENGTH:
        return f"Use at most {MAX_LENGTH} characters."
    missing = _missing(password)
    if len(password) < MIN_LENGTH:
        extra = f" Also add {_join(missing)}." if missing else ""
        return f"Use at least {MIN_LENGTH} characters.{extra}"
    if missing:
        return f"Add {_join(missing)}."
    folded = password.casefold().replace(" ", "")
    if folded in _COMMON or len(set(folded)) <= 3:
        return "That password is too common or too simple. Choose another."
    local = email.split("@", 1)[0].casefold()
    if local and len(local) >= 4 and local in folded:
        return "Do not use your email address in the password."
    return None


def hash_password(password: str) -> str:
    """Argon2id, with the library's current recommended cost."""
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> tuple[str, str]:
    """A random single-use secret and the hash that is stored in its place."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

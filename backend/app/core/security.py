"""Password hashing (Argon2id) and opaque token helpers."""
import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_hasher = PasswordHasher()  # argon2-cffi defaults to Argon2id


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def new_token(nbytes: int = 32) -> str:
    """Opaque random token for session cookies, CSRF, invites and iCal feeds."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Store only hashes of bearer tokens, so a database leak doesn't leak sessions."""
    return hashlib.sha256(token.encode()).hexdigest()

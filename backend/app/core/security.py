"""Password hashing (Argon2id) and opaque token helpers."""
import base64
import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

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


def sign(purpose: str, value: str) -> str:
    """Proof that this server produced value, for things that travel through someone else's hands."""
    return hmac.new(get_settings().secret_key.encode(), f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


def _box() -> Fernet:
    key = hashlib.sha256(f"stored-tokens:{get_settings().secret_key}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(text: str) -> str:
    """For secrets the server has to read back, such as Google tokens, so a database backup doesn't expose them."""
    return _box().encrypt(text.encode()).decode()


def decrypt(token: str) -> str | None:
    """None if it was encrypted with another HH_SECRET_KEY."""
    try:
        return _box().decrypt(token.encode()).decode()
    except InvalidToken:
        return None

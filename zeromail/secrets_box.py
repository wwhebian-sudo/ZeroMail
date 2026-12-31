"""Local Fernet encryption for saved email auth codes / API keys."""

from __future__ import annotations

import os
from typing import Optional

try:
    from cryptography.fernet import Fernet
except ImportError:
    Fernet = None  # type: ignore

KEY_PATH = os.path.expanduser("~/.config/zeromail/.key")
ENC_PREFIX = "enc:"


def _get_fernet() -> Optional["Fernet"]:
    if Fernet is None:
        return None
    os.makedirs(os.path.dirname(KEY_PATH), exist_ok=True)
    if os.path.exists(KEY_PATH):
        with open(KEY_PATH, "rb") as f:
            key = f.read().strip()
    else:
        key = Fernet.generate_key()
        with open(KEY_PATH, "wb") as f:
            f.write(key)
        try:
            os.chmod(KEY_PATH, 0o600)
        except Exception:
            pass
    try:
        return Fernet(key)
    except Exception:
        return None


def encrypt_secret(plain: str) -> str:
    if not plain:
        return ""
    if plain.startswith(ENC_PREFIX):
        return plain
    f = _get_fernet()
    if f is None:
        return plain
    try:
        token = f.encrypt(plain.encode("utf-8")).decode("ascii")
        return ENC_PREFIX + token
    except Exception:
        return plain


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    if not value.startswith(ENC_PREFIX):
        return value  # Seamless fallback for legacy plaintext configs
    f = _get_fernet()
    if f is None:
        return ""
    try:
        raw = value[len(ENC_PREFIX):].encode("ascii")
        return f.decrypt(raw).decode("utf-8")
    except Exception:
        return ""

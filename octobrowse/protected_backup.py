"""Authenticated envelopes for bounded Saved Pages and research archives."""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SUFFIX = ".octopagesx"
MAGIC = b"OCTOPAGES\x00"
RESEARCH_MAGIC = b"OCTONOTES\x00"
_HEADER = len(MAGIC) + 1 + 16 + 12  # version, salt and nonce
OVERHEAD = _HEADER + 16  # authentication tag
MIN_PASSWORD = 12
MAX_PASSWORD = 1024
Check = Callable[[], None]


def validate_password(password: str) -> None:
    """Preserve the exact text, including spaces. Never silently truncate."""
    if len(password.strip()) < MIN_PASSWORD or len(password) > MAX_PASSWORD:
        raise ValueError(f"Use a password of {MIN_PASSWORD} to {MAX_PASSWORD} characters.")


def _cipher(password: str, salt: bytes, check: Check | None) -> AESGCM:
    validate_password(password)
    if check:
        check()
    # Keep the optional backend off the startup path, even for plain backups.
    # Explicit imports inside this function are also visible to PyInstaller.
    try:
        from cryptography.exceptions import UnsupportedAlgorithm
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except Exception as exc:
        raise ValueError("Password protection requires a working cryptography installation.") from exc
    try:
        # Fixed work factors. Untrusted files cannot request more CPU or RAM.
        kdf = Scrypt(salt=salt, length=32, n=2**17, r=8, p=1)
        key = kdf.derive(password.encode("utf-8"))
        cipher = AESGCM(key)
    except (MemoryError, UnsupportedAlgorithm) as exc:
        raise ValueError("Password protection is unavailable. Check available memory and try again.") from exc
    if check:
        check()
    return cipher


def _prefix(magic: bytes) -> bytes:
    if magic not in (MAGIC, RESEARCH_MAGIC):
        raise ValueError("Unknown backup format.")
    return magic + b"\x01"


def seal(payload: bytes, password: str, check: Check | None = None, *, magic: bytes = MAGIC) -> bytes:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    header = _prefix(magic) + salt + nonce
    return header + _cipher(password, salt, check).encrypt(nonce, payload, header)


def unlock(data: bytes, password: str, check: Check | None = None, *, magic: bytes = MAGIC) -> bytes:
    version = _prefix(magic)
    if not data.startswith(version) or len(data) <= OVERHEAD:
        raise ValueError("Incomplete or unsupported protected backup.")
    header = data[:_HEADER]
    cipher = _cipher(password, header[len(version):-12], check)
    from cryptography.exceptions import InvalidTag

    try:
        return cipher.decrypt(header[-12:], data[_HEADER:], header)
    except InvalidTag as exc:
        raise ValueError("Could not open the backup. Check the password and the file.") from exc

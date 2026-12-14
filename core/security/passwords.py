"""Offline screening only. Passwords and digest prefixes never leave the server."""

import hashlib
import os
import re
import unicodedata

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from zxcvbn.frequency_lists import FREQUENCY_LISTS

# argon2-cffi defaults to the RFC 9106 low-memory Argon2id profile.
hasher = PasswordHasher()
COMMON = frozenset(FREQUENCY_LISTS["passwords"])


def matches(encoded: str, password: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except VerifyMismatchError:
        return False


def _compromised(password: str) -> bool:
    # Optional offline Pwned Passwords SHA-1 (HASH:count) file. SHA-1 is
    # only the corpus lookup format. Never use it to store owner passwords.
    path = os.getenv("KANASU_BREACH_FILE")
    if not path:
        return False
    digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
    # Published files are ordered by digest. Seek to line boundaries rather
    # than reading a multi-gigabyte corpus under the owner transaction lock.
    with open(path, "rb") as source:
        low, high = 0, source.seek(0, 2)
        if not high:
            raise OSError("Empty local breach corpus")
        while low < high:
            mid = (low + high) // 2
            source.seek(mid)
            if mid != low:
                source.readline(128)
            start = source.tell()
            if start >= high:
                source.seek(low)
                start = low
            entry = source.readline(128).strip().partition(b":")[0].upper()
            if not re.fullmatch(rb"[0-9A-F]{40}", entry):
                raise OSError("Invalid local breach corpus")
            if entry == digest.encode():
                return True
            if entry < digest.encode():
                low = source.tell()
            else:
                high = start
    return False


def new_hash(password: str, confirmation: str) -> str:
    if password != confirmation:
        raise ValueError("Password confirmation does not match.")
    if not 15 <= len(password) <= 1024:
        raise ValueError("Use 15 to 1024 characters.")
    # Fold only for screening. Never trim or transform the password for Argon2.
    folded = unicodedata.normalize("NFKC", password).casefold().strip()
    compact = re.sub(r"[^a-z0-9]", "", folded)
    stem = compact.rstrip("0123456789")
    repeated = re.fullmatch(r"(.{1,32}?)\1+", compact)
    if (
        not folded
        or folded in COMMON
        or compact in COMMON
        or (len(stem) >= 6 and stem in COMMON)
        or (repeated and (repeated[1] in COMMON or len(repeated[1]) <= 3))
        or compact in {"correcthorsebatterystaple", "thisismypassword", "letmeinplease"}
        or _compromised(password)
    ):
        raise ValueError(
            "Choose a different password. This one is common or compromised."
        )
    return hasher.hash(password)

"""Offline screening only. Passwords and digest prefixes never leave the server."""

import hashlib
import os
import re
import stat
import unicodedata
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from zxcvbn.frequency_lists import FREQUENCY_LISTS

# argon2-cffi defaults to the RFC 9106 low-memory Argon2id profile.
hasher = PasswordHasher()
COMMON = frozenset(FREQUENCY_LISTS["passwords"])
_SEQUENCES = ("1234567890", "qwertyuiopasdfghjklzxcvbnm", "abcdefghijklmnopqrstuvwxyz")
_SUBSTITUTIONS = str.maketrans(
    {"@": "a", "0": "o", "$": "s", "3": "e", "4": "a", "5": "s"}
)


def matches(encoded: str, password: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except VerifyMismatchError:
        return False


_ROW = re.compile(rb"[0-9A-Fa-f]{40}:[1-9][0-9]{0,19}(?:\r?\n)?")


def _version(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _corpus_version(path):
    info = os.stat(path)
    if not stat.S_ISREG(info.st_mode) or not info.st_size:
        raise OSError("Expected a nonempty local breach corpus")
    return _version(info)


def _entry(line):
    if not _ROW.fullmatch(line):
        raise OSError("Invalid local breach corpus record")
    return line[:40].upper()


def _check_version(source, path, version):
    if (
        _version(os.fstat(source.fileno())) != version
        or _corpus_version(path) != version
    ):
        raise OSError("Local breach corpus changed during screening")


@lru_cache(maxsize=1)
def _validate(path, version):
    # Validate the entire ordered file once per revision. Checking only rows
    # visited by a binary search can silently skip a compromised password.
    with open(path, "rb") as source:
        previous = b""
        while line := source.readline(128):
            current = _entry(line)
            if current <= previous:
                raise OSError("Local breach corpus must be strictly ordered")
            previous = current
        _check_version(source, path, version)


def validate_corpus():
    path = os.getenv("KANASU_BREACH_FILE")
    if path is None:
        return None
    version = _corpus_version(path)
    _validate(path, version)
    return path, version


def _contains(source, digest):
    low, high = 0, source.seek(0, 2)
    while low < high:
        mid = (low + high) // 2
        source.seek(mid)
        if mid != low:
            source.readline(128)
        start = source.tell()
        if start >= high:
            source.seek(low)
            start = low
        entry = _entry(source.readline(128))
        if entry == digest:
            return True
        if entry < digest:
            low = source.tell()
        else:
            high = start
    return False


def _compromised(password: str) -> bool:
    # SHA-1 is the offline corpus format only. Owner hashes use Argon2id.
    corpus = validate_corpus()
    if corpus is None:
        return False
    path, version = corpus
    digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
    with open(path, "rb") as source:
        found = _contains(source, digest.encode())
        _check_version(source, path, version)
        return found


def new_hash(password: str, confirmation: str) -> str:
    if password != confirmation:
        raise ValueError("Password confirmation does not match.")
    if not 15 <= len(password) <= 1024:
        raise ValueError("Use 15 to 1024 characters.")
    # Fold only for screening. Never trim or transform the password for Argon2.
    folded = unicodedata.normalize("NFKC", password).casefold().strip()
    compact = re.sub(r"[^a-z0-9]", "", folded)
    stem = compact.rstrip("0123456789")
    numeric_suffix_removed = re.sub(r"[0-9\W_]+$", "", folded)
    variant = re.sub(r"[^a-z]", "", numeric_suffix_removed.translate(_SUBSTITUTIONS))
    # Long runs often exceed the dictionary's shorter keyboard and number
    # entries. Screen them in either direction, including wraparound.
    sequence = len(compact) >= 8 and any(
        compact in row * (len(compact) // len(row) + 2)
        or compact[::-1] in row * (len(compact) // len(row) + 2)
        for row in _SEQUENCES
    )
    repeated = re.fullmatch(r"(.{1,32}?)\1+", compact)
    if (
        not folded
        or folded in COMMON
        or compact in COMMON
        or (len(stem) >= 6 and stem in COMMON)
        or (len(variant) >= 6 and variant in COMMON)
        or sequence
        or (repeated and (repeated[1] in COMMON or len(repeated[1]) <= 3))
        or compact in {"correcthorsebatterystaple", "thisismypassword", "letmeinplease"}
        or _compromised(password)
    ):
        raise ValueError(
            "Choose a different password. This one is common or compromised."
        )
    return hasher.hash(password)

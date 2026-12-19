"""Shared immutable bytes for the exact private replay qualifications.

Callers keep their existing availability/skip policy and decode fresh mutable
objects. Cache entries apply only to the same unchanged file incarnation.
"""

from functools import lru_cache
import hashlib
import os
from pathlib import Path
import stat

RAW_SHA = "6658b176ad0ec668f89b56b0d0d86a2a25e1b3b88290c1ffcad534e1f566cef0"
PAGE_SHA = "72a581a7b4e414e68914ab5c1c92d3324223fb81adfaf3250572b7fe088b6b46"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _identity(info):
    if not stat.S_ISREG(info.st_mode):
        raise AssertionError("Exact replay input must be a regular file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@lru_cache(maxsize=4)
def _verified_bytes(path, identity, expected_sha256):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if _identity(os.fstat(stream.fileno())) != identity:
            raise AssertionError("Exact replay input changed before read")
        value = stream.read(identity[2] + 1)
        if len(value) != identity[2] or _identity(os.fstat(stream.fileno())) != identity:
            raise AssertionError("Exact replay input changed during read")
    if sha(value) != expected_sha256:
        raise AssertionError(f"Exact replay digest mismatch for {path.name}")
    return value


def _unchanged_bytes(path, expected_sha256):
    path = Path(path).resolve(strict=True)
    identity = _identity(path.lstat())
    value = _verified_bytes(path, identity, expected_sha256)
    if _identity(path.lstat()) != identity:
        raise AssertionError("Exact replay input changed before use")
    return value


def load_exact_replay_bytes(occurrences, pages):
    return _unchanged_bytes(occurrences, RAW_SHA), _unchanged_bytes(pages, PAGE_SHA)

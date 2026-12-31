"""Pure wire value primitives; not an evidence reader or admission authority."""
from __future__ import annotations

import hashlib
import json


class EvidenceError(ValueError):
    """Unavailable or invalid upstream evidence; callers must not fall back."""


def canonical_sha256(value):
    """Hash the bounded, typed JSON wire subset (no floats in these protocols)."""
    blob = json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# Keep historical fully-qualified identity for old imports, repr and pickle.
# These strings do not import or invoke the transport module.
EvidenceError.__module__ = "knowledge_engine.evidence_client"
canonical_sha256.__module__ = "knowledge_engine.evidence_client"

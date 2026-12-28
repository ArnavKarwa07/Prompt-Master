"""
Security & Input Validation Helpers
Handles UUID validation and upload filename sanitization.
"""
import hashlib
from pathlib import Path
import re
import uuid

from fastapi import HTTPException

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def validate_uuid(value: str, field_name: str = "id") -> str:
    """Validate that a string is a canonical UUID and return its normalized form."""
    try:
        return str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} format")


def sanitize_filename(filename: str, max_length: int = 120) -> str:
    """Strip directory traversal/control characters from an uploaded filename."""
    if not filename:
        raise HTTPException(status_code=400, detail="Filename is required")

    # Replace backslashes so Windows paths are stripped on Linux too
    normalized = filename.replace("\\", "/").replace("\x00", "")
    base = Path(normalized).name.strip()
    if not base or base in (".", ".."):
        raise HTTPException(status_code=400, detail="Invalid filename")

    # Preserve extension while sanitizing characters
    original_stem = Path(base).stem
    stem = _SAFE_FILENAME_RE.sub("_", original_stem).strip("._")
    if not stem:
        if original_stem.lower() == "file":
            stem = "file"
        else:
            short_hash = hashlib.sha256(original_stem.encode("utf-8")).hexdigest()[:8]
            stem = f"file_{short_hash}"
    suffix = _SAFE_FILENAME_RE.sub("", Path(base).suffix.lower())

    max_stem_len = max(1, max_length - len(suffix))
    stem = stem[:max_stem_len]
    return f"{stem}{suffix}"

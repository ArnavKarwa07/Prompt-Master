"""
Security & Input Validation Helpers
Handles UUID validation and upload filename sanitization.
"""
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
    stem = _SAFE_FILENAME_RE.sub("_", Path(base).stem).strip("._") or "file"
    suffix = _SAFE_FILENAME_RE.sub("", Path(base).suffix.lower())

    max_stem_len = max(1, max_length - len(suffix))
    stem = stem[:max_stem_len]
    return f"{stem}{suffix}"

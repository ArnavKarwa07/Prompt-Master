"""Shared helper utilities for FastAPI route modules."""
from typing import Optional

from fastapi import HTTPException

from app.core.auth import clerk_user_id_to_uuid
from app.core.security import validate_uuid
from app.core.supabase_client import SupabaseService


async def verify_project_owner(
    db: SupabaseService,
    project_id: str,
    user_id: str,
) -> dict:
    """Validate project UUID, existence, and ownership. Returns project record."""
    normalized_id = validate_uuid(project_id, field_name="project_id")
    project = await db.get_project(normalized_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.get("user_id") != clerk_user_id_to_uuid(user_id):
        raise HTTPException(status_code=403, detail="Access denied")
    return project


def is_missing_user_id_column_error(exc: Exception) -> bool:
    """Detect PostgREST/Postgres missing `user_id` column errors for v1 schema fallback."""
    code: Optional[str] = getattr(exc, "code", None)
    msg = str(exc)
    lower = msg.lower()
    if code in ("42703", "PGRST204") and "user_id" in lower:
        return True
    if "42703" in msg or "PGRST204" in msg:
        return "user_id" in lower
    return "user_id does not exist" in lower or (
        "user_id" in lower and ("column" in lower or "schema cache" in lower)
    )

"""
History Routes
API endpoints for prompt history (authenticated users).
"""
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.models import PromptHistoryItem, PromptHistoryResponse
from app.core.auth import ClerkUser, clerk_user_id_to_uuid, get_current_user
from app.core.security import validate_uuid
from app.core.supabase_client import SupabaseService, get_supabase_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/history", tags=["history"])


@router.get("", response_model=PromptHistoryResponse)
async def get_user_history(
    limit: int = Query(default=10, ge=1, le=100),
    project_id: Optional[str] = Query(default=None),
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """Get prompt history for the authenticated user, optionally filtered by project."""
    try:
        validated_project_id: Optional[str] = None
        if project_id:
            validated_project_id = validate_uuid(project_id, field_name="project_id")
            project = await supabase.get_project(validated_project_id)
            if not project:
                raise HTTPException(status_code=404, detail="Project not found")
            if project.get("user_id") != clerk_user_id_to_uuid(user.id):
                raise HTTPException(status_code=403, detail="Access denied")

        try:
            history = await supabase.get_user_prompt_history_v2(
                user.id, limit, validated_project_id
            )
        except Exception as e:
            if "user_id does not exist" in str(e):
                raw_history = await supabase.get_user_prompt_history(user.id, limit)
                history = []
                for h in raw_history:
                    if validated_project_id and h.get("project_id") != validated_project_id:
                        continue
                    projects_obj = h.get("projects")
                    history.append(
                        {
                            "id": h["id"],
                            "prompt_text": h["prompt_text"],
                            "optimized_prompt": h.get("optimized_prompt"),
                            "agent_used": h["agent_used"],
                            "score": h["score"],
                            "created_at": h.get("created_at"),
                            "project_name": (
                                projects_obj.get("name")
                                if isinstance(projects_obj, dict)
                                else None
                            ),
                        }
                    )
            else:
                raise

        return PromptHistoryResponse(
            history=[
                PromptHistoryItem(
                    id=h["id"],
                    prompt_text=h["prompt_text"],
                    agent_used=h["agent_used"],
                    score=h["score"],
                    optimized_prompt=h.get("optimized_prompt"),
                    created_at=h.get("created_at"),
                    project_name=h.get("project_name"),
                )
                for h in history
            ]
        )
    except HTTPException:
        raise
    except ValueError:
        logger.error("Supabase configuration error while retrieving history")
        raise HTTPException(status_code=500, detail="Database configuration error.")
    except Exception as e:
        logger.error("Error getting prompt history (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to retrieve prompt history")

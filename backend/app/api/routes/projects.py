"""
Project Routes
API endpoints for project management and project context file ingestion (authenticated users).
"""
import logging

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from app.api.models import (
    CreateProjectRequest,
    ProjectFileItem,
    ProjectFilesResponse,
    ProjectListResponse,
    ProjectResponse,
    PromptHistoryItem,
    PromptHistoryResponse,
    UploadContextResponse,
)
from app.core.auth import ClerkUser, clerk_user_id_to_uuid, get_current_user
from app.core.config import get_settings
from app.core.security import sanitize_filename, validate_uuid
from app.core.supabase_client import SupabaseService, get_supabase_service
from app.services.ingestion import FileIngestionService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/projects", tags=["projects"])


async def _verify_project_owner(
    project_id: str,
    user: ClerkUser,
    supabase: SupabaseService,
) -> dict:
    """Validate project UUID, existence, and ownership. Returns project record."""
    normalized_id = validate_uuid(project_id, field_name="project_id")
    project = await supabase.get_project(normalized_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.get("user_id") != clerk_user_id_to_uuid(user.id):
        raise HTTPException(status_code=403, detail="Access denied")
    return project


@router.post("", response_model=ProjectResponse, status_code=201)
async def create_project(
    payload: CreateProjectRequest,
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """Create a new project for the authenticated user."""
    try:
        await supabase.ensure_user(user.id, user.email or "")
        project = await supabase.create_project(user.id, payload.name)
        return ProjectResponse(
            id=project["id"],
            name=project["name"],
            created_at=project.get("created_at"),
        )
    except ValueError:
        logger.error("Supabase configuration error during project creation")
        raise HTTPException(status_code=500, detail="Database configuration error.")
    except Exception as e:
        logger.error("Error creating project (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to create project")


@router.get("", response_model=ProjectListResponse)
async def list_projects(
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """List all projects belonging to the authenticated user."""
    try:
        projects = await supabase.get_user_projects(user.id)
        return ProjectListResponse(
            projects=[
                ProjectResponse(
                    id=p["id"],
                    name=p["name"],
                    created_at=p.get("created_at"),
                )
                for p in projects
            ]
        )
    except ValueError:
        logger.error("Supabase configuration error while listing projects")
        raise HTTPException(status_code=500, detail="Database configuration error.")
    except Exception as e:
        logger.error("Error listing projects (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to retrieve projects")


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: str,
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """Get details for a specific project."""
    try:
        project = await _verify_project_owner(project_id, user, supabase)
        return ProjectResponse(
            id=project["id"],
            name=project["name"],
            created_at=project.get("created_at"),
        )
    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(status_code=500, detail="Database configuration error.")
    except Exception as e:
        logger.error("Error getting project (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to retrieve project")


@router.delete("/{project_id}")
async def delete_project(
    project_id: str,
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """Delete a project along with its history, vectors, metadata, and stored files."""
    try:
        project = await _verify_project_owner(project_id, user, supabase)
        await supabase.delete_project(project["id"], user_id=user.id)
        return {"message": "Project deleted successfully"}
    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(status_code=500, detail="Database configuration error.")
    except Exception as e:
        logger.error("Error deleting project (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to delete project")


@router.get("/{project_id}/history", response_model=PromptHistoryResponse)
async def get_prompt_history(
    project_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """Get prompt history for a specific project."""
    try:
        project = await _verify_project_owner(project_id, user, supabase)
        history = await supabase.get_prompt_history(project["id"], limit)
        return PromptHistoryResponse(
            history=[
                PromptHistoryItem(
                    id=h["id"],
                    prompt_text=h["prompt_text"],
                    agent_used=h["agent_used"],
                    score=h["score"],
                    optimized_prompt=h.get("optimized_prompt"),
                    created_at=h.get("created_at"),
                    project_name=project.get("name"),
                )
                for h in history
            ]
        )
    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(status_code=500, detail="Database configuration error.")
    except Exception as e:
        logger.error("Error getting project history (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to retrieve prompt history")


@router.get("/{project_id}/files", response_model=ProjectFilesResponse)
async def list_project_files(
    project_id: str,
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """List uploaded context files for a specific project."""
    try:
        project = await _verify_project_owner(project_id, user, supabase)
        files = await supabase.list_project_files(user.id, project["id"])
        return ProjectFilesResponse(
            files=[
                ProjectFileItem(
                    name=f["name"],
                    size=int(f.get("size") or 0),
                    created_at=f.get("created_at"),
                    path=f["path"],
                )
                for f in files
            ]
        )
    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(status_code=500, detail="Database configuration error.")
    except Exception as e:
        logger.error("Error listing project files (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to list project files")


@router.delete("/{project_id}/files/{filename}")
async def delete_project_file(
    project_id: str,
    filename: str,
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """Delete a context file, its vectors, and its metadata record from a project."""
    try:
        project = await _verify_project_owner(project_id, user, supabase)
        safe_name = sanitize_filename(filename)
        await supabase.delete_project_file(user.id, project["id"], safe_name)
        return {"message": f"Deleted {safe_name}", "filename": safe_name}
    except HTTPException:
        raise
    except ValueError:
        raise HTTPException(status_code=500, detail="Database configuration error.")
    except Exception as e:
        logger.error("Error deleting project file (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to delete file")


_UPLOAD_CHUNK_BYTES = 1024 * 1024  # 1 MB


async def _read_upload_with_limit(file: UploadFile, max_mb: int) -> bytes:
    """Read an uploaded file incrementally so oversized bodies fail fast with 413."""
    max_bytes = max_mb * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds maximum allowed size of {max_mb} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/{project_id}/upload", response_model=UploadContextResponse)
async def upload_context_file(
    project_id: str,
    file: UploadFile = File(...),
    user: ClerkUser = Depends(get_current_user),
    supabase: SupabaseService = Depends(get_supabase_service),
):
    """Upload, validate, extract, chunk, and optionally embed a project context file."""
    try:
        project = await _verify_project_owner(project_id, user, supabase)
        content = await _read_upload_with_limit(file, get_settings().max_upload_size_mb)
        ingestion = FileIngestionService(supabase=supabase)

        result = await ingestion.process_file(
            file_content=content,
            filename=file.filename or "",
            user_id=user.id,
            project_id=project["id"],
        )
        return UploadContextResponse(**result)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("Error uploading context file (%s)", type(e).__name__)
        raise HTTPException(status_code=500, detail="Failed to upload and process file")

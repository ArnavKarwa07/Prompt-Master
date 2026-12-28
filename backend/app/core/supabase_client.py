"""
Supabase Client Module
Handles connection to Supabase for database, pgvector, and storage operations.
"""
import asyncio
from collections import OrderedDict
from functools import lru_cache
import logging
import time
from typing import Optional
import weakref

from supabase import Client, create_client

from app.core.auth import clerk_user_id_to_uuid
from app.core.config import get_settings

logger = logging.getLogger(__name__)

_PROMPT_TEXT_LEGACY_LIMIT = 1000
_OPTIMIZED_PROMPT_LEGACY_LIMIT = 2000
_STORAGE_LIST_PAGE_SIZE = 100
_CHUNK_CACHE_MAX_ENTRIES = 128
_KB_EMPTY_TTL_SECONDS = 600.0
_KB_NONEMPTY_TTL_SECONDS = 60.0

_VERIFIED_BUCKETS: "weakref.WeakKeyDictionary[object, set[str]]" = weakref.WeakKeyDictionary()
_KB_VECTOR_CACHE: "weakref.WeakKeyDictionary[object, tuple[bool, float]]" = weakref.WeakKeyDictionary()
_FILE_CHUNK_CACHE: "OrderedDict[tuple[object, str, str, object, object], list[dict]]" = OrderedDict()


@lru_cache()
def get_supabase_client() -> Client:
    """Get cached Supabase client instance."""
    settings = get_settings()

    if not settings.is_supabase_configured:
        raise ValueError(
            "Workspace storage is not configured on this server."
        )

    logger.info("Initializing Supabase client")
    return create_client(
        settings.supabase_url,  # type: ignore[arg-type]
        settings.supabase_service_key,  # type: ignore[arg-type]
    )


class SupabaseService:
    """Service class for Supabase database, vector, and storage operations."""

    def __init__(self, client: Optional[Client] = None):
        self.client = client if client is not None else get_supabase_client()
        self.settings = get_settings()
        self._bucket_verified = False

    def _client_cache_key(self) -> object:
        return id(self.client)

    def _is_bucket_verified(self) -> bool:
        if self._bucket_verified:
            return True
        try:
            verified = _VERIFIED_BUCKETS.get(self.client)
            return bool(verified and self.settings.storage_bucket in verified)
        except TypeError:
            return False

    def _mark_bucket_verified(self) -> None:
        self._bucket_verified = True
        try:
            _VERIFIED_BUCKETS.setdefault(self.client, set()).add(self.settings.storage_bucket)
        except TypeError:
            pass

    def _invalidate_chunk_cache(self, project_id: str, file_name: Optional[str] = None) -> None:
        ck = self._client_cache_key()
        keys_to_drop = [
            k
            for k in _FILE_CHUNK_CACHE
            if k[0] == ck and k[1] == project_id and (file_name is None or k[2] == file_name)
        ]
        for k in keys_to_drop:
            _FILE_CHUNK_CACHE.pop(k, None)

    def _invalidate_kb_cache(self) -> None:
        try:
            _KB_VECTOR_CACHE.pop(self.client, None)
        except TypeError:
            pass

    def _warn_if_truncated(self, prompt_text: str, optimized_prompt: str | None) -> None:
        if len(prompt_text) > _PROMPT_TEXT_LEGACY_LIMIT:
            logger.warning(
                "prompt_text length (%d) exceeds legacy VARCHAR(%d) limit; apply migration-v3.sql to store full text",
                len(prompt_text),
                _PROMPT_TEXT_LEGACY_LIMIT,
            )
        if optimized_prompt and len(optimized_prompt) > _OPTIMIZED_PROMPT_LEGACY_LIMIT:
            logger.warning(
                "optimized_prompt length (%d) exceeds legacy VARCHAR(%d) limit; apply migration-v3.sql to store full text",
                len(optimized_prompt),
                _OPTIMIZED_PROMPT_LEGACY_LIMIT,
            )

    def _db_user_id(self, clerk_user_id: str) -> str:
        """Map Clerk user ID string to a stable UUIDv5 for DB keys."""
        return clerk_user_id_to_uuid(clerk_user_id)

    @staticmethod
    def _is_auth_error(msg: str) -> bool:
        return "Invalid API" in msg or "JWT" in msg or "401" in msg

    # ============ User Operations ============
    async def get_user_by_id(self, user_id: str) -> dict | None:
        """Fetch user by Clerk user ID."""
        try:
            db_id = self._db_user_id(user_id)
            result = await asyncio.to_thread(
                self.client.table("users")
                .select("*")
                .eq("id", db_id)
                .limit(1)
                .execute
            )
            data = result.data or []
            return data[0] if isinstance(data, list) and len(data) > 0 else None
        except Exception as e:
            msg = str(e)
            if "406" in msg or "No rows" in msg:
                return None
            logger.error("Error fetching user: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def create_user(self, user_id: str, email: str) -> dict:
        """Create a user record (idempotent via upsert on primary key)."""
        try:
            db_id = self._db_user_id(user_id)
            result = await asyncio.to_thread(
                self.client.table("users")
                .upsert({"id": db_id, "email": email}, on_conflict="id")
                .execute
            )
            return result.data[0]
        except Exception as e:
            msg = str(e)
            logger.error("Error creating user: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def ensure_user(self, user_id: str, email: str = "") -> dict:
        """Ensure the user row exists in Supabase."""
        existing = await self.get_user_by_id(user_id)
        if existing:
            return existing
        return await self.create_user(user_id, email)

    # ============ Project Operations ============
    async def create_project(self, user_id: str, name: str) -> dict:
        """Create a new project for a user."""
        try:
            db_id = self._db_user_id(user_id)
            result = await asyncio.to_thread(
                self.client.table("projects")
                .insert({"user_id": db_id, "name": name})
                .execute
            )
            return result.data[0]
        except Exception as e:
            msg = str(e)
            logger.error("Error creating project: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def get_user_projects(self, user_id: str) -> list:
        """Get all projects for a user ordered by newest first."""
        try:
            db_id = self._db_user_id(user_id)
            result = await asyncio.to_thread(
                self.client.table("projects")
                .select("*")
                .eq("user_id", db_id)
                .order("created_at", desc=True)
                .execute
            )
            return result.data or []
        except Exception as e:
            msg = str(e)
            logger.error("Error fetching projects: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def get_project(self, project_id: str) -> dict | None:
        """Get a single project by UUID."""
        try:
            result = await asyncio.to_thread(
                self.client.table("projects")
                .select("*")
                .eq("id", project_id)
                .limit(1)
                .execute
            )
            data = result.data or []
            return data[0] if isinstance(data, list) and len(data) > 0 else None
        except Exception as e:
            msg = str(e)
            if "406" in msg or "No rows" in msg:
                return None
            logger.error("Error fetching project: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def delete_project(self, project_id: str, user_id: Optional[str] = None) -> bool:
        """Delete a project and clean up associated history, vectors, metadata, and storage files."""
        try:
            # Best-effort cleanup of stored files in Supabase Storage
            if user_id:
                try:
                    files = await self.list_project_files(user_id, project_id)
                    paths = [f["path"] for f in files if f.get("path")]
                    if paths:
                        await asyncio.to_thread(
                            self.client.storage.from_(self.settings.storage_bucket).remove,
                            paths,
                        )
                except Exception as storage_err:
                    logger.warning(
                        "Failed to remove storage files while deleting project (%s)",
                        type(storage_err).__name__,
                    )

            # Best-effort cleanup of dependent rows (also handled by ON DELETE CASCADE where present)
            for table in ("user_context_vectors", "project_context", "prompt_history"):
                try:
                    await asyncio.to_thread(
                        self.client.table(table).delete().eq("project_id", project_id).execute
                    )
                except Exception as dep_err:
                    logger.debug(
                        "Skipping cleanup on %s (%s)", table, type(dep_err).__name__
                    )

            await asyncio.to_thread(
                self.client.table("projects").delete().eq("id", project_id).execute
            )
            self._invalidate_chunk_cache(project_id)
            return True
        except Exception as e:
            msg = str(e)
            logger.error("Error deleting project: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    # ============ Prompt History Operations ============
    async def save_prompt_history(
        self,
        project_id: str,
        prompt_text: str,
        agent_used: str,
        score: int,
        optimized_prompt: str | None = None,
    ) -> dict:
        """Save a prompt to history (v1 schema compatibility)."""
        self._warn_if_truncated(prompt_text, optimized_prompt)
        try:
            result = await asyncio.to_thread(
                self.client.table("prompt_history")
                .insert(
                    {
                        "project_id": project_id,
                        "prompt_text": prompt_text[:_PROMPT_TEXT_LEGACY_LIMIT],
                        "agent_used": agent_used,
                        "score": score,
                        "optimized_prompt": (
                            optimized_prompt[:_OPTIMIZED_PROMPT_LEGACY_LIMIT]
                            if optimized_prompt
                            else None
                        ),
                    }
                )
                .execute
            )
            return result.data[0]
        except Exception as e:
            msg = str(e)
            logger.error("Error saving prompt history: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def get_prompt_history(self, project_id: str, limit: int = 20) -> list:
        """Get prompt history for a project."""
        try:
            result = await asyncio.to_thread(
                self.client.table("prompt_history")
                .select("*")
                .eq("project_id", project_id)
                .order("created_at", desc=True)
                .limit(limit)
                .execute
            )
            return result.data or []
        except Exception as e:
            msg = str(e)
            logger.error("Error fetching project prompt history: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def get_user_prompt_history(self, user_id: str, limit: int = 10) -> list:
        """Get global prompt history across all projects for a user (v1 schema)."""
        try:
            db_id = self._db_user_id(user_id)
            result = await asyncio.to_thread(
                self.client.table("prompt_history")
                .select(
                    "id,prompt_text,optimized_prompt,agent_used,score,created_at,project_id,projects!inner(user_id,name)"
                )
                .eq("projects.user_id", db_id)
                .order("created_at", desc=True)
                .limit(limit)
                .execute
            )
            return result.data or []
        except Exception as e:
            msg = str(e)
            logger.error("Error fetching global prompt history: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def enforce_global_prompt_cap(self, user_id: str, cap: int = 10) -> int:
        """Ensure a user has at most `cap` prompt history entries (v1 schema)."""
        try:
            db_id = self._db_user_id(user_id)
            result = await asyncio.to_thread(
                self.client.table("prompt_history")
                .select("id,created_at,projects!inner(user_id)")
                .eq("projects.user_id", db_id)
                .order("created_at", desc=True)
                .execute
            )
            rows = result.data or []
            if len(rows) <= cap:
                return 0
            ids_to_delete = [r["id"] for r in rows[cap:]]
            if not ids_to_delete:
                return 0
            del_result = await asyncio.to_thread(
                self.client.table("prompt_history")
                .delete()
                .in_("id", ids_to_delete)
                .execute
            )
            return len(del_result.data) if del_result.data is not None else 0
        except Exception as e:
            msg = str(e)
            logger.error("Error enforcing global prompt cap: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    # ============ V2 History Operations (user_id based) ============
    async def save_prompt_history_v2(
        self,
        user_id: str,
        prompt_text: str,
        agent_used: str,
        score: int,
        optimized_prompt: str | None = None,
        project_id: str | None = None,
        user_email: str = "",
    ) -> dict:
        """Save a prompt to history with direct user_id (project_id optional)."""
        self._warn_if_truncated(prompt_text, optimized_prompt)
        try:
            db_user_id = self._db_user_id(user_id)
            await self.ensure_user(user_id, user_email)

            record: dict = {
                "user_id": db_user_id,
                "prompt_text": prompt_text[:_PROMPT_TEXT_LEGACY_LIMIT],
                "agent_used": agent_used,
                "score": score,
                "optimized_prompt": (
                    optimized_prompt[:_OPTIMIZED_PROMPT_LEGACY_LIMIT]
                    if optimized_prompt
                    else None
                ),
            }
            if project_id:
                record["project_id"] = project_id

            result = await asyncio.to_thread(
                self.client.table("prompt_history").insert(record).execute
            )
            return result.data[0]
        except Exception as e:
            msg = str(e)
            logger.error("Error saving prompt history v2: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def get_user_prompt_history_v2(
        self,
        user_id: str,
        limit: int = 10,
        project_id: str | None = None,
    ) -> list:
        """Get prompt history for a user via user_id column, optionally filtered by project."""
        try:
            db_id = self._db_user_id(user_id)
            query = (
                self.client.table("prompt_history")
                .select(
                    "id,prompt_text,optimized_prompt,agent_used,score,created_at,project_id,projects(name)"
                )
                .eq("user_id", db_id)
            )
            if project_id:
                query = query.eq("project_id", project_id)

            result = await asyncio.to_thread(
                query.order("created_at", desc=True).limit(limit).execute
            )
            data = result.data or []
            for item in data:
                projects_obj = item.pop("projects", None)
                item["project_name"] = (
                    projects_obj.get("name") if isinstance(projects_obj, dict) else None
                )
            return data
        except Exception as e:
            msg = str(e)
            logger.error("Error fetching prompt history v2: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def enforce_global_prompt_cap_v2(self, user_id: str, cap: int = 10) -> int:
        """Ensure a user has at most `cap` prompt history entries (v2 schema)."""
        try:
            db_id = self._db_user_id(user_id)
            result = await asyncio.to_thread(
                self.client.table("prompt_history")
                .select("id,created_at")
                .eq("user_id", db_id)
                .order("created_at", desc=True)
                .execute
            )
            rows = result.data or []
            if len(rows) <= cap:
                return 0
            ids_to_delete = [r["id"] for r in rows[cap:]]
            if not ids_to_delete:
                return 0
            del_result = await asyncio.to_thread(
                self.client.table("prompt_history").delete().in_("id", ids_to_delete).execute
            )
            return len(del_result.data) if del_result.data is not None else 0
        except Exception as e:
            msg = str(e)
            logger.error("Error enforcing global prompt cap v2: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    # ============ Knowledge Vector Operations ============
    async def has_knowledge_vectors(self) -> bool:
        """Cached check whether knowledge_vectors contains at least one row."""
        now = time.monotonic()
        try:
            cached = _KB_VECTOR_CACHE.get(self.client)
            if cached is not None and cached[1] > now:
                return cached[0]
        except TypeError:
            pass

        try:
            result = await asyncio.to_thread(
                self.client.table("knowledge_vectors").select("id").limit(1).execute
            )
            has_rows = bool(result.data)
            ttl = _KB_NONEMPTY_TTL_SECONDS if has_rows else _KB_EMPTY_TTL_SECONDS
            try:
                _KB_VECTOR_CACHE[self.client] = (has_rows, now + ttl)
            except TypeError:
                pass
            return has_rows
        except Exception as e:
            logger.warning("Knowledge vector existence check failed (%s)", type(e).__name__)
            try:
                _KB_VECTOR_CACHE[self.client] = (False, now + _KB_EMPTY_TTL_SECONDS)
            except TypeError:
                pass
            return False

    async def store_vectors(
        self,
        embeddings: list[list[float]],
        summaries: list[str],
        metadata: list[dict],
    ) -> list:
        """Store vectors in the shared knowledge_vectors table."""
        try:
            records = [
                {
                    "embedding": emb,
                    "chunk_summary": summary[:255],
                    "metadata": meta,
                }
                for emb, summary, meta in zip(embeddings, summaries, metadata)
            ]
            result = await asyncio.to_thread(
                self.client.table("knowledge_vectors").insert(records).execute
            )
            self._invalidate_kb_cache()
            return result.data or []
        except Exception as e:
            msg = str(e)
            logger.error("Error storing knowledge vectors: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def clear_knowledge_vectors(self) -> None:
        """Delete all rows from knowledge_vectors (used before re-seeding)."""
        try:
            await asyncio.to_thread(
                self.client.table("knowledge_vectors").delete().neq(
                    "id", "00000000-0000-0000-0000-000000000000"
                ).execute
            )
            self._invalidate_kb_cache()
        except Exception as e:
            logger.error("Error clearing knowledge vectors: %s", type(e).__name__)
            raise

    async def search_vectors(
        self,
        query_embedding: list[float],
        match_threshold: float = 0.3,
        match_count: int = 5,
    ) -> list:
        """Search shared knowledge_vectors using pgvector cosine similarity."""
        try:
            result = await asyncio.to_thread(
                self.client.rpc(
                    "match_knowledge_vectors",
                    {
                        "query_embedding": query_embedding,
                        "match_threshold": match_threshold,
                        "match_count": match_count,
                    },
                ).execute
            )
            return result.data or []
        except Exception as e:
            logger.warning("Knowledge vector search unavailable (%s)", type(e).__name__)
            return []

    # ============ Project Context Metadata Operations ============
    async def upsert_project_context_record(
        self,
        project_id: str,
        storage_path: str,
        file_name: str,
        file_type: str,
        file_size_bytes: int,
        processed: bool = False,
    ) -> dict | None:
        """Atomically record or update metadata in the project_context table."""
        payload = {
            "project_id": project_id,
            "storage_path": storage_path,
            "file_name": file_name,
            "file_type": file_type[:50],
            "file_size_bytes": file_size_bytes,
            "processed": processed,
        }
        try:
            res = await asyncio.to_thread(
                self.client.table("project_context")
                .upsert(payload, on_conflict="project_id,file_name")
                .execute
            )
            return res.data[0] if res.data else None
        except Exception as upsert_err:
            err_msg = str(upsert_err).lower()
            if "no unique" not in err_msg and "42p10" not in err_msg and "on conflict" not in err_msg:
                raise
            logger.warning(
                "project_context lacks UNIQUE(project_id, file_name); falling back to select+update (apply migration-v3.sql)"
            )
            existing = await asyncio.to_thread(
                self.client.table("project_context")
                .select("id")
                .eq("project_id", project_id)
                .eq("file_name", file_name)
                .limit(1)
                .execute
            )
            if existing.data:
                record_id = existing.data[0]["id"]
                res = await asyncio.to_thread(
                    self.client.table("project_context")
                    .update(payload)
                    .eq("id", record_id)
                    .execute
                )
                return res.data[0] if res.data else None

            res = await asyncio.to_thread(
                self.client.table("project_context").insert(payload).execute
            )
            return res.data[0] if res.data else None

    async def delete_project_context_record(self, project_id: str, file_name: str) -> None:
        """Delete metadata record for a specific file from project_context."""
        try:
            await asyncio.to_thread(
                self.client.table("project_context")
                .delete()
                .eq("project_id", project_id)
                .eq("file_name", file_name)
                .execute
            )
        except Exception as e:
            logger.warning("Failed deleting project_context record (%s)", type(e).__name__)

    # ============ Storage Operations ============
    async def ensure_bucket_exists(self) -> bool:
        """Ensure the private storage bucket exists, caching success."""
        if self._is_bucket_verified():
            return True
        try:
            buckets = await asyncio.to_thread(self.client.storage.list_buckets)
            bucket_names = [b.name for b in buckets]

            if self.settings.storage_bucket not in bucket_names:
                logger.info("Creating storage bucket: %s", self.settings.storage_bucket)
                await asyncio.to_thread(
                    self.client.storage.create_bucket,
                    self.settings.storage_bucket,
                    options={"public": False},
                )
            self._mark_bucket_verified()
            return True
        except Exception as e:
            logger.error("Error ensuring bucket exists: %s", type(e).__name__)
            return False

    async def upload_file(self, file_path: str, file_content: bytes, user_id: str) -> str:
        """Upload file to private Supabase Storage scoped by user UUID."""
        try:
            await self.ensure_bucket_exists()
            storage_path = f"{self._db_user_id(user_id)}/{file_path}"

            await asyncio.to_thread(
                self.client.storage.from_(self.settings.storage_bucket).upload,
                storage_path,
                file_content,
                {"content-type": "application/octet-stream", "upsert": "true"},
            )
            # Invalidate any cached chunks for the replaced file
            parts = file_path.split("/", 1)
            if len(parts) == 2:
                self._invalidate_chunk_cache(parts[0], parts[1])
            return storage_path
        except Exception as e:
            error_msg = str(e)
            logger.error("Error uploading file: %s", type(e).__name__)
            if "Bucket not found" in error_msg:
                raise ValueError(
                    "Storage bucket not configured. Create the 'user-files' bucket in Supabase."
                ) from e
            if self._is_auth_error(error_msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def get_signed_file_url(self, storage_path: str, expires_in: int = 3600) -> str:
        """Generate a short-lived signed URL for a file in the private bucket."""
        try:
            result = await asyncio.to_thread(
                self.client.storage.from_(self.settings.storage_bucket).create_signed_url,
                storage_path,
                expires_in,
            )
            if isinstance(result, dict):
                return result.get("signedURL") or result.get("signedUrl") or ""
            return str(result)
        except Exception as e:
            msg = str(e)
            logger.error("Error creating signed file URL: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def delete_file(self, storage_path: str) -> bool:
        """Delete a file from storage, returning True when a file was actually removed."""
        try:
            result = await asyncio.to_thread(
                self.client.storage.from_(self.settings.storage_bucket).remove,
                [storage_path],
            )
            if isinstance(result, list):
                return len(result) > 0
            return bool(result)
        except Exception as e:
            msg = str(e)
            logger.error("Error deleting file: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def delete_project_file(self, user_id: str, project_id: str, file_name: str) -> bool:
        """Delete a project file from storage, its vectors, and metadata record."""
        db_user_id = self._db_user_id(user_id)
        storage_path = f"{db_user_id}/{project_id}/{file_name}"
        deleted = await self.delete_file(storage_path)
        self._invalidate_chunk_cache(project_id, file_name)
        if not deleted:
            return False
        try:
            await self.delete_user_context_vectors_for_file(user_id, project_id, file_name)
        except Exception as e:
            logger.warning("Failed deleting vectors for %s (%s)", file_name, type(e).__name__)
        await self.delete_project_context_record(project_id, file_name)
        return True

    async def list_project_files(self, user_id: str, project_id: str) -> list[dict]:
        """List all files uploaded for a user's project (paginated)."""
        try:
            db_user_id = self._db_user_id(user_id)
            storage_prefix = f"{db_user_id}/{project_id}"
            results: list[dict] = []
            offset = 0

            while True:
                page = await asyncio.to_thread(
                    self.client.storage.from_(self.settings.storage_bucket).list,
                    storage_prefix,
                    {"limit": _STORAGE_LIST_PAGE_SIZE, "offset": offset},
                )
                batch = page or []
                for f in batch:
                    name = f.get("name")
                    if not name or name == ".emptyFolderPlaceholder":
                        continue
                    # Skip nested virtual folders (id is None in Supabase Storage list response)
                    if f.get("id") is None and not f.get("metadata"):
                        continue
                    results.append(
                        {
                            "name": name,
                            "size": (f.get("metadata") or {}).get("size", 0),
                            "created_at": f.get("created_at"),
                            "path": f"{storage_prefix}/{name}",
                        }
                    )
                if len(batch) < _STORAGE_LIST_PAGE_SIZE:
                    break
                offset += _STORAGE_LIST_PAGE_SIZE

            return results
        except Exception as e:
            logger.warning("Error listing project files: %s", type(e).__name__)
            return []

    async def get_file_content(self, storage_path: str) -> bytes | None:
        """Download file content from storage."""
        try:
            return await asyncio.to_thread(
                self.client.storage.from_(self.settings.storage_bucket).download,
                storage_path,
            )
        except Exception as e:
            logger.warning("Error downloading file (%s)", type(e).__name__)
            return None

    async def get_project_context_chunks(
        self,
        user_id: str,
        project_id: str,
        query: str = "",
        max_files: int = 8,
    ) -> list[dict]:
        """Download, extract, and chunk supported project files concurrently with caching."""
        from app.services.ingestion import FileIngestionService

        ingestion = FileIngestionService(supabase=self)
        files = await self.list_project_files(user_id, project_id)
        if not files:
            return []

        eligible = [
            f
            for f in files[:max_files]
            if f.get("path")
            and f.get("name")
            and ingestion.get_extension(f["name"]) in ingestion.SUPPORTED_EXTENSIONS
        ]
        if not eligible:
            return []

        client_key = self._client_cache_key()
        max_chunks = self.settings.max_chunks_per_file
        sem = asyncio.Semaphore(4)

        async def _load_one(file_info: dict) -> list[dict]:
            file_path = file_info["path"]
            file_name = file_info["name"]
            cache_key = (
                client_key,
                project_id,
                file_name,
                file_info.get("size"),
                file_info.get("created_at"),
            )
            cached = _FILE_CHUNK_CACHE.get(cache_key)
            if cached is not None:
                _FILE_CHUNK_CACHE.move_to_end(cache_key)
                return cached

            async with sem:
                content = await self.get_file_content(file_path)
            if not content:
                return []

            try:
                text = await asyncio.to_thread(ingestion.extract_text, content, file_name)
                if not text.strip():
                    return []
                chunks = await asyncio.to_thread(
                    ingestion.chunk_text, text, max_chunks=max_chunks
                )
                records = [
                    {
                        "file_name": file_name,
                        "content_text": chunk,
                        "chunk_index": idx,
                    }
                    for idx, chunk in enumerate(chunks)
                ]
                _FILE_CHUNK_CACHE[cache_key] = records
                _FILE_CHUNK_CACHE.move_to_end(cache_key)
                while len(_FILE_CHUNK_CACHE) > _CHUNK_CACHE_MAX_ENTRIES:
                    _FILE_CHUNK_CACHE.popitem(last=False)
                return records
            except Exception as e:
                logger.warning("Failed to extract context from %s (%s)", file_name, type(e).__name__)
                return []

        per_file_chunks = await asyncio.gather(*(_load_one(f) for f in eligible))
        all_chunks: list[dict] = []
        for file_chunks in per_file_chunks:
            all_chunks.extend(file_chunks)
        return all_chunks

    async def get_project_context_text(
        self,
        user_id: str,
        project_id: str,
        query: str = "",
        max_tokens: Optional[int] = None,
    ) -> str:
        """Retrieve relevant project context via TF-IDF cosine similarity within a token budget."""
        from app.services.retrieval import TfidfIndex, assemble_within_budget

        budget = max_tokens or self.settings.max_project_context_tokens
        chunks = await self.get_project_context_chunks(user_id, project_id, query=query)
        if not chunks:
            return ""

        if query.strip():
            index = TfidfIndex(chunks, text_fn=lambda c: f"{c['file_name']} {c['content_text']}")
            ranked = index.search(query, top_k=self.settings.rag_match_count, min_score=0.05)
            selected = [c for c, _ in ranked]
            # If query has no lexical overlap (e.g., very vague prompt), include top chunks safely
            if not selected:
                selected = chunks[:2]
        else:
            selected = chunks[:3]

        sections = [
            f"=== File: {c['file_name']} (chunk {c['chunk_index'] + 1}) ===\n{c['content_text']}"
            for c in selected
        ]
        return assemble_within_budget(sections, max_tokens=budget)

    # ============ User Context Vector Operations ============
    async def store_user_context_vectors(
        self,
        user_id: str,
        project_id: str | None,
        embeddings: list[list[float]],
        texts: list[str],
        file_name: str,
        metadata: list[dict] | None = None,
    ) -> list:
        """Store context vectors for a user/project in user_context_vectors."""
        try:
            db_user_id = self._db_user_id(user_id)
            records = []
            for i, (emb, text) in enumerate(zip(embeddings, texts)):
                record: dict = {
                    "user_id": db_user_id,
                    "embedding": emb,
                    "content_text": text[:5000],
                    "file_name": file_name,
                    "metadata": metadata[i] if metadata else {},
                }
                if project_id:
                    record["project_id"] = project_id
                records.append(record)

            result = await asyncio.to_thread(
                self.client.table("user_context_vectors").insert(records).execute
            )
            return result.data or []
        except Exception as e:
            msg = str(e)
            logger.error("Error storing user context vectors: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise

    async def search_user_context(
        self,
        user_id: str,
        query_embedding: list[float],
        project_id: str | None = None,
        match_threshold: float = 0.3,
        match_count: int = 5,
    ) -> list:
        """Search user context vectors using pgvector cosine similarity."""
        try:
            db_user_id = self._db_user_id(user_id)
            params: dict = {
                "query_embedding": query_embedding,
                "p_user_id": db_user_id,
                "match_threshold": match_threshold,
                "match_count": match_count,
            }
            if project_id:
                params["p_project_id"] = project_id

            result = await asyncio.to_thread(
                self.client.rpc("match_user_context_vectors", params).execute
            )
            return result.data or []
        except Exception as e:
            logger.warning("User context vector search unavailable (%s)", type(e).__name__)
            return []

    async def delete_user_context_vectors_for_file(
        self,
        user_id: str,
        project_id: str,
        file_name: str,
    ) -> int:
        """Delete previously indexed vectors for a single project file (before re-upload)."""
        try:
            db_user_id = self._db_user_id(user_id)
            result = await asyncio.to_thread(
                self.client.table("user_context_vectors")
                .delete()
                .eq("user_id", db_user_id)
                .eq("project_id", project_id)
                .eq("file_name", file_name)
                .execute
            )
            return len(result.data or [])
        except Exception as e:
            logger.warning("Error deleting vectors for file (%s)", type(e).__name__)
            return 0

    async def delete_user_context_vectors(
        self, user_id: str, project_id: str | None = None
    ) -> int:
        """Delete context vectors for a user (optionally scoped to a project)."""
        try:
            db_user_id = self._db_user_id(user_id)
            query = self.client.table("user_context_vectors").delete().eq("user_id", db_user_id)
            if project_id:
                query = query.eq("project_id", project_id)
            result = await asyncio.to_thread(query.execute)
            return len(result.data or [])
        except Exception as e:
            msg = str(e)
            logger.error("Error deleting user context vectors: %s", type(e).__name__)
            if self._is_auth_error(msg):
                raise ValueError("Supabase authentication failed. Check API keys.") from e
            raise


def get_supabase_service() -> SupabaseService:
    """FastAPI dependency returning a configured SupabaseService."""
    return SupabaseService()


def get_optional_supabase_service() -> Optional[SupabaseService]:
    """FastAPI dependency returning SupabaseService if configured, else None (for Guest Mode)."""
    settings = get_settings()
    if not settings.is_supabase_configured:
        return None
    try:
        return SupabaseService()
    except Exception as e:
        logger.warning("Optional Supabase initialization failed (%s)", type(e).__name__)
        return None

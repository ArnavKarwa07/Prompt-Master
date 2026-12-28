"""
File Ingestion Service
Handles validation, text extraction, token-based chunking with overlap,
embedding generation, and storage in Supabase Storage / pgvector.
"""
import asyncio
import io
import logging
from pathlib import Path
from typing import Optional
import zipfile

from docx import Document
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import get_settings
from app.core.security import sanitize_filename
from app.core.supabase_client import SupabaseService, get_supabase_service
from app.services.embeddings import EmbeddingError, EmbeddingService, get_embedding_service
from app.services.retrieval import _get_encoding

logger = logging.getLogger(__name__)

MAX_DOCX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024  # 25 MB zip-bomb guard
MAX_PDF_PAGES = 100
MAX_EXTRACTED_TEXT_CHARS = 500_000

TEXT_EXTENSIONS = frozenset({
    ".txt", ".md", ".csv", ".json", ".py", ".js", ".ts",
    ".tsx", ".jsx", ".html", ".css", ".sql", ".yaml", ".yml", ".xml",
})
BINARY_DOC_EXTENSIONS = frozenset({".pdf", ".docx"})
SUPPORTED_EXTENSIONS = TEXT_EXTENSIONS | BINARY_DOC_EXTENSIONS


class FileIngestionService:
    """Service for validating, extracting, chunking, and indexing uploaded context files."""

    SUPPORTED_EXTENSIONS = SUPPORTED_EXTENSIONS

    def __init__(
        self,
        supabase: Optional[SupabaseService] = None,
        embedding_service: Optional[EmbeddingService] = None,
    ):
        self.settings = get_settings()
        self._supabase = supabase
        self._embedding_service = embedding_service

    @property
    def supabase(self) -> SupabaseService:
        if self._supabase is None:
            self._supabase = get_supabase_service()
        return self._supabase

    @property
    def embedding_service(self) -> EmbeddingService:
        if self._embedding_service is None:
            self._embedding_service = get_embedding_service()
        return self._embedding_service

    @classmethod
    def get_extension(cls, filename: str) -> str:
        return Path(filename).suffix.lower()

    @classmethod
    def validate_file(cls, file_content: bytes, filename: str, max_size_mb: int = 5) -> str:
        """Validate filename, extension, non-empty content, and size. Returns safe filename."""
        safe_name = sanitize_filename(filename)
        ext = cls.get_extension(safe_name)

        if ext not in cls.SUPPORTED_EXTENSIONS:
            supported = ", ".join(sorted(cls.SUPPORTED_EXTENSIONS))
            raise ValueError(
                f"Unsupported file type '{ext or 'none'}'. Supported formats: {supported}"
            )
        if not file_content or len(file_content) == 0:
            raise ValueError("Uploaded file is empty")

        max_bytes = max_size_mb * 1024 * 1024
        if len(file_content) > max_bytes:
            raise ValueError(f"File size exceeds {max_size_mb}MB limit")

        return safe_name

    def extract_text(self, file_content: bytes, filename: str) -> str:
        """Extract text content from supported file formats."""
        if not file_content:
            raise ValueError("File content is empty")

        ext = self.get_extension(filename)

        if ext in TEXT_EXTENSIONS:
            return self._extract_text_bytes(file_content)
        if ext == ".pdf":
            return self._extract_pdf(file_content)
        if ext == ".docx":
            return self._extract_docx(file_content)

        supported = ", ".join(sorted(self.SUPPORTED_EXTENSIONS))
        raise ValueError(
            f"Unsupported file type '{ext or 'none'}'. Supported formats: {supported}"
        )

    def _extract_text_bytes(self, content: bytes) -> str:
        """Decode plain text/code files with UTF-8 BOM and Latin-1 fallback."""
        # Reject likely binary payloads containing NUL bytes
        if b"\x00" in content[:4096]:
            raise ValueError("File appears to be binary rather than valid text")
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                return content.decode(encoding)
            except UnicodeDecodeError:
                continue
        return content.decode("utf-8", errors="ignore")

    def _extract_pdf(self, content: bytes) -> str:
        """Extract text from a PDF file with page and text-size caps."""
        try:
            reader = PdfReader(io.BytesIO(content))
            if reader.is_encrypted:
                raise ValueError("Encrypted PDF files are not supported")
            if len(reader.pages) > MAX_PDF_PAGES:
                raise ValueError(
                    f"PDF exceeds maximum supported page count ({MAX_PDF_PAGES} pages)"
                )
            text_parts: list[str] = []
            total_chars = 0
            for page in reader.pages:
                page_text = (page.extract_text() or "").strip()
                if not page_text:
                    continue
                remaining = MAX_EXTRACTED_TEXT_CHARS - total_chars
                if remaining <= 0:
                    logger.warning(
                        "PDF text extraction truncated at %d characters",
                        MAX_EXTRACTED_TEXT_CHARS,
                    )
                    break
                if len(page_text) > remaining:
                    page_text = page_text[:remaining]
                    logger.warning(
                        "PDF text extraction truncated at %d characters",
                        MAX_EXTRACTED_TEXT_CHARS,
                    )
                text_parts.append(page_text)
                total_chars += len(page_text)
            return "\n\n".join(text_parts)
        except ValueError:
            raise
        except (PdfReadError, Exception) as e:
            raise ValueError(f"Could not read PDF file: {type(e).__name__}") from e

    def _extract_docx(self, content: bytes) -> str:
        """Extract paragraphs and table text from a DOCX file with zip-bomb protection."""
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise ValueError(
                        "DOCX archive exceeds maximum allowed uncompressed size (25 MB)"
                    )

            doc = Document(io.BytesIO(content))
            parts: list[str] = []
            total_chars = 0
            for p in doc.paragraphs:
                text = p.text.strip()
                if not text:
                    continue
                remaining = MAX_EXTRACTED_TEXT_CHARS - total_chars
                if remaining <= 0:
                    break
                chunk = text[:remaining]
                parts.append(chunk)
                total_chars += len(chunk)
            if total_chars < MAX_EXTRACTED_TEXT_CHARS:
                for table in doc.tables:
                    for row in table.rows:
                        cells = [c.text.strip() for c in row.cells if c.text.strip()]
                        if not cells:
                            continue
                        row_text = " | ".join(cells)
                        remaining = MAX_EXTRACTED_TEXT_CHARS - total_chars
                        if remaining <= 0:
                            break
                        chunk = row_text[:remaining]
                        parts.append(chunk)
                        total_chars += len(chunk)
                    if total_chars >= MAX_EXTRACTED_TEXT_CHARS:
                        break
            return "\n\n".join(parts)
        except ValueError:
            raise
        except (zipfile.BadZipFile, Exception) as e:
            raise ValueError(f"Could not read DOCX file: {type(e).__name__}") from e

    def chunk_text(
        self,
        text: str,
        max_tokens: Optional[int] = None,
        overlap_tokens: Optional[int] = None,
        max_chunks: Optional[int] = None,
    ) -> list[str]:
        """Split text into overlapping token-based chunks without dropping tail tokens."""
        cleaned = (text or "").strip()
        if not cleaned:
            return []

        max_tokens = max_tokens if max_tokens is not None else self.settings.max_chunk_size
        overlap_tokens = overlap_tokens if overlap_tokens is not None else self.settings.chunk_overlap
        max_chunks = max_chunks if max_chunks is not None else self.settings.max_chunks_per_file

        if max_tokens <= 0:
            raise ValueError("max_tokens must be greater than 0")
        if overlap_tokens < 0 or overlap_tokens >= max_tokens:
            raise ValueError("overlap_tokens must be >= 0 and < max_tokens")

        step = max_tokens - overlap_tokens
        enc = _get_encoding()

        if enc is not None:
            tokens = enc.encode(cleaned)
            if not tokens:
                return []
            chunks: list[str] = []
            start = 0
            while start < len(tokens) and len(chunks) < max_chunks:
                end = min(start + max_tokens, len(tokens))
                chunk_text = enc.decode(tokens[start:end]).strip()
                if chunk_text:
                    chunks.append(chunk_text)
                if end >= len(tokens):
                    break
                start += step
            return chunks

        # Offline fallback: whitespace word chunking (~1.3 tokens/word)
        words = cleaned.split()
        if not words:
            return []
        max_words = max(1, int(max_tokens / 1.3))
        overlap_words = min(max_words - 1, max(0, int(overlap_tokens / 1.3)))
        word_step = max(1, max_words - overlap_words)

        chunks = []
        start = 0
        while start < len(words) and len(chunks) < max_chunks:
            end = min(start + max_words, len(words))
            chunks.append(" ".join(words[start:end]))
            if end >= len(words):
                break
            start += word_step
        return chunks

    def generate_summary(self, chunk: str, max_length: int = 255) -> str:
        """Generate a concise word-boundary extractive summary of a chunk."""
        summary = chunk.strip().replace("\n", " ")
        if len(summary) <= max_length:
            return summary
        cut = summary[: max_length - 3]
        last_space = cut.rfind(" ")
        if last_space > max_length * 0.7:
            cut = cut[:last_space]
        return cut.rstrip() + "..."

    async def process_file(
        self,
        file_content: bytes,
        filename: str,
        user_id: str,
        project_id: str,
    ) -> dict:
        """Full ingestion pipeline:

        1. Validate filename, extension, size, and non-empty payload.
        2. Extract text (fails fast on corrupt/encrypted files before storing).
        3. Chunk text with token-based overlap.
        4. Upload raw file to Supabase Storage.
        5. Record metadata in `project_context` (non-fatal if table absent).
        6. Replace old vectors for this file and store new embeddings when
           an embedding provider is configured.
        """
        safe_filename = self.validate_file(
            file_content, filename, max_size_mb=self.settings.max_upload_size_mb
        )

        # Extract and validate readable text off the event loop before uploading
        text = await asyncio.to_thread(self.extract_text, file_content, safe_filename)
        if not text.strip():
            raise ValueError(
                "No extractable text found in file (for example, scanned/image-only PDFs are not supported)"
            )

        chunks = await asyncio.to_thread(self.chunk_text, text)
        if not chunks:
            raise ValueError("File did not yield any text chunks")

        # Upload raw file to Supabase Storage
        storage_path = await self.supabase.upload_file(
            file_path=f"{project_id}/{safe_filename}",
            file_content=file_content,
            user_id=user_id,
        )

        vectors_stored = 0
        status = "stored_without_embeddings"
        retrieval_mode = "tfidf_fallback"
        message = (
            "File uploaded and chunked. Vector embeddings skipped because no "
            "EMBEDDING_API_KEY / OPENAI_API_KEY is configured; retrieval will use "
            "TF-IDF cosine similarity over uploaded file text."
        )

        if self.embedding_service.is_available:
            try:
                embeddings = await self.embedding_service.embed_texts(chunks)
                metadata_list = [
                    {
                        "project_id": project_id,
                        "filename": safe_filename,
                        "storage_path": storage_path,
                        "chunk_index": i,
                        "total_chunks": len(chunks),
                        "embedding_model": self.embedding_service.model,
                    }
                    for i in range(len(chunks))
                ]

                # Remove old vectors for this exact file before inserting fresh ones
                await self.supabase.delete_user_context_vectors_for_file(
                    user_id=user_id,
                    project_id=project_id,
                    file_name=safe_filename,
                )

                stored = await self.supabase.store_user_context_vectors(
                    user_id=user_id,
                    project_id=project_id,
                    embeddings=embeddings,
                    texts=chunks,
                    file_name=safe_filename,
                    metadata=metadata_list,
                )
                vectors_stored = len(stored)
                status = "indexed"
                retrieval_mode = "vector"
                message = (
                    f"File uploaded and indexed with {vectors_stored} vector chunk(s) "
                    f"using {self.embedding_service.model}."
                )
            except EmbeddingError as e:
                logger.warning("Embedding generation failed for %s: %s", safe_filename, str(e))
                status = "stored_embedding_failed"
                retrieval_mode = "tfidf_fallback"
                message = (
                    f"File uploaded, but embedding generation failed ({e}). "
                    "Retrieval will fall back to TF-IDF cosine similarity."
                )
            except Exception as e:
                logger.warning(
                    "Vector storage failed for %s (%s); falling back to TF-IDF",
                    safe_filename,
                    type(e).__name__,
                )
                status = "stored_embedding_failed"
                retrieval_mode = "tfidf_fallback"
                message = (
                    "File uploaded, but vector storage is unavailable. "
                    "Check that migration-v2.sql has been applied. Retrieval will fall back to TF-IDF."
                )

        # Best-effort metadata record in project_context table
        try:
            await self.supabase.upsert_project_context_record(
                project_id=project_id,
                storage_path=storage_path,
                file_name=safe_filename,
                file_type=self.get_extension(safe_filename).lstrip("."),
                file_size_bytes=len(file_content),
                processed=(vectors_stored > 0),
            )
        except Exception as e:
            logger.debug("Skipping project_context metadata update: %s", type(e).__name__)

        return {
            "storage_path": storage_path,
            "filename": safe_filename,
            "chunks_created": len(chunks),
            "vectors_stored": vectors_stored,
            "status": status,
            "retrieval_mode": retrieval_mode,
            "message": message,
        }


def get_ingestion_service() -> FileIngestionService:
    """Dependency injection for FileIngestionService."""
    return FileIngestionService()

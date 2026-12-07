import asyncio
from email.parser import BytesParser
from email.policy import default as email_policy
import io
import json
from pathlib import Path
import re

import docx
from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
import httpx

from app.api.dependencies import ServiceContainer, get_container
from app.api.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationCreateRequest,
    ConversationRenameRequest,
    IngestionTriggerResponse,
    MessageFeedbackRequest,
)
from app.core.config import settings
from app.core.constants import SUPPORTED_DOCUMENT_EXTENSIONS
from app.core.exceptions import (
    DocumentValidationError,
    QueueBusyError,
    RateLimitExceededError,
    ResourceNotFoundError,
)
from app.core.logger import logger
from app.loaders.document_loader import DocumentLoader

router = APIRouter()
api_router = APIRouter(prefix="/api/v1")

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def _sanitize_manual_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "").name.strip()
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip(". ")
    if not cleaned:
        raise DocumentValidationError("Filename is required.")
    if Path(cleaned).suffix.lower() not in SUPPORTED_DOCUMENT_EXTENSIONS:
        supported = ", ".join(SUPPORTED_DOCUMENT_EXTENSIONS)
        raise DocumentValidationError(f"Only {supported} manual files are supported.")
    return cleaned


def _validate_manual_payload(filename: str, payload: bytes) -> None:
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if not payload:
        raise DocumentValidationError("Uploaded manual file is empty.")
    if len(payload) > max_bytes:
        raise DocumentValidationError(
            f"File exceeds maximum upload size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        if not payload.lstrip().startswith(b"%PDF"):
            raise DocumentValidationError("Uploaded file is not a valid PDF document.")
    elif ext == ".docx":
        if not payload.startswith(b"PK"):
            raise DocumentValidationError("Uploaded file is not a valid DOCX document.")
        try:
            docx.Document(io.BytesIO(payload))
        except Exception as exc:
            raise DocumentValidationError(f"Invalid DOCX document: {exc}") from exc


def _extract_uploaded_manual(
    content_type: str,
    body: bytes,
    fallback_name: str | None,
) -> tuple[str, bytes]:
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if not body:
        raise DocumentValidationError("Uploaded file is empty.")
    if len(body) > max_bytes:
        raise DocumentValidationError(
            f"File exceeds maximum upload size of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    lower_ct = (content_type or "").lower()
    if "multipart/form-data" in lower_ct:
        raw_message = (
            b"Content-Type: "
            + content_type.encode("latin-1", errors="ignore")
            + b"\r\nMIME-Version: 1.0\r\n\r\n"
            + body
        )
        parsed = BytesParser(policy=email_policy).parsebytes(raw_message)
        for part in parsed.iter_parts():
            if part.get_content_disposition() != "form-data":
                continue
            field_name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            if field_name == "file" or filename:
                payload = part.get_payload(decode=True) or b""
                safe_name = _sanitize_manual_filename(filename or fallback_name)
                _validate_manual_payload(safe_name, payload)
                return safe_name, payload
        raise DocumentValidationError("Missing 'file' field in multipart upload.")

    safe_name = _sanitize_manual_filename(fallback_name)
    _validate_manual_payload(safe_name, body)
    return safe_name, body


def _run_file_ingestion_job(
    container: ServiceContainer,
    file_path: Path,
    job_id: str,
    force: bool = False,
) -> None:
    try:
        container.ingestion_service.ingest_file(file_path, force=force, job_id=job_id)
    except Exception as exc:
        logger.exception(f"Background ingestion failed for {file_path.name}: {exc}")


def _run_full_ingestion_job(container: ServiceContainer, job_id: str) -> None:
    try:
        container.ingestion_service.ingest(raise_if_empty=False, job_id=job_id)
    except Exception as exc:
        logger.exception(f"Background full ingestion failed: {exc}")
        container.chat_repository.update_job(
            job_id,
            status="failed",
            stage="failed",
            error_message=str(exc),
        )


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _rate_limit_key(http_request: Request) -> str:
    forwarded = http_request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return http_request.client.host if http_request.client else "local"


def _check_rate_limit(container: ServiceContainer, http_request: Request) -> tuple[bool, int]:
    limiter = getattr(container, "rate_limiter", None)
    if limiter is None:
        return True, 0
    return limiter.check(_rate_limit_key(http_request))


# -----------------------------------
# Operational Health Endpoints
# -----------------------------------


@router.get("/health/live", tags=["Health"])
def health_live():
    return {
        "status": "live",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
    }


@router.get("/health/ready", tags=["Health"])
async def health_ready(container: ServiceContainer = Depends(get_container)):
    checks: dict[str, dict] = {}
    ready = True

    try:
        await asyncio.to_thread(container.chat_repository.ping)
        checks["database"] = {"status": "ok"}
    except Exception as exc:
        ready = False
        checks["database"] = {"status": "error", "detail": str(exc)}

    try:
        chunk_count = await asyncio.to_thread(container.chroma_repository.ping)
        checks["vector_store"] = {"status": "ok", "chunks": chunk_count}
    except Exception as exc:
        ready = False
        checks["vector_store"] = {"status": "error", "detail": str(exc)}

    ollama_info: dict = {"status": "unreachable", "models": []}
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
        if resp.status_code == 200:
            models = [item.get("name") for item in resp.json().get("models", []) if item.get("name")]
            ollama_info = {
                "status": "ok",
                "models": models,
                "llm_ready": any(m.startswith(settings.LLM_MODEL) for m in models),
                "embedding_ready": any(m.startswith(settings.EMBEDDING_MODEL) for m in models),
            }
        else:
            ollama_info = {"status": "degraded", "http_status": resp.status_code}
    except Exception as exc:
        ollama_info = {"status": "unreachable", "detail": str(exc)}

    checks["ollama"] = ollama_info
    payload = {
        "status": "ready" if ready else "not_ready",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "checks": checks,
    }
    return JSONResponse(status_code=200 if ready else 503, content=payload)


# -----------------------------------
# Chat & Streaming Endpoints
# -----------------------------------


@api_router.get("/info", tags=["System"])
async def api_info(container: ServiceContainer = Depends(get_container)):
    manuals = await asyncio.to_thread(container.ingestion_service.list_manuals)
    chunk_count = await asyncio.to_thread(container.chroma_repository.count_chunks)
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "llm_model": settings.LLM_MODEL,
        "embedding_model": settings.EMBEDDING_MODEL,
        "supported_extensions": list(SUPPORTED_DOCUMENT_EXTENSIONS),
        "top_k": settings.TOP_K,
        "mmr_lambda": settings.MMR_LAMBDA,
        "manual_count": len(manuals),
        "chunk_count": chunk_count,
    }


@api_router.post("/chat", response_model=ChatResponse, tags=["Chat"])
async def chat_v1(
    http_request: Request,
    request: ChatRequest,
    container: ServiceContainer = Depends(get_container),
):
    allowed, retry_after = _check_rate_limit(container, http_request)
    if not allowed:
        raise RateLimitExceededError(
            "Too many requests. Please wait a moment and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    question = request.question.strip()
    if not question:
        raise DocumentValidationError("Question cannot be empty.", error_code="empty_question")

    ollama_limiter = getattr(container, "ollama_limiter", None)
    if ollama_limiter is not None:
        async with ollama_limiter.slot():
            result = await container.chat_service.aask(
                question=question,
                conversation_id=request.conversation_id,
            )
    else:
        result = await container.chat_service.aask(
            question=question,
            conversation_id=request.conversation_id,
        )

    return ChatResponse(
        answer=result.answer,
        sources=result.sources,
        conversation_id=result.conversation_id,
        message_id=result.message_id,
        model=result.model,
        latency_ms=result.latency_ms,
    )


@api_router.post("/chat/stream", tags=["Chat"])
async def chat_stream_v1(
    http_request: Request,
    request: ChatRequest,
    container: ServiceContainer = Depends(get_container),
):
    allowed, retry_after = _check_rate_limit(container, http_request)
    question = request.question.strip()
    if not question:
        raise DocumentValidationError("Question cannot be empty.", error_code="empty_question")

    async def event_generator():
        if not allowed:
            yield _format_sse(
                "error",
                {
                    "message": "Too many requests. Please wait a moment and try again.",
                    "error_code": "rate_limit_exceeded",
                    "retry_after": retry_after,
                },
            )
            return

        ollama_limiter = getattr(container, "ollama_limiter", None)
        try:
            if ollama_limiter is not None:
                if ollama_limiter.is_saturated():
                    yield _format_sse("status", {"message": "Queue busy, retrying..."})
                async with ollama_limiter.slot():
                    async for item in container.chat_service.astream_ask(
                        question=question,
                        conversation_id=request.conversation_id,
                    ):
                        yield _format_sse(item["event"], item["data"])
            else:
                async for item in container.chat_service.astream_ask(
                    question=question,
                    conversation_id=request.conversation_id,
                ):
                    yield _format_sse(item["event"], item["data"])
        except QueueBusyError as exc:
            yield _format_sse(
                "error",
                {"message": str(exc), "error_code": exc.error_code},
            )
        except Exception as exc:
            logger.exception(f"Streaming error: {exc}")
            error_code = getattr(exc, "error_code", "stream_error")
            yield _format_sse(
                "error",
                {"message": str(exc), "error_code": error_code},
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# -----------------------------------
# Conversations & Feedback
# -----------------------------------


@api_router.get("/conversations", tags=["Conversations"])
def list_conversations(container: ServiceContainer = Depends(get_container)):
    return {"conversations": container.chat_repository.list_conversations()}


@api_router.post("/conversations", status_code=201, tags=["Conversations"])
def create_conversation(
    request: ConversationCreateRequest,
    container: ServiceContainer = Depends(get_container),
):
    return container.chat_repository.create_conversation(title=request.title)


@api_router.get("/conversations/{conversation_id}", tags=["Conversations"])
def get_conversation(
    conversation_id: str,
    container: ServiceContainer = Depends(get_container),
):
    return container.chat_repository.get_conversation(conversation_id)


@api_router.patch("/conversations/{conversation_id}", tags=["Conversations"])
def rename_conversation(
    conversation_id: str,
    request: ConversationRenameRequest,
    container: ServiceContainer = Depends(get_container),
):
    return container.chat_repository.rename_conversation(
        conversation_id=conversation_id,
        title=request.title,
    )


@api_router.delete("/conversations/{conversation_id}", status_code=204, tags=["Conversations"])
def delete_conversation(
    conversation_id: str,
    container: ServiceContainer = Depends(get_container),
):
    container.chat_repository.delete_conversation(conversation_id)
    return Response(status_code=204)


@api_router.post("/messages/{message_id}/feedback", tags=["Conversations"])
def submit_feedback(
    message_id: str,
    request: MessageFeedbackRequest,
    container: ServiceContainer = Depends(get_container),
):
    if request.feedback not in (-1, 0, 1):
        raise DocumentValidationError("Feedback must be -1, 0, or 1.")
    return container.chat_repository.set_message_feedback(
        message_id=message_id,
        feedback=request.feedback,
        comment=request.comment,
    )


# -----------------------------------
# Documents & Ingestion Jobs
# -----------------------------------


@api_router.get("/documents", tags=["Documents"])
def list_documents(container: ServiceContainer = Depends(get_container)):
    return {"documents": container.ingestion_service.list_manuals()}


@api_router.post(
    "/documents/upload",
    status_code=202,
    response_model=IngestionTriggerResponse,
    tags=["Documents"],
)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    sync: bool = False,
    container: ServiceContainer = Depends(get_container),
):
    body = await request.body()
    content_type = request.headers.get("content-type", "")
    fallback_name = request.headers.get("x-filename")
    safe_name, payload = _extract_uploaded_manual(content_type, body, fallback_name)

    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    target_path = settings.DATA_DIR / safe_name
    target_path.write_bytes(payload)

    job = container.chat_repository.create_job(filename=safe_name, total_files=1)
    if sync:
        container.ingestion_service.ingest_file(target_path, force=True, job_id=job["id"])
        updated = container.chat_repository.get_job(job["id"])
        return IngestionTriggerResponse(
            job_id=updated["id"],
            status=updated["status"],
            filename=safe_name,
        )

    background_tasks.add_task(
        _run_file_ingestion_job,
        container,
        target_path,
        job["id"],
        True,
    )
    return IngestionTriggerResponse(
        job_id=job["id"],
        status=job["status"],
        filename=safe_name,
    )


@api_router.post(
    "/documents/ingest",
    status_code=202,
    response_model=IngestionTriggerResponse,
    tags=["Documents"],
)
def trigger_full_ingest(
    background_tasks: BackgroundTasks,
    sync: bool = False,
    container: ServiceContainer = Depends(get_container),
):
    settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
    total = len(
        [
            p
            for p in settings.DATA_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_DOCUMENT_EXTENSIONS
        ]
    )
    job = container.chat_repository.create_job(filename=None, total_files=total)

    if sync:
        container.ingestion_service.ingest(raise_if_empty=False, job_id=job["id"])
        updated = container.chat_repository.get_job(job["id"])
        return IngestionTriggerResponse(job_id=updated["id"], status=updated["status"])

    background_tasks.add_task(_run_full_ingestion_job, container, job["id"])
    return IngestionTriggerResponse(job_id=job["id"], status=job["status"])


@api_router.post(
    "/documents/{filename}/reingest",
    status_code=202,
    response_model=IngestionTriggerResponse,
    tags=["Documents"],
)
def reingest_document(
    filename: str,
    background_tasks: BackgroundTasks,
    sync: bool = False,
    container: ServiceContainer = Depends(get_container),
):
    safe_name = _sanitize_manual_filename(filename)
    target_path = settings.DATA_DIR / safe_name
    if not target_path.exists():
        raise ResourceNotFoundError(f"Manual not found: {safe_name}")

    job = container.chat_repository.create_job(filename=safe_name, total_files=1)
    if sync:
        container.ingestion_service.ingest_file(target_path, force=True, job_id=job["id"])
        updated = container.chat_repository.get_job(job["id"])
        return IngestionTriggerResponse(
            job_id=updated["id"],
            status=updated["status"],
            filename=safe_name,
        )

    background_tasks.add_task(
        _run_file_ingestion_job,
        container,
        target_path,
        job["id"],
        True,
    )
    return IngestionTriggerResponse(
        job_id=job["id"],
        status=job["status"],
        filename=safe_name,
    )


@api_router.get("/documents/{filename}/file", tags=["Documents"])
def serve_document_file(filename: str):
    safe_name = _sanitize_manual_filename(filename)
    target_path = (settings.DATA_DIR / safe_name).resolve()
    base_dir = settings.DATA_DIR.resolve()
    if target_path.parent != base_dir or not target_path.exists():
        raise ResourceNotFoundError(f"Manual file not found: {safe_name}")

    ext = target_path.suffix.lower()
    media_type = (
        "application/pdf"
        if ext == ".pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return FileResponse(
        path=target_path,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


@api_router.get("/documents/{filename}/preview", tags=["Documents"])
def preview_document(filename: str):
    safe_name = _sanitize_manual_filename(filename)
    target_path = (settings.DATA_DIR / safe_name).resolve()
    base_dir = settings.DATA_DIR.resolve()
    if target_path.parent != base_dir or not target_path.exists():
        raise ResourceNotFoundError(f"Manual file not found: {safe_name}")

    document = DocumentLoader().load(target_path)
    return {
        "filename": safe_name,
        "file_type": document.file_type,
        "title": document.title or safe_name,
        "pages": [
            {
                "page": item.page,
                "section": item.section,
                "text": item.text,
            }
            for item in document.pages
        ],
    }


@api_router.delete("/documents/{filename}", status_code=204, tags=["Documents"])
def delete_document(
    filename: str,
    container: ServiceContainer = Depends(get_container),
):
    container.ingestion_service.delete_manual(filename)
    return Response(status_code=204)


@api_router.get("/jobs/{job_id}", tags=["Documents"])
def get_job_status(
    job_id: str,
    container: ServiceContainer = Depends(get_container),
):
    return container.chat_repository.get_job(job_id)


router.include_router(api_router)

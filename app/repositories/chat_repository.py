from datetime import datetime, timezone
import json

from sqlalchemy import desc, select

from app.core.exceptions import ResourceNotFoundError
from app.db.database import init_db
from app.db.models import (
    ConversationRecord,
    DocumentRecord,
    IngestionJobRecord,
    MessageRecord,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _serialize_message(record: MessageRecord) -> dict:
    try:
        sources = json.loads(record.sources_json or "[]")
    except json.JSONDecodeError:
        sources = []

    return {
        "id": record.id,
        "conversation_id": record.conversation_id,
        "role": record.role,
        "content": record.content,
        "sources": sources,
        "model": record.model,
        "latency_ms": record.latency_ms,
        "feedback": record.feedback,
        "feedback_comment": record.feedback_comment,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }


def _serialize_conversation(
    record: ConversationRecord,
    include_messages: bool = False,
) -> dict:
    data = {
        "id": record.id,
        "title": record.title,
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "updated_at": record.updated_at.isoformat() if record.updated_at else None,
        "message_count": len(record.messages),
    }
    if include_messages:
        data["messages"] = [_serialize_message(m) for m in record.messages]
    return data


def _serialize_document(record: DocumentRecord) -> dict:
    return {
        "id": record.id,
        "filename": record.filename,
        "file_type": record.file_type,
        "file_hash": record.file_hash,
        "file_size": record.file_size,
        "page_count": record.page_count,
        "chunk_count": record.chunk_count,
        "status": record.status,
        "error_message": record.error_message,
        "indexed_at": record.indexed_at.isoformat() if record.indexed_at else None,
        "updated_at": record.updated_at.isoformat() if record.updated_at else None,
    }


def _serialize_job(record: IngestionJobRecord) -> dict:
    return {
        "id": record.id,
        "filename": record.filename,
        "status": record.status,
        "stage": record.stage,
        "total_files": record.total_files,
        "processed_files": record.processed_files,
        "chunks_indexed": record.chunks_indexed,
        "error_message": record.error_message,
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "updated_at": record.updated_at.isoformat() if record.updated_at else None,
    }


class ChatRepository:
    """Persistence layer for conversations, messages, documents, and jobs."""

    def __init__(self, database_url: str | None = None):
        self.session_factory = init_db(database_url)

    def ping(self) -> bool:
        with self.session_factory() as session:
            session.execute(select(1))
        return True

    # -----------------------------------
    # Conversations & Messages
    # -----------------------------------

    def create_conversation(self, title: str = "New conversation") -> dict:
        clean_title = (title or "New conversation").strip()[:200] or "New conversation"
        with self.session_factory() as session:
            conversation = ConversationRecord(title=clean_title)
            session.add(conversation)
            session.commit()
            session.refresh(conversation)
            return _serialize_conversation(conversation, include_messages=True)

    def list_conversations(self, limit: int = 50) -> list[dict]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(ConversationRecord)
                .order_by(desc(ConversationRecord.updated_at))
                .limit(limit)
            ).all()
            return [_serialize_conversation(row, include_messages=False) for row in rows]

    def get_conversation(self, conversation_id: str) -> dict:
        with self.session_factory() as session:
            row = session.get(ConversationRecord, conversation_id)
            if row is None:
                raise ResourceNotFoundError(f"Conversation not found: {conversation_id}")
            return _serialize_conversation(row, include_messages=True)

    def ensure_conversation(self, conversation_id: str | None, first_question: str) -> dict:
        if conversation_id:
            return self.get_conversation(conversation_id)
        snippet = " ".join(first_question.strip().split())[:64]
        if len(first_question.strip()) > 64:
            snippet += "..."
        return self.create_conversation(title=snippet or "New conversation")

    def rename_conversation(self, conversation_id: str, title: str) -> dict:
        clean_title = title.strip()[:200]
        if not clean_title:
            clean_title = "New conversation"
        with self.session_factory() as session:
            row = session.get(ConversationRecord, conversation_id)
            if row is None:
                raise ResourceNotFoundError(f"Conversation not found: {conversation_id}")
            row.title = clean_title
            row.updated_at = _utcnow()
            session.commit()
            session.refresh(row)
            return _serialize_conversation(row, include_messages=False)

    def delete_conversation(self, conversation_id: str) -> None:
        with self.session_factory() as session:
            row = session.get(ConversationRecord, conversation_id)
            if row is None:
                raise ResourceNotFoundError(f"Conversation not found: {conversation_id}")
            session.delete(row)
            session.commit()

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        sources: list[dict] | None = None,
        model: str | None = None,
        latency_ms: int | None = None,
    ) -> dict:
        with self.session_factory() as session:
            conversation = session.get(ConversationRecord, conversation_id)
            if conversation is None:
                raise ResourceNotFoundError(f"Conversation not found: {conversation_id}")

            message = MessageRecord(
                conversation_id=conversation_id,
                role=role,
                content=content,
                sources_json=json.dumps(sources or []),
                model=model,
                latency_ms=latency_ms,
            )
            conversation.updated_at = _utcnow()
            if (
                role == "user"
                and conversation.title == "New conversation"
                and content.strip()
            ):
                snippet = " ".join(content.strip().split())[:64]
                if len(content.strip()) > 64:
                    snippet += "..."
                conversation.title = snippet

            session.add(message)
            session.commit()
            session.refresh(message)
            return _serialize_message(message)

    def get_recent_messages(
        self,
        conversation_id: str,
        limit_messages: int,
    ) -> list[dict]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(MessageRecord)
                .where(MessageRecord.conversation_id == conversation_id)
                .order_by(desc(MessageRecord.created_at))
                .limit(limit_messages)
            ).all()
            rows.reverse()
            return [_serialize_message(row) for row in rows]

    def set_message_feedback(
        self,
        message_id: str,
        feedback: int,
        comment: str | None = None,
    ) -> dict:
        with self.session_factory() as session:
            message = session.get(MessageRecord, message_id)
            if message is None:
                raise ResourceNotFoundError(f"Message not found: {message_id}")
            message.feedback = feedback
            message.feedback_comment = comment.strip() if comment else None
            session.commit()
            session.refresh(message)
            return _serialize_message(message)

    # -----------------------------------
    # Documents & Ingestion Jobs
    # -----------------------------------

    def upsert_document(
        self,
        filename: str,
        file_hash: str,
        file_size: int,
        page_count: int,
        chunk_count: int,
        status: str,
        file_type: str | None = None,
        error_message: str | None = None,
        indexed: bool = False,
    ) -> dict:
        resolved_type = file_type or filename.rsplit(".", 1)[-1].lower()
        with self.session_factory() as session:
            record = session.scalar(
                select(DocumentRecord).where(DocumentRecord.filename == filename)
            )
            now = _utcnow()
            if record is None:
                record = DocumentRecord(
                    filename=filename,
                    file_type=resolved_type,
                    file_hash=file_hash,
                    file_size=file_size,
                    page_count=page_count,
                    chunk_count=chunk_count,
                    status=status,
                    error_message=error_message,
                    indexed_at=now if indexed else None,
                    updated_at=now,
                )
                session.add(record)
            else:
                record.file_type = resolved_type
                record.file_hash = file_hash
                record.file_size = file_size
                record.page_count = page_count
                record.chunk_count = chunk_count
                record.status = status
                record.error_message = error_message
                if indexed:
                    record.indexed_at = now
                record.updated_at = now
            session.commit()
            session.refresh(record)
            return _serialize_document(record)

    def list_documents(self) -> list[dict]:
        with self.session_factory() as session:
            rows = session.scalars(
                select(DocumentRecord).order_by(DocumentRecord.filename)
            ).all()
            return [_serialize_document(row) for row in rows]

    def delete_document_record(self, filename: str) -> None:
        with self.session_factory() as session:
            record = session.scalar(
                select(DocumentRecord).where(DocumentRecord.filename == filename)
            )
            if record is not None:
                session.delete(record)
                session.commit()

    def create_job(self, filename: str | None = None, total_files: int = 0) -> dict:
        with self.session_factory() as session:
            job = IngestionJobRecord(
                filename=filename,
                status="queued",
                stage="queued",
                total_files=total_files,
            )
            session.add(job)
            session.commit()
            session.refresh(job)
            return _serialize_job(job)

    def update_job(self, job_id: str, **fields) -> dict:
        with self.session_factory() as session:
            job = session.get(IngestionJobRecord, job_id)
            if job is None:
                raise ResourceNotFoundError(f"Ingestion job not found: {job_id}")
            for key, value in fields.items():
                if hasattr(job, key):
                    setattr(job, key, value)
            job.updated_at = _utcnow()
            session.commit()
            session.refresh(job)
            return _serialize_job(job)

    def get_job(self, job_id: str) -> dict:
        with self.session_factory() as session:
            job = session.get(IngestionJobRecord, job_id)
            if job is None:
                raise ResourceNotFoundError(f"Ingestion job not found: {job_id}")
            return _serialize_job(job)

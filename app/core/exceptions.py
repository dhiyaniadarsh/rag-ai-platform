class AppException(Exception):
    """Base application error carrying an HTTP status code and error code."""

    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        error_code: str | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.headers = headers or {}


class DocumentValidationError(AppException):
    """Raised when an uploaded or referenced document fails validation."""

    status_code = 400
    error_code = "invalid_document"


class ResourceNotFoundError(AppException):
    """Raised when a conversation, message, document, or job does not exist."""

    status_code = 404
    error_code = "not_found"


class ServiceUnavailableError(AppException):
    """Raised when Ollama or ChromaDB is unreachable or misconfigured."""

    status_code = 503
    error_code = "service_unavailable"


class PDFNotFoundException(ResourceNotFoundError):
    """Raised when a PDF file cannot be found."""

    error_code = "pdf_not_found"


class EmbeddingGenerationException(ServiceUnavailableError):
    """Raised when embedding generation fails."""

    error_code = "embedding_failed"


class VectorStoreException(ServiceUnavailableError):
    """Raised when a vector DB operation fails."""

    error_code = "vector_store_failed"


class LLMException(ServiceUnavailableError):
    """Raised when LLM generation fails."""

    error_code = "llm_failed"


class RateLimitExceededError(AppException):
    """Raised when a caller exceeds the configured request rate limit."""

    status_code = 429
    error_code = "rate_limit_exceeded"


class QueueBusyError(AppException):
    """Raised when Ollama concurrency slots remain saturated beyond wait timeout."""

    status_code = 429
    error_code = "queue_busy"

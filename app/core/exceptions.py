class PDFNotFoundException(Exception):
    """Raised when no PDF is found."""
    pass


class EmbeddingGenerationException(Exception):
    """Raised when embedding generation fails."""
    pass


class VectorStoreException(Exception):
    """Raised when vector DB operation fails."""
    pass


class LLMException(Exception):
    """Raised when LLM fails."""
    pass
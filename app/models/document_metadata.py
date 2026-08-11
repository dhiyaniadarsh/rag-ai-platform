from dataclasses import dataclass
from datetime import datetime


@dataclass
class DocumentMetadata:
    """
    Represents document-level ingestion metadata.
    """

    source: str
    file_hash: str
    indexed_at: datetime
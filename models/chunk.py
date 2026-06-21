from pydantic import BaseModel
from typing import Optional


class Chunk(BaseModel):
    chunk_id: str
    text: str
    article: int
    paragraph: Optional[int] = None
    chapter: str
    citation: str
    source_document: str
    source_version: str
    parent_id: Optional[str] = None
from pydantic import BaseModel
from typing import Optional


class RetrievalResult(BaseModel):
    chunk_id: str
    parent_id: Optional[str] = None
    article_number: int
    chapter: str
    citation: str
    text: str
    score: float
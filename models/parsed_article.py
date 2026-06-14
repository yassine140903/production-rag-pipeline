from pydantic import BaseModel
class ParsedArticle(BaseModel):
    chapter: str
    article_number: int
    article_title: str
    paragraphs: list[str]
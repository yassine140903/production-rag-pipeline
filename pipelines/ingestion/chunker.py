import hashlib
from models.parsed_article import ParsedArticle
from models.chunk import Chunk
import hashlib
import uuid
from models.parsed_article import ParsedArticle
from models.chunk import Chunk
SOURCE_DOCUMENT = "GDPR_EU_2016_679"
SOURCE_VERSION = "2016-04-27"


def _generate_chunk_id(text: str) -> str:
    hash_hex = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return str(uuid.UUID(hash_hex[:32]))


def chunk_articles(articles: list[ParsedArticle]) -> list[Chunk]:
    chunks = []

    for article in articles:
        # Build parent text (full article)
        parent_text = f"Article {article.article_number}: {article.article_title}\n\n"
        parent_text += "\n\n".join(article.paragraphs)

        parent_id = _generate_chunk_id(parent_text)
        citation = f"GDPR Article {article.article_number}"

        # Parent chunk
        chunks.append(Chunk(
            chunk_id=parent_id,
            text=parent_text,
            article=article.article_number,
            paragraph=None,
            chapter=article.chapter,
            citation=citation,
            source_document=SOURCE_DOCUMENT,
            source_version=SOURCE_VERSION,
            parent_id=None,
        ))

        # Paragraph-level chunks
        for idx, para_text in enumerate(article.paragraphs, start=1):
            para_id = _generate_chunk_id(para_text)

            chunks.append(Chunk(
                chunk_id=para_id,
                text=para_text,
                article=article.article_number,
                paragraph=idx,
                chapter=article.chapter,
                citation=f"{citation}, Paragraph {idx}",
                source_document=SOURCE_DOCUMENT,
                source_version=SOURCE_VERSION,
                parent_id=parent_id,
            ))

    return chunks
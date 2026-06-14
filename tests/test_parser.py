from pipelines.ingestion.parser import parse_gdpr_html

FILEPATH = "data//Official_Journal_L_119_2016.html"


def test_parser_returns_99_articles():
    articles = parse_gdpr_html(FILEPATH)
    assert len(articles) == 99


def test_first_article_is_correct():
    articles = parse_gdpr_html(FILEPATH)
    first = articles[0]
    assert first.article_number == 1
    assert first.article_title == "Subject-matter and objectives"
    assert len(first.paragraphs) == 3


def test_last_article_is_correct():
    articles = parse_gdpr_html(FILEPATH)
    last = articles[-1]
    assert last.article_number == 99


def test_chapters_are_populated():
    articles = parse_gdpr_html(FILEPATH)
    for a in articles:
        assert a.chapter != "", f"Article {a.article_number} has no chapter"
import re
from bs4 import BeautifulSoup
from models.parsed_article import ParsedArticle


def parse_gdpr_html(filepath: str) -> list[ParsedArticle]:
    with open(filepath, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f, "html.parser")

    # Scope to GDPR regulation only (excludes Directive 2016/680)
    gdpr_div = soup.find("div", id="L_2016119EN.01000101.doc")
    if not gdpr_div:
        raise ValueError("GDPR document section not found in HTML")

    articles = []
    current_chapter = ""

    # Iterate through all elements in document order
    for element in gdpr_div.descendants:
        # Track current chapter
        if (element.name == "p" 
            and element.get("class") 
            and "oj-ti-section-1" in element.get("class", [])):
            italic = element.find("span", class_="oj-italic")
            if italic and "CHAPTER" in italic.get_text():
                # Get chapter number + title from the next section-2 heading
                current_chapter = italic.get_text(strip=True)
                # Look for the chapter title (e.g., "General provisions")
                title_div = element.find_next("p", class_="oj-ti-section-2")
                if title_div:
                    current_chapter += " — " + title_div.get_text(strip=True)

        # Find article containers
        if (element.name == "div" 
            and element.get("class") 
            and "eli-subdivision" in element.get("class", [])
            and element.get("id", "").startswith("L_2016119EN.01000101.art_")):

            # Extract article number
            art_title_tag = element.find("p", class_="oj-ti-art")
            if not art_title_tag:
                continue
            art_text = art_title_tag.get_text(strip=True)
            art_match = re.search(r"Article\s+(\d+)", art_text)
            if not art_match:
                continue
            article_number = int(art_match.group(1))

            # Extract article subtitle
            subtitle_tag = element.find("p", class_="oj-sti-art")
            article_title = subtitle_tag.get_text(strip=True) if subtitle_tag else ""

            # Extract paragraphs — divs with ids like "001.001", "001.002"
            paragraphs = []
            para_divs = element.find_all("div", id=re.compile(r"^\d{3}\.\d{3}$"))

            if para_divs:
                for para_div in para_divs:
                    # Collect all text in this paragraph div (includes sub-points)
                    para_text = para_div.get_text(separator=" ", strip=True)
                    if para_text:
                        paragraphs.append(para_text)
            else:
                # Some articles have no numbered paragraphs — just body text
                body_texts = element.find_all("p", class_="oj-normal")
                full_text = " ".join(p.get_text(strip=True) for p in body_texts)
                if full_text:
                    paragraphs.append(full_text)

            articles.append(ParsedArticle(
                chapter=current_chapter,
                article_number=article_number,
                article_title=article_title,
                paragraphs=paragraphs,
            ))

    return articles
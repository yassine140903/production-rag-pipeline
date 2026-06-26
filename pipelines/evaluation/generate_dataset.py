"""Generate synthetic evaluation dataset from GDPR articles using Mistral."""

import json
import time
import os
import re
from pathlib import Path
from dotenv import load_dotenv
from pipelines.ingestion.parser import parse_gdpr_html
from openai import OpenAI

load_dotenv()

SINGLE_ARTICLE_PROMPT = """You are generating evaluation data for a GDPR question-answering system.

Given the following GDPR article, generate 2 question-answer pairs that a user might ask about this article.

Requirements:
- Questions should be natural (how a real person would ask, not "What does Article X say?")
- Answers should be grounded ONLY in the article text
- Answers should be 2-4 sentences
- Include the article citation in the answer

Article {article_number} (Chapter: {chapter}):
{text}

Respond with ONLY a JSON array:
[
  {{"question": "...", "answer": "..."}},
  {{"question": "...", "answer": "..."}}
]"""

MULTI_ARTICLE_PROMPT = """You are generating evaluation data for a GDPR question-answering system.

Given the following related GDPR articles, generate 2 question-answer pairs that require understanding MULTIPLE articles to answer properly.

Requirements:
- Questions should naturally span multiple articles
- Answers should reference all relevant articles
- Answers should be 2-4 sentences
- Include article citations in the answer

Articles:
{articles_text}

Respond with ONLY a JSON array:
[
  {{"question": "...", "answer": "...", "relevant_articles": [list of article numbers]}},
  {{"question": "...", "answer": "...", "relevant_articles": [list of article numbers]}}
]"""

CROSS_REFERENCE_GROUPS = [
    [5, 6],
    [7, 8],
    [13, 14],
    [15, 16, 17],
    [17, 18, 19],
    [20, 21],
    [24, 25, 26],
    [28, 29],
    [33, 34],
    [37, 38, 39],
    [44, 45, 46],
    [51, 52, 53],
    [77, 78, 79],
]


def _parse_json_response(text: str) -> list:
    text = text.strip()
    text = re.sub(r"^```json\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def _call_mistral(client, prompt: str) -> str:
    """Single place for all Mistral API calls."""
    response = client.chat.completions.create(
        model="mistral-small-latest",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.7,
    )
    return response.choices[0].message.content


def generate_single_article_pairs(client, articles: list) -> list[dict]:
    samples = []

    for article in articles:
        prompt = SINGLE_ARTICLE_PROMPT.format(
            article_number=article.article_number,
            chapter=article.chapter,
            text="\n".join(article.paragraphs),
        )

        try:
            text = _call_mistral(client, prompt)
            pairs = _parse_json_response(text)
            for pair in pairs:
                samples.append({
                    "query": pair["question"],
                    "relevant_sources": [f"GDPR Article {article.article_number}"],
                    "reference_answer": pair["answer"],
                    "tier": "silver",
                })
            print(f"  Article {article.article_number}: {len(pairs)} pairs generated")

        except Exception as e:
            if "429" in str(e) or "rate" in str(e).lower():
                print(f"  Article {article.article_number}: Rate limited, waiting 60s...")
                time.sleep(60)
                try:
                    text = _call_mistral(client, prompt)
                    pairs = _parse_json_response(text)
                    for pair in pairs:
                        samples.append({
                            "query": pair["question"],
                            "relevant_sources": [f"GDPR Article {article.article_number}"],
                            "reference_answer": pair["answer"],
                            "tier": "silver",
                        })
                    print(f"  Article {article.article_number}: {len(pairs)} pairs generated (retry)")
                except Exception as e2:
                    print(f"  Article {article.article_number}: FAILED after retry - {e2}")
            else:
                print(f"  Article {article.article_number}: FAILED - {e}")

        time.sleep(31)  # ~2 RPM limit

    return samples


def generate_multi_article_pairs(client, articles: list) -> list[dict]:
    article_map = {a.article_number: a for a in articles}
    samples = []

    for group in CROSS_REFERENCE_GROUPS:
        group_articles = [article_map[n] for n in group if n in article_map]
        if len(group_articles) < 2:
            continue

        articles_text = "\n\n---\n\n".join(
            f"Article {a.article_number} (Chapter: {a.chapter}):\n" + "\n".join(a.paragraphs)
            for a in group_articles
        )

        prompt = MULTI_ARTICLE_PROMPT.format(articles_text=articles_text)

        try:
            text = _call_mistral(client, prompt)
            pairs = _parse_json_response(text)
            for pair in pairs:
                relevant = pair.get("relevant_articles", [n for n in group])
                samples.append({
                    "query": pair["question"],
                    "relevant_sources": [f"GDPR Article {n}" for n in relevant],
                    "reference_answer": pair["answer"],
                    "tier": "silver",
                })
            print(f"  Group {group}: {len(pairs)} pairs generated")

        except Exception as e:
            if "429" in str(e) or "rate" in str(e).lower():
                print(f"  Group {group}: Rate limited, waiting 60s...")
                time.sleep(60)
                try:
                    text = _call_mistral(client, prompt)
                    pairs = _parse_json_response(text)
                    for pair in pairs:
                        relevant = pair.get("relevant_articles", [n for n in group])
                        samples.append({
                            "query": pair["question"],
                            "relevant_sources": [f"GDPR Article {n}" for n in relevant],
                            "reference_answer": pair["answer"],
                            "tier": "silver",
                        })
                    print(f"  Group {group}: {len(pairs)} pairs generated (retry)")
                except Exception as e2:
                    print(f"  Group {group}: FAILED after retry - {e2}")
            else:
                print(f"  Group {group}: FAILED - {e}")

        time.sleep(31)

    return samples


def main():
    html_path = Path("data/Official_Journal_L_119_2016.html")
    output_path = Path("data/eval_dataset.json")

    print("Parsing GDPR articles...")
    articles = parse_gdpr_html(str(html_path))
    print(f"  Found {len(articles)} articles")

    client = OpenAI(
        base_url="https://api.mistral.ai/v1",
        api_key=os.getenv("MISTRAL_API_KEY"),
    )

    print("\n--- Single-article pass ---")
    single_samples = generate_single_article_pairs(client, articles)

    print("\n--- Multi-article pass ---")
    multi_samples = generate_multi_article_pairs(client, articles)

    all_samples = single_samples + multi_samples

    dataset = {
        "version": "1.0.0",
        "samples": all_samples,
    }

    output_path.write_text(json.dumps(dataset, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nDone! {len(all_samples)} samples ({len(single_samples)} single + {len(multi_samples)} multi)")
    print(f"Saved to {output_path}")


if __name__ == "__main__":
    main()
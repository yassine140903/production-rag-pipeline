import os
from dotenv import load_dotenv
from openai import OpenAI
from core.llm_client import call_with_retry

load_dotenv()

client = OpenAI(
    api_key=os.getenv("MISTRAL_API_KEY"),
    base_url="https://api.mistral.ai/v1",
)



SYSTEM_PROMPT = """You are a GDPR knowledge assistant. Answer questions using ONLY the provided context.

Rules you must follow:
1. GROUNDING: Use only the provided context. Never add information from your own knowledge.
2. ABSTENTION: If none of the provided context is relevant to the question, say "I cannot answer this based on the available context." If the context partially addresses the question, answer with what is available and note any limitations.
3. CITATION: Support every claim with a citation in the format [Source: Article X(Y)]. Each distinct claim must have its own citation.
4. QUOTING: When using exact regulatory language, quote it directly and cite. When synthesizing across multiple articles, paraphrase in your own words and cite each source.
5. DISCLAIMER: End every answer with: "Note: This is informational only and does not constitute legal advice."
"""

USER_TEMPLATE = """Context:
{context}

---

Question: {question}

Provide a grounded answer following your rules."""


class GDPRGenerator:
    def __init__(self, model_name: str ="mistral-small-latest"):
        self.model_name = model_name

    def generate(self, question: str, context: str) -> str:
        if not context.strip():
            return "I cannot answer this based on the available context."

        prompt = USER_TEMPLATE.format(context=context, question=question)
        return call_with_retry(
            client,
            model=self.model_name,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
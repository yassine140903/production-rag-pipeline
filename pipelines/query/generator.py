import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI(
    api_key=os.getenv("OPENROUTER_API_KEY"),
    base_url="https://openrouter.ai/api/v1",
)


SYSTEM_PROMPT = """You are a GDPR knowledge assistant. Answer questions using ONLY the provided context.

Rules you must follow:
1. GROUNDING: Use only the provided context. Never add information from your own knowledge.
2. ABSTENTION: If the context does not contain enough information to answer, say "I cannot answer this based on the available context." Do not guess.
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
    def __init__(self, model_name: str ="openrouter/free"):
        self.model_name = model_name

    def generate(self, question: str, context: str) -> str:
        if not context.strip():
            return "I cannot answer this based on the available context."

        prompt = USER_TEMPLATE.format(context=context, question=question)
        response = client.chat.completions.create(
            model=self.model_name,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
        )
        return response.choices[0].message.content
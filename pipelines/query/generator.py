import os
from dotenv import load_dotenv
import google.generativeai as genai

load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))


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
    def __init__(self, model_name: str = "gemini-2.0-flash"):
        self.model = genai.GenerativeModel(
            model_name=model_name,
            system_instruction=SYSTEM_PROMPT,
        )

    def generate(self, question: str, context: str) -> str:
        if not context.strip():
            return "I cannot answer this based on the available context."

        prompt = USER_TEMPLATE.format(context=context, question=question)
        response = self.model.generate_content(prompt)
        return response.text
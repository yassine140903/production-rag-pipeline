from core.llm import call_llm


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
    """The baseline's writer (D63): v1's prompt, sent to the evaluation's writer role."""

    def generate(self, question: str, context: str) -> str:
        if not context.strip():
            return "I cannot answer this based on the available context."

        prompt = USER_TEMPLATE.format(context=context, question=question)
        res = call_llm("writer", [{"role": "system", "content": SYSTEM_PROMPT},
                                  {"role": "user", "content": prompt}])
        if res.text is None or not res.text.strip():
            raise RuntimeError(f"The writer returned no text ({res.model_error or res.finish_reason}).")
        return res.text

from sentence_transformers import CrossEncoder
from models.retrieval import RetrievalResult


class CrossEncoderReranker:
    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2",
                 top_n: int = 10):
        self.model = CrossEncoder(model_name)
        self.top_n = top_n

    def rerank(self, query: str, results: list[RetrievalResult]) -> list[RetrievalResult]:
        if not results:
            return []

        pairs = [[query, r.text] for r in results]
        scores = self.model.predict(pairs)

        scored = [
            r.model_copy(update={"score": float(s)})
            for r, s in zip(results, scores)
        ]

        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:self.top_n]
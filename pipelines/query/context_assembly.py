from elasticsearch import Elasticsearch
from models.retrieval import RetrievalResult


class ContextAssembler:
    def __init__(self, es_client: Elasticsearch, index: str = "gdpr_chunks",
                 max_parents: int = 5):
        self.es_client = es_client
        self.index = index
        self.max_parents = max_parents

    def assemble(self, results: list[RetrievalResult]) -> str:
        if not results:
            return ""

        parent_scores: dict[str, float] = {}
        parent_children: dict[str, list[RetrievalResult]] = {}

        for r in results:
            pid = r.parent_id or r.chunk_id
            parent_scores[pid] = parent_scores.get(pid, 0) + r.score
            parent_children.setdefault(pid, []).append(r)

        ranked_parents = sorted(parent_scores, key=parent_scores.get, reverse=True)
        top_parents = ranked_parents[:self.max_parents]

        parent_texts = self._fetch_parents(top_parents)

        sections = []
        for pid in top_parents:
            child = parent_children[pid][0]
            header = f"[Source: {child.citation} | Chapter: {child.chapter}]"
            text = parent_texts.get(pid, child.text)
            sections.append(f"{header}\n{text}")

        return "\n\n---\n\n".join(sections)

    def _fetch_parents(self, parent_ids: list[str]) -> dict[str, str]:
        if not parent_ids:
            return {}

        resp = self.es_client.mget(index=self.index, ids=parent_ids)
        return {
            doc["_id"]: doc["_source"]["text"]
            for doc in resp["docs"]
            if doc.get("found")
        }
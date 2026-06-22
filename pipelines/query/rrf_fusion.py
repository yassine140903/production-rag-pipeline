from models.retrieval import RetrievalResult


def rrf_fuse(
    dense_results: list[RetrievalResult],
    bm25_results: list[RetrievalResult],
    k: int = 60,
    top_n: int = 20,
) -> list[RetrievalResult]:
    scores: dict[str, float] = {}
    result_map: dict[str, RetrievalResult] = {}

    for rank, result in enumerate(dense_results):
        scores[result.chunk_id] = scores.get(result.chunk_id, 0) + 1 / (k + rank + 1)
        result_map[result.chunk_id] = result

    for rank, result in enumerate(bm25_results):
        scores[result.chunk_id] = scores.get(result.chunk_id, 0) + 1 / (k + rank + 1)
        if result.chunk_id not in result_map:
            result_map[result.chunk_id] = result

    ranked_ids = sorted(scores, key=scores.get, reverse=True)[:top_n]

    return [
        result_map[cid].model_copy(update={"score": scores[cid]})
        for cid in ranked_ids
    ]
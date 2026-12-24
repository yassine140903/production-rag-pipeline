"""What makes a request unservable right now (HTTP 503), for `/query` and `/agent/query`."""
from __future__ import annotations

from elastic_transport import TransportError as ESTransportError
from elasticsearch import ApiError as ESApiError
from qdrant_client.http.exceptions import ApiException, ResponseHandlingException

from core.llm import DailyLimitReached, parse_duration_s

# What Qdrant and Elasticsearch raise when the search index is missing or a store does not answer.
SEARCH_ERRORS = (ApiException, ResponseHandlingException, ESApiError, ESTransportError)


def retry_after_s(error: DailyLimitReached) -> int | None:
    seconds = parse_duration_s(error.reset)
    return None if seconds is None else int(seconds) + 1

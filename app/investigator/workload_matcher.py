from typing import Any


def find_workload_evidence(
    queries: list[dict[str, Any]],
    query_id: str | None,
) -> dict[str, Any] | None:
    """Find workload statistics using an exact PostgreSQL query ID."""

    if query_id is None:
        return None

    if not isinstance(query_id, str) or not query_id.strip():
        raise ValueError("query_id must be a non-empty string.")

    matches = [
        query for query in queries
        if query.get("query_id") == query_id
    ]

    if len(matches) > 1:
        raise ValueError(
            f"Multiple workload records found for query ID: {query_id}"
        )

    return matches[0] if matches else None

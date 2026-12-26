from typing import Any


def generate_sqlite_findings(
    investigation: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generate findings from observed SQLite query-plan evidence."""
    findings = []

    for node in investigation.get("plan", []):
        operation = node.get("operation")
        detail = node.get("detail", "")

        evidence = {
            "node_id": node.get("node_id"),
            "parent_id": node.get("parent_id"),
            "operation": operation,
            "detail": detail,
        }

        if operation == "SCAN":
            findings.append({
                "id": "SQLITE_TABLE_SCAN",
                "severity": "info",
                "category": "access_path",
                "confidence": "high",
                "evidence": evidence,
                "explanation": (
                    "SQLite selected a scan operation for this query plan. "
                    "A scan is not necessarily inefficient, particularly "
                    "for small tables or queries returning many rows."
                ),
                "recommendation": (
                    "Evaluate table size, predicate selectivity, and "
                    "representative execution timings before considering "
                    "an index."
                ),
            })

        elif operation == "SEARCH":
            if "USING COVERING INDEX" in detail:
                finding_id = "SQLITE_COVERING_INDEX_USED"
                explanation = (
                    "SQLite selected a covering index for this search. "
                    "The index contains the values required by this "
                    "query plan."
                )
            elif "USING INDEX" in detail:
                finding_id = "SQLITE_INDEX_USED"
                explanation = (
                    "SQLite selected an existing index to locate "
                    "matching rows."
                )
            else:
                finding_id = "SQLITE_INDEXED_SEARCH"
                explanation = (
                    "SQLite selected a search access path rather "
                    "than a full table scan."
                )

            findings.append({
                "id": finding_id,
                "severity": "info",
                "category": "access_path",
                "confidence": "high",
                "evidence": evidence,
                "explanation": explanation,
                "recommendation": (
                    "Retain this plan as baseline evidence. Evaluate "
                    "the complete workload before changing indexes."
                ),
            })

        elif operation == "TEMP_SORT_OR_GROUP":
            findings.append({
                "id": "SQLITE_TEMP_B_TREE",
                "severity": "info",
                "category": "sorting",
                "confidence": "high",
                "evidence": evidence,
                "explanation": (
                    "SQLite reports a temporary B-tree operation. "
                    "This plan requires additional work for sorting, "
                    "grouping, or duplicate elimination."
                ),
                "recommendation": (
                    "Inspect the query's ORDER BY, GROUP BY, or DISTINCT "
                    "clauses. Evaluate a suitable index using an isolated "
                    "benchmark before recommending a change."
                ),
            })

    severity_order = {
        "critical": 0,
        "warning": 1,
        "info": 2,
    }

    findings.sort(
        key=lambda item: severity_order.get(item["severity"], 99)
    )

    return findings

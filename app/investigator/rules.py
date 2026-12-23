from typing import Any


FILTER_REJECTION_THRESHOLD = 0.90


def analyze_plan(parsed_plan: dict[str, Any]) -> list[dict[str, Any]]:
    """Detect potential PostgreSQL performance issues from plan evidence."""

    findings = []

    for node in parsed_plan.get("nodes", []):
        if node.get("node_type") != "Seq Scan":
            continue

        actual_rows = node.get("actual_rows")
        removed_rows = node.get("rows_removed_by_filter", 0)
        relation = node.get("relation")

        if (
            actual_rows is None
            or not relation
            or not node.get("filter")
        ):
            continue

        total_rows_examined = actual_rows + removed_rows

        if total_rows_examined <= 0:
            continue

        rejection_ratio = removed_rows / total_rows_examined

        if rejection_ratio >= FILTER_REJECTION_THRESHOLD:
            findings.append({
                "rule_id": "SEQ_SCAN_HIGH_FILTER_REJECTION",
                "severity": "warning",
                "title": "Sequential scan rejects most rows",
                "relation": relation,
                "evidence": {
                    "actual_rows_per_loop": actual_rows,
                    "rows_removed_by_filter": removed_rows,
                    "filter_rejection_ratio": round(rejection_ratio, 4),
                    "filter": node["filter"],
                    "loops": node.get("actual_loops"),
                    "shared_hit_blocks": node.get("shared_hit_blocks", 0),
                    "shared_read_blocks": node.get("shared_read_blocks", 0),
                },
                "interpretation": (
                    "The scan rejects a large proportion of rows. "
                    "An index may be worth investigating."
                ),
                "recommendation": (
                    "Inspect existing indexes, filter selectivity, and "
                    "query workload before considering an index. "
                    "Validate any candidate with controlled benchmarks."
                ),
            })

    return findings

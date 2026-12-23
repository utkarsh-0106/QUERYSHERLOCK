from typing import Any


def parse_plan(explain_output: list[dict[str, Any]]) -> dict[str, Any]:
    """Extract structured evidence from PostgreSQL EXPLAIN JSON."""

    if (
        not isinstance(explain_output, list)
        or not explain_output
        or not isinstance(explain_output[0], dict)
        or not isinstance(explain_output[0].get("Plan"), dict)
    ):
        raise ValueError("Invalid PostgreSQL EXPLAIN JSON output")

    metadata = explain_output[0]
    root = metadata["Plan"]
    query_identifier = metadata.get("Query Identifier")
    nodes = []

    def walk(node: dict[str, Any], depth: int = 0) -> None:
        actual_rows = node.get("Actual Rows")
        loops = node.get("Actual Loops")

        nodes.append({
            "node_type": node.get("Node Type"),
            "relation": node.get("Relation Name"),
            "index_name": node.get("Index Name"),
            "join_type": node.get("Join Type"),
            "join_condition": (
                node.get("Hash Cond")
                or node.get("Merge Cond")
                or node.get("Join Filter")
            ),
            "alias": node.get("Alias"),
            "depth": depth,
            "estimated_rows": node.get("Plan Rows"),
            "actual_rows": actual_rows,
            "actual_loops": loops,
            "total_actual_rows": (
                actual_rows * loops
                if actual_rows is not None and loops is not None
                else None
            ),
            "estimated_cost": node.get("Total Cost"),
            "actual_time_ms": node.get("Actual Total Time"),
            "filter": node.get("Filter"),
            "index_condition": node.get("Index Cond"),
            "rows_removed_by_filter": node.get("Rows Removed by Filter", 0),
            "shared_hit_blocks": node.get("Shared Hit Blocks", 0),
            "shared_read_blocks": node.get("Shared Read Blocks", 0),
            "temp_read_blocks": node.get("Temp Read Blocks", 0),
            "temp_written_blocks": node.get("Temp Written Blocks", 0),
            "sort_method": node.get("Sort Method"),
            "sort_space_used_kb": node.get("Sort Space Used"),
            "sort_space_type": node.get("Sort Space Type"),
            "hash_buckets": node.get("Hash Buckets"),
            "hash_batches": node.get("Hash Batches"),
            "hash_peak_memory_kb": node.get("Peak Memory Usage"),
        })

        for child in node.get("Plans", []):
            walk(child, depth + 1)

    walk(root)

    return {
        "query_id": (
            str(query_identifier)
            if query_identifier is not None
            else None
        ),
        "planning_time_ms": metadata.get("Planning Time"),
        "execution_time_ms": metadata.get("Execution Time"),
        "node_count": len(nodes),
        "nodes": nodes,
    }

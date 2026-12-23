from typing import Any


def diagnose_plan(parsed_plan: dict[str, Any]) -> dict[str, Any]:
    """Summarize execution-plan structure and evidence without guessing."""

    nodes = parsed_plan.get("nodes", [])

    scan_nodes = [
        node for node in nodes
        if node.get("node_type") in {
            "Seq Scan",
            "Index Scan",
            "Index Only Scan",
            "Bitmap Heap Scan",
            "Bitmap Index Scan",
            "Tid Scan",
        }
    ]

    join_nodes = [
        node for node in nodes
        if node.get("node_type") in {
            "Nested Loop",
            "Hash Join",
            "Merge Join",
        }
    ]

    filtered_nodes = [
        node for node in nodes
        if node.get("filter") or node.get("index_condition")
    ]

    buffer_fields = (
        "shared_hit_blocks",
        "shared_read_blocks",
        "temp_read_blocks",
        "temp_written_blocks",
    )

    buffer_activity = [
        {
            "node_type": node.get("node_type"),
            "relation": node.get("relation"),
            "depth": node.get("depth"),
            **{
                field: node.get(field, 0)
                for field in buffer_fields
            },
        }
        for node in nodes
        if any(node.get(field, 0) for field in buffer_fields)
    ]

    root_nodes = [
        node for node in nodes
        if node.get("depth") == 0
    ]

    root_buffer_summary = (
        {
            field: root_nodes[0].get(field, 0)
            for field in buffer_fields
        }
        if root_nodes
        else {field: 0 for field in buffer_fields}
    )

    # Compare estimated rows with actual rows per loop.
    cardinality_errors = []

    for node in nodes:
        estimated = node.get("estimated_rows")
        actual = node.get("actual_rows")

        if estimated is None or actual is None or estimated <= 0:
            continue

        error_ratio = (
            max(actual / estimated, estimated / actual)
            if actual > 0
            else None
        )

        if actual > estimated:
            direction = "underestimated"
        elif actual < estimated:
            direction = "overestimated"
        else:
            direction = "accurate"

        cardinality_errors.append({
            "node_type": node.get("node_type"),
            "relation": node.get("relation"),
            "estimated_rows": estimated,
            "actual_rows_per_loop": actual,
            "actual_loops": node.get("actual_loops"),
            "error_ratio": (
                round(error_ratio, 2)
                if error_ratio is not None
                else None
            ),
            "direction": direction,
            "significant": (
                error_ratio is None or error_ratio >= 10
            ),
        })

    sort_nodes = [
        node for node in nodes
        if node.get("node_type") == "Sort"
    ]

    hash_nodes = [
        node for node in nodes
        if node.get("node_type") == "Hash"
    ]

    sort_diagnostics = []
    for node in sort_nodes:
        method = node.get("sort_method")
        space_type = node.get("sort_space_type")

        sort_diagnostics.append({
            "sort_method": method,
            "sort_space_used_kb": node.get("sort_space_used_kb"),
            "sort_space_type": space_type,
            "spilled_to_disk": (
                isinstance(space_type, str)
                and space_type.lower() == "disk"
            ),
        })

    hash_diagnostics = []
    for node in hash_nodes:
        batches = node.get("hash_batches")

        hash_diagnostics.append({
            "hash_buckets": node.get("hash_buckets"),
            "hash_batches": batches,
            "peak_memory_kb": node.get("hash_peak_memory_kb"),
            "multiple_batches": (
                batches is not None and batches > 1
            ),
        })

    temporary_io_nodes = [
        {
            "node_type": node.get("node_type"),
            "temp_read_blocks": node.get("temp_read_blocks", 0),
            "temp_written_blocks": node.get("temp_written_blocks", 0),
        }
        for node in nodes
        if node.get("temp_read_blocks", 0)
        or node.get("temp_written_blocks", 0)
    ]

    observations = []

    for node in scan_nodes:
        node_type = node.get("node_type")
        relation = node.get("relation")

        if node_type == "Seq Scan":
            observations.append(
                f"Sequential scan on {relation or 'unknown relation'}."
            )
        elif node_type == "Bitmap Heap Scan":
            observations.append(
                f"Bitmap heap scan on {relation or 'unknown relation'}."
            )
        elif node_type in {"Index Scan", "Index Only Scan", "Bitmap Index Scan"}:
            observations.append(
                f"{node_type} using {node.get('index_name') or 'an unspecified index'}."
            )

    for node in join_nodes:
        observations.append(
            f"{node.get('node_type')} detected"
            + (
                f" with condition: {node['join_condition']}."
                if node.get("join_condition")
                else "."
            )
        )

    return {
        "scan_nodes": scan_nodes,
        "join_nodes": join_nodes,
        "filtered_nodes": filtered_nodes,
        "buffer_activity": buffer_activity,
        "root_buffer_summary": root_buffer_summary,
        "cardinality_errors": cardinality_errors,
        "sort_diagnostics": sort_diagnostics,
        "hash_diagnostics": hash_diagnostics,
        "temporary_io_nodes": temporary_io_nodes,
        "observations": observations,
    }

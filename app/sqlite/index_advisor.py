from typing import Any


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _get_table(metadata: dict[str, Any], table_name: str) -> dict[str, Any] | None:
    for table in metadata.get("tables", []):
        if table["name"].lower() == table_name.lower():
            return table
    return None


def advise_sqlite_index(
    metadata: dict[str, Any],
    investigation: dict[str, Any],
    query_shape: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generate cautious composite-index hypotheses from validated evidence.

    query_shape example:
    {
        "table": "audit_logs",
        "equality_columns": ["action"],
        "order_by": [
            {"column": "created_at", "direction": "DESC"}
        ]
    }

    This function does not execute DDL or modify the database.
    """
    table_name = query_shape.get("table")
    equality_columns = query_shape.get("equality_columns", [])
    order_by = query_shape.get("order_by", [])

    if not isinstance(table_name, str) or not table_name:
        raise ValueError("A valid table name is required.")

    if not isinstance(equality_columns, list) or not isinstance(order_by, list):
        raise ValueError("Query-shape columns must be lists.")

    if not equality_columns and not order_by:
        return []

    table = _get_table(metadata, table_name)

    if table is None:
        raise ValueError(f"Table not found in database metadata: {table_name}")

    available_columns = {
        column["name"].lower()
        for column in table.get("columns", [])
    }

    candidate_columns = []

    for column in equality_columns:
        if not isinstance(column, str) or column.lower() not in available_columns:
            raise ValueError(f"Unknown equality column: {column}")
        candidate_columns.append(column)

    normalized_order = []

    for item in order_by:
        if not isinstance(item, dict):
            raise ValueError("Each ORDER BY item must be an object.")

        column = item.get("column")
        direction = str(item.get("direction", "ASC")).upper()

        if not isinstance(column, str) or column.lower() not in available_columns:
            raise ValueError(f"Unknown ORDER BY column: {column}")

        if direction not in {"ASC", "DESC"}:
            raise ValueError(f"Unsupported sort direction: {direction}")

        normalized_order.append({
            "column": column,
            "direction": direction,
        })

        candidate_columns.append(column)

    if not candidate_columns:
        return []

    plan = investigation.get("plan", [])

    has_temp_btree = any(
        node.get("operation") == "TEMP_SORT_OR_GROUP"
        for node in plan
    )

    if not has_temp_btree:
        return []

    table_plan_evidence = [
        node for node in plan
        if node.get("operation") in {"SCAN", "SEARCH"}
        and table_name.lower() in node.get("detail", "").lower()
    ]

    if not table_plan_evidence:
        return []

    existing_indexes = table.get("indexes", [])

    for index in existing_indexes:
        indexed_columns = index.get("columns", [])

        if index.get("partial"):
            continue

        if len(indexed_columns) >= len(candidate_columns):
            prefix = indexed_columns[:len(candidate_columns)]

            if [column.lower() for column in prefix] == [
                column.lower() for column in candidate_columns
            ]:
                return []

    quoted_columns = ", ".join(
        _quote_identifier(column)
        for column in candidate_columns
    )

    index_name = "idx_qs_" + table_name + "_" + "_".join(candidate_columns)
    quoted_index = _quote_identifier(index_name)
    quoted_table = _quote_identifier(table_name)

    ddl_columns = []

    for column in equality_columns:
        ddl_columns.append(_quote_identifier(column))

    for item in normalized_order:
        ddl_columns.append(
            f"{_quote_identifier(item['column'])} {item['direction']}"
        )

    return [{
        "id": "SQLITE_COMPOSITE_INDEX_CANDIDATE",
        "table": table_name,
        "columns": candidate_columns,
        "index_columns": (
            [
                {"column": column, "direction": "ASC"}
                for column in equality_columns
            ]
            + normalized_order
        ),
        "index_name": index_name,
        "suggested_ddl": (
            f"CREATE INDEX {quoted_index} ON {quoted_table} "
            f"({', '.join(ddl_columns)});"
        ),
        "status": "requires_benchmark",
        "confidence": "medium",
        "reason": (
            "The observed query plan contains a temporary B-tree "
            "operation, and the supplied query shape identifies "
            "filter and ordering columns for this table."
        ),
        "evidence": {
            "temporary_btree_detected": True,
            "table_plan_nodes": table_plan_evidence,
            "existing_indexes_checked": len(existing_indexes),
        },
        "limitations": [
            "Query shape is supplied explicitly, not inferred from SQL.",
            "Index benefit has not been benchmarked.",
            "Write overhead and storage cost have not been measured.",
            "The original database has not been modified.",
        ],
    }]

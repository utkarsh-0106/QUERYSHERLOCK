import re
from typing import Any


PREDICATE_PATTERN = re.compile(
    r'(?<![\w.])"?([a-zA-Z_][a-zA-Z0-9_]*)"?\s*(>=|<=|=|>|<)\s*'
)

INDEX_COLUMNS_PATTERN = re.compile(
    r"USING\s+btree\s*\(([^()]*)\)", re.I
)


def extract_predicates(filter_expression: str) -> list[dict[str, str]]:
    """Extract simple equality and range predicates from plan filters."""

    predicates = []
    seen = set()

    for match in PREDICATE_PATTERN.finditer(filter_expression):
        column, operator = match.groups()

        if column.lower() in {"and", "or", "not"}:
            continue

        key = (column, operator)

        if key in seen:
            continue

        seen.add(key)

        predicates.append({
            "column": column,
            "operator": operator,
            "type": "equality" if operator == "=" else "range",
        })

    return predicates


def extract_index_columns(index_definition: str) -> tuple[str, ...]:
    """Extract simple column names from a B-tree index definition."""

    match = INDEX_COLUMNS_PATTERN.search(index_definition)

    if not match:
        return ()

    columns = []

    for expression in match.group(1).split(","):
        expression = expression.strip().strip('"')

        column_match = re.fullmatch(
            r"([a-zA-Z_][a-zA-Z0-9_]*)(?:\s+(?:ASC|DESC))?"
            r"(?:\s+NULLS\s+(?:FIRST|LAST))?",
            expression,
            re.I,
        )

        if not column_match:
            return ()

        columns.append(column_match.group(1))

    return tuple(columns)


def summarize_workload_evidence(
    workload_evidence: dict[str, Any] | None,
    statistics_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Summarize observed workload metrics without inventing priority."""
    if workload_evidence is None:
        return {
            "available": False,
            "assessment": "unavailable",
            "reason": "No matching workload evidence supplied.",
            "statistics_context": statistics_context,
        }

    calls = workload_evidence.get("calls", 0)
    total_time = workload_evidence.get(
        "total_exec_time_ms",
        workload_evidence.get("total_exec_time", 0),
    )
    mean_time = workload_evidence.get(
        "mean_exec_time_ms",
        workload_evidence.get("mean_exec_time", 0),
    )

    if calls < 0 or total_time < 0 or mean_time < 0:
        raise ValueError("Workload metrics cannot be negative.")

    assessment = (
        "observed"
        if calls > 0
        else "no_recorded_executions"
    )

    reason = (
        "Execution metrics are available. Cumulative time reflects "
        "activity since the statistics reset; it does not establish "
        "current workload intensity or bottleneck severity."
        if calls > 0
        else "No recorded executions."
    )

    return {
        "available": True,
        "assessment": assessment,
        "query_id": workload_evidence.get("query_id"),
        "workload_class": workload_evidence.get("workload_class"),
        "calls": calls,
        "total_exec_time_ms": round(total_time, 3),
        "mean_exec_time_ms": round(mean_time, 3),
        "reason": reason,
        "statistics_context": statistics_context,
    }

def summarize_scan_work(node: dict[str, Any]) -> dict[str, Any] | None:
    """Summarize measured sequential-scan work without inventing metrics."""
    actual_rows = node.get("actual_rows")
    loops = node.get("actual_loops")

    if actual_rows is None or loops is None or loops <= 0:
        return None

    removed_rows = node.get("rows_removed_by_filter")
    total_rows_removed = (
        removed_rows * loops
        if removed_rows is not None
        else None
    )
    denominator = (
        actual_rows + removed_rows
        if removed_rows is not None
        else None
    )

    return {
        "rows_returned_per_loop": actual_rows,
        "rows_removed_by_filter_per_loop": removed_rows,
        "actual_loops": loops,
        "total_rows_returned": actual_rows * loops,
        "total_rows_removed": total_rows_removed,
        "filtered_fraction": (
            round(removed_rows / denominator, 5)
            if denominator is not None and denominator > 0
            else None
        ),
        "actual_time_ms": node.get("actual_time_ms"),
        "shared_hit_blocks": node.get("shared_hit_blocks"),
        "shared_read_blocks": node.get("shared_read_blocks"),
    }


def analyze_index_opportunities(
    parsed_plan: dict[str, Any],
    metadata: dict[str, Any],
    workload_evidence: dict[str, Any] | None = None,
    statistics_context: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Generate explainable index candidates from sequential scan filters."""

    tables = {
        table["table_name"]: table
        for table in metadata.get("tables", [])
    }

    columns_by_table: dict[str, dict[str, dict[str, Any]]] = {}

    for column in metadata.get("columns", []):
        columns_by_table.setdefault(
            column["table_name"], {}
        )[column["column_name"]] = column

    indexes_by_table: dict[str, list[tuple[str, ...]]] = {}

    for index in metadata.get("indexes", []):
        columns = extract_index_columns(index["index_definition"])

        if columns:
            indexes_by_table.setdefault(
                index["table_name"], []
            ).append(columns)

    findings = []

    for node in parsed_plan.get("nodes", []):
        if node.get("node_type") != "Seq Scan":
            continue

        table_name = node.get("relation")
        filter_expression = node.get("filter")

        if not table_name or not filter_expression:
            continue

        if table_name not in tables:
            continue

        table_columns = columns_by_table.get(table_name, {})
        predicates = extract_predicates(filter_expression)

        predicates = [
            predicate
            for predicate in predicates
            if predicate["column"] in table_columns
        ]

        equality_columns = list(dict.fromkeys(
            p["column"] for p in predicates
            if p["type"] == "equality"
        ))

        range_columns = list(dict.fromkeys(
            p["column"] for p in predicates
            if p["type"] == "range"
        ))

        candidate = tuple(equality_columns + range_columns)

        if not candidate:
            continue

        existing_indexes = indexes_by_table.get(table_name, [])

        covered_by = next(
            (
                index_columns
                for index_columns in existing_indexes
                if index_columns[:len(candidate)] == candidate
            ),
            None,
        )

        max_equality_frequency = max(
            (
                max(
                    table_columns[column].get("most_common_freqs") or [0]
                )
                for column in equality_columns
            ),
            default=0,
        )

        if covered_by:
            status = "already_covered"
            explanation = (
                "An existing B-tree index has this candidate as its "
                "leading column sequence."
            )

        elif (
            len(candidate) == 1
            and equality_columns
            and max_equality_frequency >= 0.10
        ):
            status = "low_selectivity"
            explanation = (
                "The equality predicate matches a frequent value. "
                "An index may retrieve too many rows to be beneficial."
            )

        else:
            status = "needs_benchmark"
            explanation = (
                "No existing B-tree index covers this candidate. "
                "Validate its usefulness with controlled benchmarks."
            )

        findings.append({
            "table": table_name,
            "candidate_columns": list(candidate),
            "status": status,
            "evidence": {
                "filter": filter_expression,
                "predicates": predicates,
                "estimated_table_rows": tables[table_name].get(
                    "estimated_rows"
                ),
                "maximum_equality_value_frequency": round(
                    max_equality_frequency, 4
                ),
                "existing_indexes": [
                    list(index) for index in existing_indexes
                ],
                "scan_work": summarize_scan_work(node),
            },
            "workload": summarize_workload_evidence(workload_evidence, statistics_context),
            "explanation": explanation,
        })

    return findings

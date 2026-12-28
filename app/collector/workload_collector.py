import re
from typing import Any

from sqlalchemy import text

from app.db.connection import engine, require_database_config


WORKLOAD_QUERY = text("""
    SELECT
        queryid::TEXT AS query_id,
        query,
        calls,
        total_exec_time,
        mean_exec_time,
        min_exec_time,
        max_exec_time,
        stddev_exec_time,
        rows,
        shared_blks_hit,
        shared_blks_read,
        shared_blks_dirtied,
        shared_blks_written,
        temp_blks_read,
        temp_blks_written,
        blk_read_time,
        blk_write_time,
        wal_bytes
    FROM pg_stat_statements
    WHERE dbid = (
        SELECT oid
        FROM pg_database
        WHERE datname = current_database()
    )
    AND calls > 0
    ORDER BY total_exec_time DESC
""")


def classify_query(query: str) -> dict[str, str]:
    """Classify normalized SQL using conservative text heuristics."""

    normalized = re.sub(r"\s+", " ", query.strip())
    upper = normalized.upper()

    if upper.startswith("EXPLAIN"):
        workload_class = "diagnostic"
        operation = "EXPLAIN"

    elif re.match(r"^(BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE)\b", upper):
        workload_class = "transaction_control"
        operation = upper.split()[0]

    elif re.match(r"^(ANALYZE|VACUUM|REINDEX)\b", upper):
        workload_class = "maintenance"
        operation = upper.split()[0]

    elif re.match(r"^(CREATE|ALTER|DROP|TRUNCATE)\b", upper):
        workload_class = "schema_change"
        operation = upper.split()[0]

    elif re.match(r"^INSERT\b", upper):
        operation = "INSERT"
        workload_class = (
            "bulk_write"
            if re.search(r"\bINSERT\b.*\bSELECT\b", upper)
            else "write"
        )

    elif re.match(r"^(UPDATE|DELETE|MERGE)\b", upper):
        operation = upper.split()[0]
        workload_class = "write"

    elif re.match(r"^(SELECT|WITH)\b", upper):
        operation = "SELECT"

        metadata_pattern = (
            r"\b(?:INFORMATION_SCHEMA|PG_CATALOG)\s*\."
            r"|\b(?:PG_INDEXES|PG_TABLES|PG_VIEWS|PG_MATVIEWS|"
            r"PG_STAT_ACTIVITY|PG_STAT_DATABASE|PG_STAT_STATEMENTS|"
            r"PG_DATABASE|PG_CLASS|PG_NAMESPACE|PG_ATTRIBUTE|"
            r"PG_INDEX|PG_CONSTRAINT|PG_SETTINGS|PG_ROLES|"
            r"PG_EXTENSION|PG_TYPE|PG_PROC)\b"
        )

        workload_class = (
            "diagnostic"
            if re.search(metadata_pattern, upper)
            else "application_candidate"
        )

    else:
        operation = upper.split()[0] if upper else "UNKNOWN"
        workload_class = "other"

    return {
        "operation": operation,
        "workload_class": workload_class,
    }


def rank_queries(
    queries: list[dict[str, Any]],
    metric: str,
    top_n: int,
    workload_classes: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Rank queries, optionally restricting workload classifications."""

    eligible = queries

    if workload_classes is not None:
        eligible = [
            query for query in queries
            if query["workload_class"] in workload_classes
        ]

    return sorted(
        eligible,
        key=lambda item: item.get(metric) or 0,
        reverse=True,
    )[:top_n]


def collect_workload_stats(
    top_n: int = 10,
) -> dict[str, Any]:
    """Collect and rank PostgreSQL workload statistics."""

    require_database_config()

    if top_n < 1:
        raise ValueError("top_n must be at least 1")

    with engine.connect() as connection:
        context_row = connection.execute(
            text("""
                SELECT
                    current_database() AS database,
                    stats_reset,
                    dealloc,
                    current_setting('track_io_timing')::BOOLEAN
                        AS track_io_timing
                FROM pg_stat_statements_info
            """)
        ).mappings().one()

        database = context_row["database"]
        stats_reset = context_row["stats_reset"]

        rows = connection.execute(
            WORKLOAD_QUERY
        ).mappings().all()

    queries = []

    for row in rows:
        item = dict(row)
        item.update(classify_query(item.get("query") or ""))

        for metric in (
            "total_exec_time",
            "mean_exec_time",
            "min_exec_time",
            "max_exec_time",
            "stddev_exec_time",
            "blk_read_time",
            "blk_write_time",
        ):
            item[metric] = float(item[metric] or 0)

        # PostgreSQL may return WAL byte counts as Decimal.
        # Explicit aliases make PostgreSQL timing units unambiguous.
        for metric in (
            "total_exec_time",
            "mean_exec_time",
            "min_exec_time",
            "max_exec_time",
            "stddev_exec_time",
            "blk_read_time",
            "blk_write_time",
        ):
            item[f"{metric}_ms"] = item[metric]

        item["wal_bytes"] = int(item.get("wal_bytes") or 0)

        queries.append(item)

    read_classes = {"application_candidate"}
    write_classes = {"write", "bulk_write"}

    return {
        "metric_units": {
            "execution_time": "milliseconds",
            "block_read_time": "milliseconds",
            "block_write_time": "milliseconds",
            "wal_bytes": "bytes",
            "calls": "count",
        },
        "database": database,
        "statistics_context": {
            "stats_reset": (
                stats_reset.isoformat()
                if hasattr(stats_reset, "isoformat")
                else stats_reset
            ),
            "dealloc": int(context_row["dealloc"] or 0),
            "track_io_timing": bool(context_row["track_io_timing"]),
        },
        "total_query_fingerprints": len(queries),
        "queries": queries,

        # Complete rankings: all statement types retained.
        "top_by_total_time": rank_queries(
            queries, "total_exec_time", top_n
        ),
        "top_by_mean_latency": rank_queries(
            queries, "mean_exec_time", top_n
        ),
        "top_by_calls": rank_queries(
            queries, "calls", top_n
        ),

        # Focused rankings: diagnostic and maintenance activity excluded.
        "top_read_candidates_by_total_time": rank_queries(
            queries, "total_exec_time", top_n, read_classes
        ),
        "top_read_candidates_by_mean_latency": rank_queries(
            queries, "mean_exec_time", top_n, read_classes
        ),
        "top_writes_by_total_time": rank_queries(
            queries, "total_exec_time", top_n, write_classes
        ),
    }

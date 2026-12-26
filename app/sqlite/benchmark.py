import hashlib
import json
import re
import sqlite3
import statistics
import tempfile
import time

from pathlib import Path
from typing import Any, Sequence

from app.sqlite.connection import read_only_connection
from app.sqlite.execution import (
    DEFAULT_MAX_ROWS,
    install_query_timeout,
    SQLiteExecutionLimitError,
)


_DENIED_QUERY_ACTIONS = {
    sqlite3.SQLITE_INSERT,
    sqlite3.SQLITE_UPDATE,
    sqlite3.SQLITE_DELETE,
    sqlite3.SQLITE_CREATE_INDEX,
    sqlite3.SQLITE_CREATE_TABLE,
    sqlite3.SQLITE_CREATE_TEMP_INDEX,
    sqlite3.SQLITE_CREATE_TEMP_TABLE,
    sqlite3.SQLITE_CREATE_TEMP_TRIGGER,
    sqlite3.SQLITE_CREATE_TEMP_VIEW,
    sqlite3.SQLITE_CREATE_TRIGGER,
    sqlite3.SQLITE_CREATE_VIEW,
    sqlite3.SQLITE_DROP_INDEX,
    sqlite3.SQLITE_DROP_TABLE,
    sqlite3.SQLITE_DROP_TEMP_INDEX,
    sqlite3.SQLITE_DROP_TEMP_TABLE,
    sqlite3.SQLITE_DROP_TEMP_TRIGGER,
    sqlite3.SQLITE_DROP_TEMP_VIEW,
    sqlite3.SQLITE_DROP_TRIGGER,
    sqlite3.SQLITE_DROP_VIEW,
    sqlite3.SQLITE_ALTER_TABLE,
    sqlite3.SQLITE_REINDEX,
    sqlite3.SQLITE_ANALYZE,
    sqlite3.SQLITE_ATTACH,
    sqlite3.SQLITE_DETACH,
    sqlite3.SQLITE_PRAGMA,
    sqlite3.SQLITE_TRANSACTION,
    sqlite3.SQLITE_SAVEPOINT,
}


def _query_authorizer(action, arg1, arg2, database, trigger):
    if action in _DENIED_QUERY_ACTIONS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _validate_query(query: str) -> None:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("A non-empty SELECT query is required.")

    if not re.match(r"^\s*(SELECT|WITH)\b", query, re.IGNORECASE):
        raise ValueError("Only SELECT queries can be benchmarked.")


def _create_database_copy(source_path: Path, destination_path: Path) -> None:
    with read_only_connection(source_path) as source:
        destination = sqlite3.connect(destination_path)
        try:
            source.backup(destination)
        finally:
            destination.close()


def _install_candidate_index(
    database_path: Path,
    table_name: str,
    index_name: str,
    columns: list[Any],
) -> None:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", index_name):
        raise ValueError("Invalid candidate index name.")

    if not isinstance(columns, list) or not columns:
        raise ValueError("At least one index column is required.")

    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row

        table = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = ?
            """,
            (table_name,),
        ).fetchone()

        if table is None:
            raise ValueError(f"Candidate table does not exist: {table_name}")

        available_columns = {
            row["name"].lower()
            for row in connection.execute(
                f"PRAGMA table_info({_quote_identifier(table_name)})"
            ).fetchall()
        }

        normalized_columns = []

        for item in columns:
            if isinstance(item, str):
                column = item
                direction = "ASC"
            elif isinstance(item, dict):
                column = item.get("column")
                direction = str(item.get("direction", "ASC")).upper()
            else:
                raise ValueError(f"Invalid candidate column specification: {item}")

            if not isinstance(column, str) or column.lower() not in available_columns:
                raise ValueError(f"Candidate column does not exist: {column}")

            if direction not in {"ASC", "DESC"}:
                raise ValueError(f"Invalid candidate index sort direction: {direction}")

            normalized_columns.append((column, direction))

        existing = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'index' AND name = ?",
            (index_name,),
        ).fetchone()

        if existing:
            raise ValueError(f"Candidate index already exists: {index_name}")

        quoted_columns = ", ".join(
            f"{_quote_identifier(column)} {direction}"
            for column, direction in normalized_columns
        )

        connection.execute(
            f"CREATE INDEX {_quote_identifier(index_name)} "
            f"ON {_quote_identifier(table_name)} ({quoted_columns})"
        )


def _query_plan(database_path: Path, query: str, parameters: Sequence[Any]):
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row

    try:
        connection.set_authorizer(_query_authorizer)
        install_query_timeout(connection)
        rows = connection.execute(
            "EXPLAIN QUERY PLAN " + query,
            parameters,
        ).fetchall()

        return [row["detail"] for row in rows]
    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Unable to inspect benchmark query: {exc}") from exc
    finally:
        connection.close()


def _has_order_by(query: str) -> bool:
    """Detect ORDER BY clauses for result-order equivalence checks."""
    return bool(re.search(r"\bORDER\s+BY\b", query, re.IGNORECASE))


def _execute_and_fingerprint(
    connection: sqlite3.Connection,
    query: str,
    parameters: Sequence[Any],
    preserve_order: bool = False,
) -> tuple[int, str]:
    connection.set_authorizer(_query_authorizer)
    install_query_timeout(connection)

    try:
        cursor = connection.execute(query, parameters)
        row_hashes = []

        for row in cursor:
            serialized = json.dumps(
                list(row),
                ensure_ascii=False,
                separators=(",", ":"),
                default=lambda value: (
                    {"__bytes__": value.hex()}
                    if isinstance(value, bytes)
                    else str(value)
                ),
            )
            if len(row_hashes) >= DEFAULT_MAX_ROWS:
                raise SQLiteExecutionLimitError(
                    f"Query exceeded the maximum result limit of {DEFAULT_MAX_ROWS} rows."
                )

            row_hashes.append(
                hashlib.sha256(serialized.encode("utf-8")).hexdigest()
            )

        if not preserve_order:
            row_hashes.sort()

        digest = hashlib.sha256(
            "".join(row_hashes).encode("ascii")
        ).hexdigest()

        return len(row_hashes), digest

    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Unable to execute benchmark query: {exc}") from exc


def _measure(
    database_path: Path,
    query: str,
    parameters: Sequence[Any],
) -> tuple[float, int]:
    """Measure query execution and fetching without fingerprint overhead."""
    connection = sqlite3.connect(database_path)

    try:
        connection.set_authorizer(_query_authorizer)
        install_query_timeout(connection)
        start = time.perf_counter_ns()
        cursor = connection.execute(query, parameters)
        count = 0

        for _ in cursor:
            count += 1
            if count > DEFAULT_MAX_ROWS:
                raise SQLiteExecutionLimitError(
                    f"Query exceeded the maximum result limit of {DEFAULT_MAX_ROWS} rows."
                )
        elapsed_ms = (time.perf_counter_ns() - start) / 1_000_000
        return elapsed_ms, count

    except sqlite3.DatabaseError as exc:
        raise ValueError(f"Unable to execute benchmark query: {exc}") from exc

    finally:
        connection.close()


def _fingerprint(
    database_path: Path,
    query: str,
    parameters: Sequence[Any],
    preserve_order: bool,
) -> tuple[int, str]:
    """Check result equivalence outside the timed measurement."""
    connection = sqlite3.connect(database_path)

    try:
        return _execute_and_fingerprint(
            connection,
            query,
            parameters,
            preserve_order=preserve_order,
        )
    finally:
        connection.close()


def benchmark_sqlite_index(
    database_path: str | Path,
    query: str,
    parameters: Sequence[Any],
    table_name: str,
    index_name: str,
    columns: list[Any],
    repetitions: int = 7,
    warmups: int = 2,
) -> dict[str, Any]:
    """Benchmark a candidate SQLite index on an isolated database copy."""

    _validate_query(query)

    if not 3 <= repetitions <= 31:
        raise ValueError("Repetitions must be between 3 and 31.")

    if not 0 <= warmups <= 5:
        raise ValueError("Warmups must be between 0 and 5.")

    source_path = Path(database_path).expanduser().resolve(strict=True)

    if not source_path.is_file():
        raise ValueError("Database path must reference a file.")

    with tempfile.TemporaryDirectory(prefix="querysherlock_sqlite_") as temp_dir:
        temp_path = Path(temp_dir)
        baseline_path = temp_path / "baseline.db"
        candidate_path = temp_path / "candidate.db"

        _create_database_copy(source_path, baseline_path)
        _create_database_copy(source_path, candidate_path)

        _install_candidate_index(
            candidate_path,
            table_name,
            index_name,
            columns,
        )

        baseline_plan = _query_plan(baseline_path, query, parameters)
        candidate_plan = _query_plan(candidate_path, query, parameters)

        for _ in range(warmups):
            _measure(baseline_path, query, parameters)
            _measure(candidate_path, query, parameters)

        baseline_times = []
        candidate_times = []

        for iteration in range(repetitions):
            order = (
                [(baseline_path, baseline_times), (candidate_path, candidate_times)]
                if iteration % 2 == 0
                else [(candidate_path, candidate_times), (baseline_path, baseline_times)]
            )

            for path, timings in order:
                elapsed, _ = _measure(path, query, parameters)
                timings.append(elapsed)

        preserve_order = _has_order_by(query)

        baseline_count, baseline_digest = _fingerprint(
            baseline_path, query, parameters, preserve_order
        )
        candidate_count, candidate_digest = _fingerprint(
            candidate_path, query, parameters, preserve_order
        )

        equivalent_results = (
            baseline_count == candidate_count
            and baseline_digest == candidate_digest
        )

        baseline_median = statistics.median(baseline_times)
        candidate_median = statistics.median(candidate_times)

        improvement = (
            (baseline_median - candidate_median) / baseline_median * 100
            if baseline_median > 0
            else 0.0
        )

        baseline_temp_sort = any(
            "USE TEMP B-TREE" in detail for detail in baseline_plan
        )
        candidate_temp_sort = any(
            "USE TEMP B-TREE" in detail for detail in candidate_plan
        )

        plan_improved = baseline_temp_sort and not candidate_temp_sort
        meaningful_result_set = baseline_count is not None and baseline_count > 0

        paired_wins = sum(
            candidate < baseline
            for baseline, candidate in zip(baseline_times, candidate_times)
        )
        paired_win_rate = paired_wins / repetitions

        validated = (
            equivalent_results
            and meaningful_result_set
            and repetitions >= 7
            and improvement >= 10.0
            and paired_win_rate >= 0.75
            and plan_improved
        )

        promising = (
            equivalent_results
            and meaningful_result_set
            and improvement >= 5.0
        )

        status = (
            "validated" if validated
            else "promising" if promising
            else "inconclusive"
        )

        return {
            "engine": "querysherlock-sqlite-benchmark",
            "status": status,
            "candidate_index": {
                "name": index_name,
                "table": table_name,
                "columns": columns,
            },
            "results": {
                "equivalent": equivalent_results,
                "baseline_row_count": baseline_count,
                "candidate_row_count": candidate_count,
                "fingerprints_match": baseline_digest == candidate_digest,
            },
            "timing": {
                "unit": "milliseconds",
                "repetitions": repetitions,
                "warmups": warmups,
                "baseline_samples_ms": baseline_times,
                "candidate_samples_ms": candidate_times,
                "baseline_median_ms": baseline_median,
                "candidate_median_ms": candidate_median,
                "improvement_percent": improvement,
            },
            "plan_comparison": {
                "baseline": baseline_plan,
                "candidate": candidate_plan,
                "temporary_sort_removed": plan_improved,
            },
            "safety": {
                "original_database_modified": False,
                "candidate_index_created_on_temporary_copy": True,
                "query_results_exposed": False,
            },
            "limitations": [
                "Benchmark timings are environment-dependent.",
                "A temporary-copy benchmark does not measure production write overhead.",
                "A result set with zero rows cannot validate a performance improvement.",
            ],
        }

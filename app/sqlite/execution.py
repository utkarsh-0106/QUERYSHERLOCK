"""Resource limits for SQLite query execution."""

import sqlite3
import time


DEFAULT_TIMEOUT_MS = 5000
DEFAULT_MAX_ROWS = 1_000_000


class SQLiteExecutionLimitError(RuntimeError):
    """Raised when a SQLite execution exceeds configured limits."""


def validate_limits(timeout_ms: int, max_rows: int) -> None:
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or timeout_ms <= 0:
        raise ValueError("timeout_ms must be a positive integer.")

    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows <= 0:
        raise ValueError("max_rows must be a positive integer.")


def install_query_timeout(
    connection: sqlite3.Connection,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
) -> None:
    if isinstance(timeout_ms, bool) or not isinstance(timeout_ms, int) or timeout_ms <= 0:
        raise ValueError("timeout_ms must be a positive integer.")

    deadline = time.monotonic() + timeout_ms / 1000

    def check_deadline() -> int:
        return int(time.monotonic() >= deadline)

    connection.set_progress_handler(check_deadline, 1000)


def fetch_bounded(cursor, max_rows: int):
    if isinstance(max_rows, bool) or not isinstance(max_rows, int) or max_rows <= 0:
        raise ValueError("max_rows must be a positive integer.")

    rows = cursor.fetchmany(max_rows + 1)

    if len(rows) > max_rows:
        raise SQLiteExecutionLimitError(
            f"Query exceeded the maximum result limit of {max_rows} rows."
        )

    return rows

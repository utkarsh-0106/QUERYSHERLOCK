import sqlite3

import pytest

from app.sqlite.execution import (
    SQLiteExecutionLimitError,
    fetch_bounded,
    install_query_timeout,
    validate_limits,
)


def test_fetch_bounded_returns_rows():
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE TABLE items (value INTEGER)")
        connection.executemany("INSERT INTO items VALUES (?)", [(1,), (2,)])
        rows = fetch_bounded(connection.execute("SELECT value FROM items"), 2)
        assert len(rows) == 2
    finally:
        connection.close()


def test_fetch_bounded_rejects_excess_rows():
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE TABLE items (value INTEGER)")
        connection.executemany("INSERT INTO items VALUES (?)", [(1,), (2,), (3,)])
        with pytest.raises(SQLiteExecutionLimitError, match="maximum result limit"):
            fetch_bounded(connection.execute("SELECT value FROM items"), 2)
    finally:
        connection.close()


def test_timeout_interrupts_expensive_query():
    connection = sqlite3.connect(":memory:")
    try:
        install_query_timeout(connection, timeout_ms=1)
        with pytest.raises(sqlite3.OperationalError, match="interrupted"):
            connection.execute("""
                WITH RECURSIVE counter(value) AS (
                    VALUES(1)
                    UNION ALL
                    SELECT value + 1 FROM counter WHERE value < 100000000
                )
                SELECT sum(value) FROM counter
            """).fetchone()
    finally:
        connection.close()


@pytest.mark.parametrize("timeout_ms,max_rows", [
    (0, 10),
    (-1, 10),
    (100, 0),
    (100, -1),
])
def test_rejects_invalid_limits(timeout_ms, max_rows):
    with pytest.raises(ValueError):
        validate_limits(timeout_ms, max_rows)

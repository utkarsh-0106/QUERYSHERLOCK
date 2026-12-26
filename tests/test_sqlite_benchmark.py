import sqlite3

import pytest

from app.sqlite.benchmark import (benchmark_sqlite_index, _execute_and_fingerprint, _has_order_by)


def create_database(path):
    with sqlite3.connect(path) as connection:
        connection.execute("""
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX idx_audit_action
            ON audit_logs(action)
        """)

        connection.executemany(
            """
            INSERT INTO audit_logs(action, created_at)
            VALUES (?, ?)
            """,
            [
                (
                    "LOGIN" if number % 3 == 0 else "LOGOUT",
                    f"2026-12-{(number % 28) + 1:02d}",
                )
                for number in range(5000)
            ],
        )


def test_benchmark_uses_temporary_copy_and_preserves_original(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    result = benchmark_sqlite_index(
        database_path=database_path,
        query="""
            SELECT id, action, created_at
            FROM audit_logs
            WHERE action = ?
            ORDER BY created_at DESC, id DESC
        """,
        parameters=("LOGIN",),
        table_name="audit_logs",
        index_name="idx_qs_action_created",
        columns=["action", "created_at"],
        repetitions=3,
        warmups=1,
    )

    assert result["safety"]["original_database_modified"] is False
    assert result["safety"]["candidate_index_created_on_temporary_copy"] is True
    assert result["results"]["equivalent"] is True
    assert result["results"]["baseline_row_count"] > 0

    with sqlite3.connect(database_path) as connection:
        indexes = {
            row[1]
            for row in connection.execute(
                "PRAGMA index_list(audit_logs)"
            )
        }

    assert "idx_qs_action_created" not in indexes


def test_benchmark_detects_plan_improvement(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    result = benchmark_sqlite_index(
        database_path,
        """
        SELECT id, action, created_at
        FROM audit_logs
        WHERE action = ?
        ORDER BY created_at DESC, id DESC
        """,
        ("LOGIN",),
        "audit_logs",
        "idx_qs_action_created",
        ["action", "created_at"],
        repetitions=3,
        warmups=0,
    )

    assert result["plan_comparison"]["temporary_sort_removed"] is True
    assert not any(
        "USE TEMP B-TREE" in detail
        for detail in result["plan_comparison"]["candidate"]
    )


def test_zero_row_benchmark_is_inconclusive(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    result = benchmark_sqlite_index(
        database_path,
        "SELECT id FROM audit_logs WHERE action = ?",
        ("DOES_NOT_EXIST",),
        "audit_logs",
        "idx_qs_action_created",
        ["action", "created_at"],
        repetitions=3,
        warmups=0,
    )

    assert result["status"] == "inconclusive"
    assert result["results"]["baseline_row_count"] == 0


def test_rejects_write_query(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    with pytest.raises(ValueError, match="Only SELECT"):
        benchmark_sqlite_index(
            database_path,
            "DELETE FROM audit_logs",
            (),
            "audit_logs",
            "idx_qs_action_created",
            ["action", "created_at"],
            repetitions=3,
        )


def test_rejects_invalid_repetition_count(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    with pytest.raises(ValueError, match="Repetitions"):
        benchmark_sqlite_index(
            database_path,
            "SELECT id FROM audit_logs",
            (),
            "audit_logs",
            "idx_qs_action_created",
            ["action"],
            repetitions=1,
        )


def test_rejects_unknown_index_column(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    with pytest.raises(ValueError, match="Candidate column"):
        benchmark_sqlite_index(
            database_path,
            "SELECT id FROM audit_logs",
            (),
            "audit_logs",
            "idx_qs_invalid",
            ["missing_column"],
            repetitions=3,
        )


def test_benchmark_does_not_expose_query_records(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    result = benchmark_sqlite_index(
        database_path,
        "SELECT id, action FROM audit_logs WHERE action = ?",
        ("LOGIN",),
        "audit_logs",
        "idx_qs_action_created",
        ["action", "created_at"],
        repetitions=3,
        warmups=0,
    )

    assert "LOGIN" not in repr(result)
    assert "LOGOUT" not in repr(result)
    assert "fingerprints_match" in result["results"]


def test_rejects_invalid_index_name(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    with pytest.raises(ValueError, match="index name"):
        benchmark_sqlite_index(
            database_path,
            "SELECT id FROM audit_logs",
            (),
            "audit_logs",
            "idx; DROP TABLE audit_logs",
            ["action"],
            repetitions=3,
        )


def test_benchmark_supports_descending_index_columns(tmp_path):
    database_path = tmp_path / "source.db"
    create_database(database_path)

    result = benchmark_sqlite_index(
        database_path,
        """
        SELECT id, action, created_at
        FROM audit_logs
        WHERE action = ?
        ORDER BY created_at DESC, id DESC
        """,
        ("LOGIN",),
        "audit_logs",
        "idx_qs_action_created_desc",
        [
            {"column": "action", "direction": "ASC"},
            {"column": "created_at", "direction": "DESC"},
            {"column": "id", "direction": "DESC"},
        ],
        repetitions=3,
        warmups=0,
    )

    assert result["results"]["equivalent"] is True
    assert result["plan_comparison"]["temporary_sort_removed"] is True
    assert result["safety"]["original_database_modified"] is False


def test_order_by_detection():
    assert _has_order_by("SELECT id FROM audit_logs ORDER BY created_at DESC, id DESC")
    assert not _has_order_by("SELECT id FROM audit_logs WHERE action = ?")


def test_fingerprint_respects_ordered_results():
    first = sqlite3.connect(":memory:")
    second = sqlite3.connect(":memory:")

    try:
        first.execute("CREATE TABLE results (value INTEGER)")
        second.execute("CREATE TABLE results (value INTEGER)")

        first.executemany("INSERT INTO results VALUES (?)", [(1,), (2,), (3,)])
        second.executemany("INSERT INTO results VALUES (?)", [(3,), (2,), (1,)])

        ordered_first = _execute_and_fingerprint(
            first, "SELECT value FROM results", (), preserve_order=True
        )
        ordered_second = _execute_and_fingerprint(
            second, "SELECT value FROM results", (), preserve_order=True
        )

        unordered_first = _execute_and_fingerprint(
            first, "SELECT value FROM results", (), preserve_order=False
        )
        unordered_second = _execute_and_fingerprint(
            second, "SELECT value FROM results", (), preserve_order=False
        )

        assert ordered_first != ordered_second
        assert unordered_first == unordered_second

    finally:
        first.close()
        second.close()

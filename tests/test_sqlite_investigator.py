import sqlite3

import pytest

from app.sqlite.investigator import investigate_query


@pytest.fixture
def database_path(tmp_path):
    path = tmp_path / "investigator.db"

    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE audit_logs (
                id INTEGER PRIMARY KEY,
                action TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX idx_audit_action ON audit_logs(action)"
        )
        connection.execute(
            "CREATE INDEX idx_audit_created ON audit_logs(created_at)"
        )
        connection.executemany(
            "INSERT INTO audit_logs(action, created_at) VALUES (?, ?)",
            [
                ("LOGIN", "2026-01-01"),
                ("LOGOUT", "2026-01-02"),
            ],
        )

    return path


def test_investigate_query_detects_index_search(database_path):
    result = investigate_query(
        database_path,
        "SELECT id FROM audit_logs WHERE action = ?",
        ("LOGIN",),
    )

    assert result["database_type"] == "sqlite"
    assert result["summary"]["search_count"] >= 1
    assert any(
        "idx_audit_action" in node["detail"]
        for node in result["plan"]
    )


def test_investigate_query_detects_table_scan(database_path):
    result = investigate_query(
        database_path,
        "SELECT * FROM audit_logs",
    )

    assert result["summary"]["scan_count"] >= 1


def test_investigate_query_detects_temporary_sort(database_path):
    result = investigate_query(
        database_path,
        """
        SELECT id
        FROM audit_logs
        ORDER BY action, created_at
        """,
    )

    assert result["summary"]["temp_btree_count"] >= 1


def test_investigate_query_rejects_empty_query(database_path):
    with pytest.raises(ValueError):
        investigate_query(database_path, "")


def test_investigate_query_rejects_write_statement(database_path):
    with pytest.raises(ValueError):
        investigate_query(
            database_path,
            "DELETE FROM audit_logs",
        )


def test_investigate_query_does_not_modify_database(database_path):
    with sqlite3.connect(database_path) as connection:
        before = connection.execute(
            "SELECT COUNT(*) FROM audit_logs"
        ).fetchone()[0]

    investigate_query(
        database_path,
        "SELECT * FROM audit_logs",
    )

    with sqlite3.connect(database_path) as connection:
        after = connection.execute(
            "SELECT COUNT(*) FROM audit_logs"
        ).fetchone()[0]

    assert before == after

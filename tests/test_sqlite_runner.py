import sqlite3

from app.sqlite.runner import investigate_database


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
                ("LOGIN", "2026-12-20"),
                ("LOGOUT", "2026-12-21"),
            ],
        )


def test_runner_generates_complete_investigation(tmp_path):
    database_path = tmp_path / "ipas.db"
    create_database(database_path)

    result = investigate_database(
        database_path,
        """
        SELECT id, action
        FROM audit_logs
        WHERE action = ?
        """,
        ("LOGIN",),
    )

    assert result["engine"] == "querysherlock-sqlite"
    assert result["status"] == "completed"
    assert result["summary"]["search_count"] == 1
    assert result["summary"]["finding_count"] == 1
    assert result["findings"][0]["id"] == "SQLITE_COVERING_INDEX_USED"


def test_runner_reports_temporary_sort(tmp_path):
    database_path = tmp_path / "ipas.db"
    create_database(database_path)

    result = investigate_database(
        database_path,
        """
        SELECT id, action
        FROM audit_logs
        ORDER BY action, created_at
        """,
    )

    assert result["summary"]["temp_btree_count"] >= 1
    assert any(
        finding["id"] == "SQLITE_TEMP_B_TREE"
        for finding in result["findings"]
    )


def test_runner_does_not_return_application_records(tmp_path):
    database_path = tmp_path / "ipas.db"
    create_database(database_path)

    result = investigate_database(
        database_path,
        "SELECT * FROM audit_logs",
    )

    assert "LOGIN" not in repr(result)
    assert "LOGOUT" not in repr(result)
    assert result["safety"]["query_executed"] is False
    assert result["safety"]["application_records_returned"] is False


def test_runner_reports_parameter_count_without_parameter_values(tmp_path):
    database_path = tmp_path / "ipas.db"
    create_database(database_path)

    result = investigate_database(
        database_path,
        "SELECT id FROM audit_logs WHERE action = ?",
        ("PRIVATE_ACTION_VALUE",),
    )

    assert result["parameter_count"] == 1
    assert "PRIVATE_ACTION_VALUE" not in repr(result)


def test_runner_preserves_read_only_database(tmp_path):
    database_path = tmp_path / "ipas.db"
    create_database(database_path)

    result = investigate_database(
        database_path,
        "SELECT * FROM audit_logs",
    )

    with sqlite3.connect(database_path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM audit_logs"
        ).fetchone()[0]

    assert count == 2
    assert result["safety"]["read_only"] is True

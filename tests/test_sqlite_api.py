import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.api.main import app


client = TestClient(app)

QUERY = """
SELECT id, action, created_at
FROM audit_logs
WHERE action = ?
ORDER BY created_at DESC
"""


def create_test_database(path):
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
                for number in range(500)
            ],
        )


@pytest.fixture
def connected_database(tmp_path):
    database_path = tmp_path / "api_test.db"
    create_test_database(database_path)

    response = client.post(
        "/api/sqlite/connections",
        json={"database_path": str(database_path)},
    )

    assert response.status_code == 200

    connection_id = response.json()["connection_id"]

    yield {
        "connection_id": connection_id,
        "database_path": database_path,
    }

    client.delete(f"/api/sqlite/connections/{connection_id}")


def test_sqlite_connection_test_endpoint(tmp_path):
    database_path = tmp_path / "connection_test.db"
    create_test_database(database_path)

    response = client.post(
        "/api/sqlite/connections/test",
        json={"database_path": str(database_path)},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["database_type"] == "sqlite"
    assert data["database_name"] == "connection_test.db"
    assert data["status"] == "connected"
    assert "sqlite_version" in data


def test_rejects_invalid_database_path():
    response = client.post(
        "/api/sqlite/connections/test",
        json={"database_path": "/nonexistent/querysherlock.db"},
    )

    assert response.status_code == 400


def test_register_and_list_connections(connected_database):
    connection_id = connected_database["connection_id"]

    response = client.get("/api/sqlite/connections")

    assert response.status_code == 200

    connections = response.json()["connections"]

    matching = [
        item for item in connections
        if item["connection_id"] == connection_id
    ]

    assert len(matching) == 1
    assert matching[0]["database_type"] == "sqlite"
    assert matching[0]["database_name"] == "api_test.db"
    assert matching[0]["status"] == "connected"

    # The public connection listing must not expose filesystem paths.
    assert "database_path" not in matching[0]


def test_metadata_endpoint_returns_schema_without_records(
    connected_database,
):
    connection_id = connected_database["connection_id"]

    response = client.get(
        f"/api/sqlite/connections/{connection_id}/metadata"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["database_type"] == "sqlite"
    assert "database" not in data

    audit_logs = next(
        table for table in data["tables"]
        if table["name"] == "audit_logs"
    )

    column_names = {
        column["name"] for column in audit_logs["columns"]
    }

    assert column_names == {"id", "action", "created_at"}

    assert "LOGIN" not in repr(data)
    assert "LOGOUT" not in repr(data)


def test_investigation_endpoint_returns_read_only_plan(
    connected_database,
):
    connection_id = connected_database["connection_id"]

    response = client.post(
        f"/api/sqlite/connections/{connection_id}/investigate",
        json={
            "query": QUERY,
            "parameters": ["LOGIN"],
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["engine"] == "querysherlock-sqlite"
    assert data["status"] == "completed"
    assert data["plan"]
    assert data["safety"]["read_only"] is True
    assert data["safety"]["query_executed"] is False
    assert data["safety"]["application_records_returned"] is False

    assert "database" not in data


def test_investigation_rejects_write_queries_without_modifying_database(
    connected_database,
):
    connection_id = connected_database["connection_id"]
    database_path = connected_database["database_path"]

    with sqlite3.connect(database_path) as connection:
        before = connection.execute(
            "SELECT COUNT(*) FROM audit_logs"
        ).fetchone()[0]

    response = client.post(
        f"/api/sqlite/connections/{connection_id}/investigate",
        json={
            "query": "DELETE FROM audit_logs",
            "parameters": [],
        },
    )

    assert response.status_code == 400
    assert "Only SELECT or WITH queries are supported" in (
        response.json()["detail"]
    )

    with sqlite3.connect(database_path) as connection:
        after = connection.execute(
            "SELECT COUNT(*) FROM audit_logs"
        ).fetchone()[0]

    assert before == after == 500


def test_advisor_endpoint_returns_candidate_without_executing_ddl(
    connected_database,
):
    connection_id = connected_database["connection_id"]

    response = client.post(
        f"/api/sqlite/connections/{connection_id}/advise",
        json={
            "query": QUERY,
            "parameters": ["LOGIN"],
            "query_shape": {
                "table": "audit_logs",
                "equality_columns": ["action"],
                "order_by": [
                    {
                        "column": "created_at",
                        "direction": "DESC",
                    }
                ],
            },
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["engine"] == "querysherlock-sqlite-advisor"
    assert len(data["candidates"]) >= 1
    assert data["candidates"][0]["id"] == (
        "SQLITE_COMPOSITE_INDEX_CANDIDATE"
    )

    assert data["safety"]["read_only"] is True
    assert data["safety"]["ddl_executed"] is False
    assert data["safety"]["original_database_modified"] is False


def test_benchmark_endpoint_uses_temporary_database_copy(
    connected_database,
):
    connection_id = connected_database["connection_id"]
    database_path = connected_database["database_path"]

    with sqlite3.connect(database_path) as connection:
        before_count = connection.execute(
            "SELECT COUNT(*) FROM audit_logs"
        ).fetchone()[0]

        before_indexes = {
            row[1]
            for row in connection.execute(
                "PRAGMA index_list('audit_logs')"
            ).fetchall()
        }

    response = client.post(
        f"/api/sqlite/connections/{connection_id}/benchmark",
        json={
            "query": QUERY.replace(
                "ORDER BY created_at DESC",
                "ORDER BY created_at DESC, id DESC",
            ),
            "parameters": ["LOGIN"],
            "table_name": "audit_logs",
            "index_name": "idx_qs_action_created_at",
            "columns": ["action", "created_at"],
            "repetitions": 3,
            "warmups": 0,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["engine"] == "querysherlock-sqlite-benchmark"
    assert data["status"] in {
        "validated",
        "promising",
        "inconclusive",
    }

    assert data["results"]["equivalent"] is True
    assert data["timing"]["repetitions"] == 3

    assert data["safety"]["original_database_modified"] is False
    assert data["safety"]["candidate_index_created_on_temporary_copy"] is True
    assert data["safety"]["query_results_exposed"] is False

    with sqlite3.connect(database_path) as connection:
        after_count = connection.execute(
            "SELECT COUNT(*) FROM audit_logs"
        ).fetchone()[0]

        after_indexes = {
            row[1]
            for row in connection.execute(
                "PRAGMA index_list('audit_logs')"
            ).fetchall()
        }

    assert after_count == before_count == 500
    assert after_indexes == before_indexes


def test_disconnect_removes_connection(connected_database):
    connection_id = connected_database["connection_id"]

    response = client.delete(
        f"/api/sqlite/connections/{connection_id}"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "disconnected"

    metadata_response = client.get(
        f"/api/sqlite/connections/{connection_id}/metadata"
    )

    assert metadata_response.status_code == 404


def test_unknown_connection_returns_404():
    response = client.get(
        "/api/sqlite/connections/unknown-connection/metadata"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Database connection not found."

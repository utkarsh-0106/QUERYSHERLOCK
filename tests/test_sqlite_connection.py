import sqlite3

import pytest

from app.sqlite.connection import connect_read_only, read_only_connection


def create_database(path):
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE sample (id INTEGER PRIMARY KEY, name TEXT)"
        )
        connection.execute(
            "INSERT INTO sample (name) VALUES (?)",
            ("example",),
        )


def test_connect_read_only_can_read(tmp_path):
    database_path = tmp_path / "sample.db"
    create_database(database_path)

    connection = connect_read_only(database_path)

    try:
        row = connection.execute(
            "SELECT id, name FROM sample"
        ).fetchone()

        assert row["id"] == 1
        assert row["name"] == "example"
    finally:
        connection.close()


def test_connect_read_only_rejects_insert(tmp_path):
    database_path = tmp_path / "sample.db"
    create_database(database_path)

    connection = connect_read_only(database_path)

    try:
        with pytest.raises(sqlite3.OperationalError):
            connection.execute(
                "INSERT INTO sample (name) VALUES (?)",
                ("should fail",),
            )
    finally:
        connection.close()


def test_read_only_context_manager_closes_connection(tmp_path):
    database_path = tmp_path / "sample.db"
    create_database(database_path)

    with read_only_connection(database_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM sample"
        ).fetchone()[0] == 1

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_missing_database_path_raises(tmp_path):
    missing_path = tmp_path / "missing.db"

    with pytest.raises(FileNotFoundError):
        connect_read_only(missing_path)

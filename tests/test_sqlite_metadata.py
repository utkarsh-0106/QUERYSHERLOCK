import sqlite3

from app.sqlite.metadata import inspect_database


def create_database(path):
    with sqlite3.connect(path) as connection:
        connection.execute(
            """
            CREATE TABLE departments (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL UNIQUE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE employees (
                id INTEGER PRIMARY KEY,
                department_id INTEGER NOT NULL,
                email TEXT NOT NULL
            )
            """
        )
        connection.execute(
            "CREATE INDEX idx_employees_department "
            "ON employees(department_id)"
        )
        connection.execute(
            """
            CREATE TABLE private_data (
                id INTEGER PRIMARY KEY,
                secret TEXT
            )
            """
        )
        connection.execute(
            "INSERT INTO private_data (secret) VALUES ('do not expose')"
        )


def test_inspect_database_returns_tables_and_columns(tmp_path):
    database_path = tmp_path / "metadata.db"
    create_database(database_path)

    result = inspect_database(database_path)

    assert result["database_type"] == "sqlite"

    table_names = {
        table["name"] for table in result["tables"]
    }
    assert table_names == {
        "departments",
        "employees",
        "private_data",
    }

    employees = next(
        table for table in result["tables"]
        if table["name"] == "employees"
    )
    assert [column["name"] for column in employees["columns"]] == [
        "id",
        "department_id",
        "email",
    ]


def test_inspect_database_detects_indexes(tmp_path):
    database_path = tmp_path / "metadata.db"
    create_database(database_path)

    result = inspect_database(database_path)

    employees = next(
        table for table in result["tables"]
        if table["name"] == "employees"
    )

    index = next(
        index for index in employees["indexes"]
        if index["name"] == "idx_employees_department"
    )

    assert index["columns"] == ["department_id"]
    assert index["unique"] is False


def test_inspect_database_does_not_expose_application_records(tmp_path):
    database_path = tmp_path / "metadata.db"
    create_database(database_path)

    result = inspect_database(database_path)

    assert "do not expose" not in repr(result)
    assert "secret" in {
        column["name"]
        for table in result["tables"]
        for column in table["columns"]
    }


def test_inspect_database_does_not_modify_database(tmp_path):
    database_path = tmp_path / "metadata.db"
    create_database(database_path)

    with sqlite3.connect(database_path) as connection:
        before = connection.execute(
            "SELECT COUNT(*) FROM private_data"
        ).fetchone()[0]

    inspect_database(database_path)

    with sqlite3.connect(database_path) as connection:
        after = connection.execute(
            "SELECT COUNT(*) FROM private_data"
        ).fetchone()[0]

    assert before == after == 1

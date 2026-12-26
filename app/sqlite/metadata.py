import sqlite3
from pathlib import Path
from typing import Any

from app.sqlite.connection import read_only_connection


def _quote_identifier(identifier: str) -> str:
    """Safely quote a SQLite identifier."""
    return '"' + identifier.replace('"', '""') + '"'


def inspect_database(database_path: str | Path) -> dict[str, Any]:
    """Inspect SQLite tables, columns, indexes, and foreign keys.

    No application records are read and no database changes are made.
    """
    with read_only_connection(database_path) as connection:
        tables = connection.execute(
            """
            SELECT name, sql
            FROM sqlite_master
            WHERE type = 'table'
              AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()

        result = {
            "database": str(Path(database_path).expanduser().resolve()),
            "database_type": "sqlite",
            "sqlite_version": sqlite3.sqlite_version,
            "tables": [],
        }

        for table in tables:
            table_name = table["name"]
            quoted_table = _quote_identifier(table_name)

            columns = connection.execute(
                f"PRAGMA table_info({quoted_table})"
            ).fetchall()

            indexes = connection.execute(
                f"PRAGMA index_list({quoted_table})"
            ).fetchall()

            foreign_keys = connection.execute(
                f"PRAGMA foreign_key_list({quoted_table})"
            ).fetchall()

            index_details = []

            for index in indexes:
                index_name = index["name"]
                quoted_index = _quote_identifier(index_name)

                index_columns = connection.execute(
                    f"PRAGMA index_info({quoted_index})"
                ).fetchall()

                index_details.append({
                    "name": index_name,
                    "columns": [
                        column["name"]
                        for column in index_columns
                    ],
                    "unique": bool(index["unique"]),
                    "origin": index["origin"],
                    "partial": bool(index["partial"]),
                })

            result["tables"].append({
                "name": table_name,
                "columns": [
                    {
                        "name": column["name"],
                        "type": column["type"],
                        "not_null": bool(column["notnull"]),
                        "default": column["dflt_value"],
                        "primary_key_position": column["pk"],
                    }
                    for column in columns
                ],
                "indexes": index_details,
                "foreign_keys": [
                    {
                        "column": foreign_key["from"],
                        "referenced_table": foreign_key["table"],
                        "referenced_column": foreign_key["to"],
                        "on_update": foreign_key["on_update"],
                        "on_delete": foreign_key["on_delete"],
                    }
                    for foreign_key in foreign_keys
                ],
            })

        return result

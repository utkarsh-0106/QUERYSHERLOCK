import sqlite3
from pathlib import Path
from typing import Any, Sequence

from app.sqlite.connection import read_only_connection
from app.sqlite.execution import install_query_timeout


_DENIED_ACTIONS = {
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


def _read_only_authorizer(action, arg1, arg2, database, trigger):
    if action in _DENIED_ACTIONS:
        return sqlite3.SQLITE_DENY

    return sqlite3.SQLITE_OK


def investigate_query(
    database_path: str | Path,
    query: str,
    parameters: Sequence[Any] = (),
) -> dict[str, Any]:
    """Return SQLite EXPLAIN QUERY PLAN evidence for a SELECT query."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("A non-empty SELECT query is required.")

    with read_only_connection(database_path) as connection:
        connection.set_authorizer(_read_only_authorizer)
        install_query_timeout(connection)

        try:
            rows = connection.execute(
                "EXPLAIN QUERY PLAN " + query,
                parameters,
            ).fetchall()
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Unable to investigate query: {exc}") from exc

    plan = []

    for row in rows:
        detail = row["detail"]

        if detail.startswith("SCAN "):
            operation = "SCAN"
        elif detail.startswith("SEARCH "):
            operation = "SEARCH"
        elif detail.startswith("USE TEMP B-TREE"):
            operation = "TEMP_SORT_OR_GROUP"
        else:
            operation = "OTHER"

        plan.append({
            "node_id": row["id"],
            "parent_id": row["parent"],
            "operation": operation,
            "detail": detail,
        })

    return {
        "database_type": "sqlite",
        "plan": plan,
        "summary": {
            "scan_count": sum(
                node["operation"] == "SCAN" for node in plan
            ),
            "search_count": sum(
                node["operation"] == "SEARCH" for node in plan
            ),
            "temp_btree_count": sum(
                node["operation"] == "TEMP_SORT_OR_GROUP"
                for node in plan
            ),
        },
    }

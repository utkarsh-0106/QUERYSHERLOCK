"""In-memory registry for read-only SQLite database connections."""

from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from app.sqlite.connection import read_only_connection


_connections: dict[str, dict[str, Any]] = {}
_registry_lock = RLock()


def test_database(database_path: str | Path) -> dict[str, str]:
    """Validate and test an existing SQLite database without modifying it."""

    path = Path(database_path).expanduser().resolve(strict=True)

    if not path.is_file():
        raise ValueError("The supplied path must reference a database file.")

    try:
        with read_only_connection(path) as connection:
            version = connection.execute(
                "SELECT sqlite_version()"
            ).fetchone()[0]

            connection.execute("SELECT name FROM sqlite_master LIMIT 1")
    except Exception as exc:
        raise ValueError(
            "Unable to open this file as a readable SQLite database."
        ) from exc

    return {
        "database_type": "sqlite",
        "database_name": path.name,
        "sqlite_version": version,
        "status": "connected",
    }


def register_database(database_path: str | Path) -> dict[str, str]:
    """Register an existing SQLite database using an opaque connection ID."""

    test_result = test_database(database_path)
    path = Path(database_path).expanduser().resolve(strict=True)
    connection_id = str(uuid4())

    with _registry_lock:
        _connections[connection_id] = {
            "path": path,
            "name": test_result["database_name"],
            "sqlite_version": test_result["sqlite_version"],
        }

    return {
        "connection_id": connection_id,
        "database_type": "sqlite",
        "database_name": test_result["database_name"],
        "sqlite_version": test_result["sqlite_version"],
        "status": "connected",
    }


def get_database_path(connection_id: str) -> Path:
    """Resolve a registered connection ID to its server-side database path."""

    with _registry_lock:
        database = _connections.get(connection_id)

        if database is None:
            raise KeyError("Database connection not found.")

        return database["path"]


def list_databases() -> list[dict[str, str]]:
    """List registered databases without exposing filesystem paths."""

    with _registry_lock:
        return [
            {
                "connection_id": connection_id,
                "database_type": "sqlite",
                "database_name": database["name"],
                "sqlite_version": database["sqlite_version"],
                "status": "connected",
            }
            for connection_id, database in _connections.items()
        ]


def disconnect_database(connection_id: str) -> bool:
    """Remove a registered database connection."""

    with _registry_lock:
        return _connections.pop(connection_id, None) is not None

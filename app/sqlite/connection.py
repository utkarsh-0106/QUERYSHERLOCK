from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator


def connect_read_only(database_path: str | Path) -> sqlite3.Connection:
    """Open an existing SQLite database with write operations disabled."""
    path = Path(database_path).expanduser().resolve(strict=True)

    if not path.is_file():
        raise ValueError(f"SQLite database path is not a file: {path}")

    database_uri = f"{path.as_uri()}?mode=ro"

    connection = sqlite3.connect(
        database_uri,
        uri=True,
        timeout=10,
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only = ON")

    return connection


@contextmanager
def read_only_connection(
    database_path: str | Path,
) -> Iterator[sqlite3.Connection]:
    """Provide a read-only SQLite connection and always close it."""
    connection = connect_read_only(database_path)

    try:
        yield connection
    finally:
        connection.close()

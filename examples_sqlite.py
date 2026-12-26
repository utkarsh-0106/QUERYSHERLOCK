"""Basic QUERYSHERLOCK SQLite workflow."""

from pathlib import Path

from app.sqlite import (
    inspect_database,
    investigate_database,
    advise_sqlite_index,
)

database_path = input("Enter SQLite database path: ").strip()
path = Path(database_path).expanduser()

if not path.is_file():
    raise SystemExit(f"Database not found: {path}")

metadata = inspect_database(path)

print("\nDATABASE")
print("Type:", metadata["database_type"])
print("SQLite version:", metadata["sqlite_version"])

print("\nTABLES")
for table in metadata["tables"]:
    print("-", table["name"])

print("\nQUERY INVESTIGATION")
query = """
SELECT id, created_at
FROM audit_logs
WHERE action = ?
ORDER BY created_at DESC
"""

investigation = investigate_database(
    database_path=path,
    query=query,
    parameters=("LOGIN",),
)

print("Status:", investigation["status"])
print("Summary:", investigation["summary"])
print("Findings:", investigation["findings"])

print("\nINDEX ADVISOR")
candidates = advise_sqlite_index(
    metadata=metadata,
    investigation=investigation,
    query_shape={
        "table": "audit_logs",
        "equality_columns": ["action"],
        "order_by": [
            {"column": "created_at", "direction": "DESC"}
        ],
    },
)

for candidate in candidates:
    print("Index:", candidate["index_name"])
    print("DDL:", candidate["suggested_ddl"])
    print("Status:", candidate["status"])

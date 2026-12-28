from typing import Any

from sqlalchemy import text

from app.db.connection import engine, require_database_config


TABLE_METADATA_QUERY = text("""
    SELECT
        n.nspname AS schema_name,
        c.relname AS table_name,
        c.reltuples::BIGINT AS estimated_rows,
        pg_total_relation_size(c.oid) AS total_size_bytes,
        pg_relation_size(c.oid) AS table_size_bytes,
        pg_indexes_size(c.oid) AS indexes_size_bytes
    FROM pg_class c
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = :schema_name
      AND c.relkind IN ('r', 'p')
    ORDER BY c.relname
""")

INDEX_METADATA_QUERY = text("""
    SELECT
        schemaname AS schema_name,
        tablename AS table_name,
        indexname AS index_name,
        indexdef AS index_definition
    FROM pg_indexes
    WHERE schemaname = :schema_name
    ORDER BY tablename, indexname
""")

COLUMN_STATISTICS_QUERY = text("""
    SELECT
        schemaname AS schema_name,
        tablename AS table_name,
        attname AS column_name,
        null_frac,
        n_distinct,
        most_common_vals::TEXT AS most_common_values,
        most_common_freqs,
        correlation
    FROM pg_stats
    WHERE schemaname = :schema_name
    ORDER BY tablename, attname
""")


def collect_database_metadata(
    schema_name: str = "public",
) -> dict[str, Any]:
    """Collect read-only table, index, and column statistics."""

    require_database_config()

    with engine.connect() as connection:
        tables = connection.execute(
            TABLE_METADATA_QUERY,
            {"schema_name": schema_name},
        ).mappings().all()

        indexes = connection.execute(
            INDEX_METADATA_QUERY,
            {"schema_name": schema_name},
        ).mappings().all()

        columns = connection.execute(
            COLUMN_STATISTICS_QUERY,
            {"schema_name": schema_name},
        ).mappings().all()

    return {
        "schema": schema_name,
        "tables": [dict(row) for row in tables],
        "indexes": [dict(row) for row in indexes],
        "columns": [dict(row) for row in columns],
    }

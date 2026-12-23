from unittest.mock import MagicMock

import app.collector.metadata as metadata


def install_mock_metadata_engine(monkeypatch, tables, indexes, columns):
    results = []

    for rows in (tables, indexes, columns):
        result = MagicMock()
        result.mappings.return_value.all.return_value = rows
        results.append(result)

    connection = MagicMock()
    connection.execute.side_effect = results

    context = MagicMock()
    context.__enter__.return_value = connection
    context.__exit__.return_value = False

    fake_engine = MagicMock()
    fake_engine.connect.return_value = context

    monkeypatch.setattr(metadata, "engine", fake_engine)

    return connection


def test_collects_all_metadata_categories(monkeypatch):
    tables = [
        {
            "schema_name": "public",
            "table_name": "orders",
            "estimated_rows": 200000,
            "total_size_bytes": 27140096,
            "table_size_bytes": 14893056,
            "indexes_size_bytes": 12206080,
        }
    ]

    indexes = [
        {
            "schema_name": "public",
            "table_name": "orders",
            "index_name": "idx_orders_status",
            "index_definition": "CREATE INDEX idx_orders_status ON public.orders USING btree (status)",
        }
    ]

    columns = [
        {
            "schema_name": "public",
            "table_name": "orders",
            "column_name": "status",
            "null_frac": 0.0,
            "n_distinct": 3.0,
            "most_common_values": "{pending,completed,cancelled}",
            "most_common_freqs": [0.5, 0.25, 0.25],
            "correlation": 0.1,
        }
    ]

    connection = install_mock_metadata_engine(
        monkeypatch, tables, indexes, columns
    )

    report = metadata.collect_database_metadata()

    assert report["schema"] == "public"
    assert report["tables"] == tables
    assert report["indexes"] == indexes
    assert report["columns"] == columns

    assert all(
        isinstance(row, dict)
        for category in ("tables", "indexes", "columns")
        for row in report[category]
    )

    assert connection.execute.call_count == 3


def test_passes_requested_schema_to_all_queries(monkeypatch):
    connection = install_mock_metadata_engine(
        monkeypatch, [], [], []
    )

    report = metadata.collect_database_metadata(
        schema_name="analytics"
    )

    assert report == {
        "schema": "analytics",
        "tables": [],
        "indexes": [],
        "columns": [],
    }

    for call in connection.execute.call_args_list:
        assert call.args[1] == {"schema_name": "analytics"}


def test_empty_schema_returns_empty_metadata(monkeypatch):
    install_mock_metadata_engine(
        monkeypatch, [], [], []
    )

    report = metadata.collect_database_metadata()

    assert report["tables"] == []
    assert report["indexes"] == []
    assert report["columns"] == []

import pytest

from app.collector.workload_collector import (
    classify_query,
    collect_workload_stats,
)


@pytest.mark.parametrize(
    ("query", "expected_operation", "expected_class"),
    [
        (
            "SELECT * FROM orders WHERE status = $1",
            "SELECT",
            "application_candidate",
        ),
        (
            "EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM orders",
            "EXPLAIN",
            "diagnostic",
        ),
        (
            "CREATE INDEX idx_orders_status ON orders(status)",
            "CREATE",
            "schema_change",
        ),
        (
            "ANALYZE public.orders",
            "ANALYZE",
            "maintenance",
        ),
        (
            "INSERT INTO orders SELECT * FROM staging_orders",
            "INSERT",
            "bulk_write",
        ),
        (
            "UPDATE orders SET status = $1 WHERE id = $2",
            "UPDATE",
            "write",
        ),
    ],
)
def test_classifies_query_types(
    query, expected_operation, expected_class
):
    result = classify_query(query)

    assert result["operation"] == expected_operation
    assert result["workload_class"] == expected_class


def test_rejects_invalid_top_n():
    with pytest.raises(ValueError):
        collect_workload_stats(top_n=0)


@pytest.mark.parametrize(
    "query",
    [
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "SAVEPOINT my_savepoint",
    ],
)
def test_classifies_transaction_control(query):
    result = classify_query(query)

    assert result["workload_class"] == "transaction_control"


def test_ranking_can_exclude_diagnostic_queries():
    from app.collector.workload_collector import rank_queries

    queries = [
        {
            "workload_class": "diagnostic",
            "total_exec_time": 1000,
        },
        {
            "workload_class": "application_candidate",
            "total_exec_time": 100,
        },
    ]

    result = rank_queries(
        queries,
        "total_exec_time",
        5,
        {"application_candidate"},
    )

    assert len(result) == 1
    assert result[0]["total_exec_time"] == 100


def make_workload_row(query, calls, total_time, wal_bytes):
    return {
        "query_id": str(calls),
        "query": query,
        "calls": calls,
        "total_exec_time": total_time,
        "mean_exec_time": total_time / calls,
        "min_exec_time": total_time / calls,
        "max_exec_time": total_time / calls,
        "stddev_exec_time": None,
        "rows": 10,
        "shared_blks_hit": 20,
        "shared_blks_read": 2,
        "shared_blks_dirtied": 0,
        "shared_blks_written": 0,
        "temp_blks_read": 0,
        "temp_blks_written": 0,
        "blk_read_time": None,
        "blk_write_time": None,
        "wal_bytes": wal_bytes,
    }


def install_mock_workload_engine(monkeypatch, rows):
    from unittest.mock import MagicMock
    import app.collector.workload_collector as workload_collector

    context_result = MagicMock()
    context_result.mappings.return_value.one.return_value = {
        "database": "querysherlock",
        "stats_reset": "2026-12-20T08:51:35+00:00",
        "dealloc": 0,
        "track_io_timing": False,
    }

    workload_result = MagicMock()
    workload_result.mappings.return_value.all.return_value = rows

    connection = MagicMock()
    connection.execute.side_effect = [context_result, workload_result]

    context = MagicMock()
    context.__enter__.return_value = connection
    context.__exit__.return_value = False

    fake_engine = MagicMock()
    fake_engine.connect.return_value = context

    monkeypatch.setattr(workload_collector, "engine", fake_engine)


def test_workload_report_converts_decimal_wal_bytes_to_json_safe_integer(monkeypatch):
    import json
    from decimal import Decimal

    rows = [
        make_workload_row(
            "SELECT * FROM orders WHERE status = $1",
            5,
            250.0,
            Decimal("34544981"),
        ),
    ]
    install_mock_workload_engine(monkeypatch, rows)

    report = collect_workload_stats(top_n=5)

    assert report["database"] == "querysherlock"
    assert report["statistics_context"]["stats_reset"] == (
        "2026-12-20T08:51:35+00:00"
    )
    assert report["statistics_context"]["dealloc"] == 0
    assert report["statistics_context"]["track_io_timing"] is False
    assert report["metric_units"]["execution_time"] == "milliseconds"
    assert report["metric_units"]["block_read_time"] == "milliseconds"
    assert report["metric_units"]["wal_bytes"] == "bytes"
    assert report["queries"][0]["total_exec_time_ms"] == 250.0
    assert report["queries"][0]["mean_exec_time_ms"] == 50.0
    assert report["queries"][0]["wal_bytes"] == 34544981
    assert isinstance(report["queries"][0]["wal_bytes"], int)
    assert report["queries"][0]["stddev_exec_time"] == 0.0

    # Reject NaN and Infinity as well as unsupported JSON types.
    json.dumps(report, allow_nan=False)


def test_empty_workload_report_is_json_serializable(monkeypatch):
    import json

    install_mock_workload_engine(monkeypatch, [])

    report = collect_workload_stats(top_n=5)

    assert report["database"] == "querysherlock"
    assert report["total_query_fingerprints"] == 0
    assert report["queries"] == []

    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize(
    "query",
    [
        "SELECT * FROM information_schema.columns",
        "SELECT * FROM pg_indexes WHERE tablename = $1",
        "SELECT * FROM pg_catalog.pg_class",
        (
            "WITH catalog AS ("
            "SELECT * FROM information_schema.tables"
            ") SELECT * FROM catalog"
        ),
    ],
)
def test_classifies_catalog_queries_as_diagnostic(query):
    result = classify_query(query)

    assert result["operation"] == "SELECT"
    assert result["workload_class"] == "diagnostic"

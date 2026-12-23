from unittest.mock import MagicMock

import pytest
from sqlalchemy import URL

from app.benchmark import runner


def test_rejects_application_database(monkeypatch):
    fake_engine = MagicMock()
    fake_engine.url = URL.create(
        "postgresql+psycopg",
        host="127.0.0.1",
        database="querysherlock",
    )
    monkeypatch.setattr(runner, "benchmark_engine", fake_engine)

    with pytest.raises(RuntimeError, match="unexpected database"):
        runner.validate_benchmark_target()


def test_rejects_non_local_database_host(monkeypatch):
    fake_engine = MagicMock()
    fake_engine.url = URL.create(
        "postgresql+psycopg",
        host="db.example.com",
        database=runner.BENCHMARK_DATABASE,
    )
    monkeypatch.setattr(runner, "benchmark_engine", fake_engine)

    with pytest.raises(RuntimeError, match="non-local"):
        runner.validate_benchmark_target()


def test_restores_index_if_benchmark_fails(monkeypatch):
    database_result = MagicMock()
    database_result.scalar_one.return_value = runner.BENCHMARK_DATABASE

    index_result = MagicMock()
    index_result.scalar_one_or_none.return_value = (
        "CREATE INDEX idx_orders_status_created_at "
        "ON public.orders USING btree (status, created_at)"
    )

    precheck_connection = MagicMock()
    precheck_connection.execute.side_effect = [
        database_result,
        index_result,
    ]

    precheck_context = MagicMock()
    precheck_context.__enter__.return_value = precheck_connection
    precheck_context.__exit__.return_value = False

    drop_connection = MagicMock()
    drop_context = MagicMock()
    drop_context.__enter__.return_value = drop_connection
    drop_context.__exit__.return_value = False

    restore_connection = MagicMock()
    restore_context = MagicMock()
    restore_context.__enter__.return_value = restore_connection
    restore_context.__exit__.return_value = False

    fake_engine = MagicMock()
    fake_engine.url = runner.benchmark_engine.url
    fake_engine.connect.return_value = precheck_context
    fake_engine.begin.side_effect = [drop_context, restore_context]

    monkeypatch.setattr(runner, "benchmark_engine", fake_engine)
    failing_benchmark = MagicMock(
        side_effect=RuntimeError("simulated benchmark failure")
    )
    monkeypatch.setattr(
        runner, "benchmark_configuration", failing_benchmark
    )

    with pytest.raises(RuntimeError, match="simulated benchmark failure"):
        runner.run_benchmark()

    executed_sql = [
        str(call.args[0])
        for call in restore_connection.execute.call_args_list
    ]

    assert any("CREATE INDEX" in sql for sql in executed_sql)
    assert any("ANALYZE public.orders" in sql for sql in executed_sql)

import importlib
from datetime import datetime, timedelta

import pytest

from app.core import workload


def test_cutoff_matches_reference_timestamp_and_lookback():
    expected = workload.REFERENCE_TIMESTAMP - timedelta(
        days=workload.LOOKBACK_DAYS
    )

    assert workload.WORKLOAD_CUTOFF == expected
    assert workload.get_workload_cutoff() == expected


def test_environment_overrides_are_applied(monkeypatch):
    with monkeypatch.context() as env:
        env.setenv(
            "QUERYSHERLOCK_REFERENCE_TIMESTAMP",
            "2026-12-15T12:00:00",
        )
        env.setenv("QUERYSHERLOCK_LOOKBACK_DAYS", "14")

        config = importlib.reload(workload)

        assert config.REFERENCE_TIMESTAMP == datetime(2026, 12, 15, 12, 0)
        assert config.LOOKBACK_DAYS == 14
        assert config.WORKLOAD_CUTOFF == datetime(2026, 12, 1, 12, 0)

    importlib.reload(workload)


def test_non_positive_lookback_is_rejected(monkeypatch):
    with monkeypatch.context() as env:
        env.setenv("QUERYSHERLOCK_LOOKBACK_DAYS", "0")

        with pytest.raises(ValueError, match="must be positive"):
            importlib.reload(workload)

    importlib.reload(workload)


def test_all_queries_use_identical_filters_and_joins():
    base_query = " ".join(str(workload.INVESTIGATION_QUERY).split())

    explain_query = " ".join(str(workload.EXPLAIN_QUERY).split())
    explain_body = explain_query.split("FORMAT JSON)", 1)[1].strip()

    benchmark_query = " ".join(
        str(workload.BENCHMARK_EXPLAIN_QUERY).split()
    )
    benchmark_body = benchmark_query.split("FORMAT JSON)", 1)[1].strip()

    assert base_query == explain_body
    assert base_query == benchmark_body

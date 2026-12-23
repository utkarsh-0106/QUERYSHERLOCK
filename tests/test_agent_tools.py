import pytest

import app.agent.tools as agent_tools


def test_tool_registry_contains_only_expected_tools():
    assert set(agent_tools.TOOL_FUNCTIONS) == {
        "get_workload_stats",
        "get_database_metadata",
        "get_database_health",
        "investigate_query",
    }


def test_rejects_unregistered_tool():
    with pytest.raises(ValueError, match="Unregistered tool"):
        agent_tools.execute_tool("execute_sql", {})


@pytest.mark.parametrize("value", [0, 51, -1, True, "10", 1.5])
def test_rejects_invalid_workload_limit(value):
    with pytest.raises(ValueError):
        agent_tools.execute_tool(
            "get_workload_stats",
            {"top_n": value},
        )


def test_workload_tool_passes_valid_limit(monkeypatch):
    expected = {"database": "querysherlock", "queries": []}

    def fake_collector(top_n):
        assert top_n == 5
        return expected

    monkeypatch.setattr(
        agent_tools,
        "collect_workload_stats",
        fake_collector,
    )

    assert agent_tools.execute_tool(
        "get_workload_stats",
        {"top_n": 5},
    ) == expected


@pytest.mark.parametrize("schema", ["", "   ", "x" * 64, None])
def test_rejects_invalid_schema_name(schema):
    with pytest.raises(ValueError):
        agent_tools.execute_tool(
            "get_database_metadata",
            {"schema_name": schema},
        )



def test_workload_tool_removes_ambiguous_timing_fields(monkeypatch):
    original = {
        "metric_units": {"execution_time": "milliseconds"},
        "queries": [{
            "total_exec_time": 1941.34,
            "total_exec_time_ms": 1941.34,
            "mean_exec_time": 32.732,
            "mean_exec_time_ms": 32.732,
            "calls": 10,
        }],
        "top_by_total_time": [{
            "total_exec_time": 1941.34,
            "total_exec_time_ms": 1941.34,
        }],
    }

    monkeypatch.setattr(
        agent_tools,
        "collect_workload_stats",
        lambda top_n: original,
    )

    result = agent_tools.get_workload_stats(top_n=5)

    assert "total_exec_time" not in result["queries"][0]
    assert "mean_exec_time" not in result["queries"][0]
    assert result["queries"][0]["total_exec_time_ms"] == 1941.34
    assert result["queries"][0]["mean_exec_time_ms"] == 32.732

    assert "total_exec_time" not in result["top_by_total_time"][0]
    assert result["top_by_total_time"][0]["total_exec_time_ms"] == 1941.34

    # The collector's original report must remain unchanged.
    assert original["queries"][0]["total_exec_time"] == 1941.34


def test_workload_tool_preserves_legacy_fields_without_aliases(monkeypatch):
    original = {
        "queries": [{"total_exec_time": 100.0}],
    }

    monkeypatch.setattr(
        agent_tools,
        "collect_workload_stats",
        lambda top_n: original,
    )

    result = agent_tools.get_workload_stats(top_n=5)

    assert result["queries"][0]["total_exec_time"] == 100.0



def test_metadata_tool_passes_valid_schema(monkeypatch):
    expected = {"schema": "public", "tables": [], "indexes": [], "columns": []}

    def fake_collector(schema_name):
        assert schema_name == "public"
        return expected

    monkeypatch.setattr(
        agent_tools,
        "collect_database_metadata",
        fake_collector,
    )

    assert agent_tools.execute_tool(
        "get_database_metadata",
        {"schema_name": "public"},
    ) == expected


def test_health_tool_returns_connection_status(monkeypatch):
    monkeypatch.setattr(
        agent_tools,
        "check_database_connection",
        lambda: "PostgreSQL 16",
    )

    assert agent_tools.execute_tool(
        "get_database_health",
        {},
    ) == {
        "connected": True,
        "version": "PostgreSQL 16",
    }


def test_investigation_tool_delegates_to_existing_runner(monkeypatch):
    import app.investigator.runner as runner

    expected = {"database": "querysherlock", "findings": []}

    monkeypatch.setattr(
        runner,
        "run_investigation",
        lambda: expected,
    )

    assert agent_tools.execute_tool("investigate_query", {}) == expected


def test_rejects_unexpected_tool_arguments():
    with pytest.raises(ValueError, match="Invalid arguments"):
        agent_tools.execute_tool(
            "get_database_health",
            {"sql": "DROP TABLE customers"},
        )


def test_tool_schemas_match_registered_tools():
    schema_names = {
        item["function"]["name"]
        for item in agent_tools.TOOL_SCHEMAS
    }

    assert schema_names == set(agent_tools.TOOL_FUNCTIONS)

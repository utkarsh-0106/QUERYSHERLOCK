from copy import deepcopy
from typing import Any, Callable

from app.db.connection import check_database_connection
from app.collector.metadata import collect_database_metadata
from app.collector.workload_collector import collect_workload_stats


def _remove_ambiguous_timing_fields(value: Any) -> None:
    """Remove legacy timing keys when explicit millisecond aliases exist."""
    legacy_fields = (
        "total_exec_time",
        "mean_exec_time",
        "min_exec_time",
        "max_exec_time",
        "stddev_exec_time",
        "blk_read_time",
        "blk_write_time",
    )

    if isinstance(value, dict):
        for field in legacy_fields:
            if field in value and f"{field}_ms" in value:
                del value[field]

        for nested in value.values():
            _remove_ambiguous_timing_fields(nested)

    elif isinstance(value, list):
        for item in value:
            _remove_ambiguous_timing_fields(item)


def _prepare_workload_report(report: dict[str, Any]) -> dict[str, Any]:
    """Prepare an unambiguous copy of workload evidence for the LLM."""
    result = deepcopy(report)
    _remove_ambiguous_timing_fields(result)
    return result


def get_workload_stats(top_n: int = 10) -> dict[str, Any]:
    """Return PostgreSQL workload statistics."""
    if isinstance(top_n, bool) or not isinstance(top_n, int):
        raise ValueError("top_n must be an integer.")

    if not 1 <= top_n <= 50:
        raise ValueError("top_n must be between 1 and 50.")

    report = collect_workload_stats(top_n=top_n)
    return _prepare_workload_report(report)


def get_database_metadata(schema_name: str = "public") -> dict[str, Any]:
    """Return read-only database metadata."""
    if not isinstance(schema_name, str) or not schema_name.strip():
        raise ValueError("schema_name must be a non-empty string.")

    if len(schema_name) > 63:
        raise ValueError("schema_name exceeds PostgreSQL's identifier limit.")

    return collect_database_metadata(schema_name=schema_name)


def get_database_health() -> dict[str, Any]:
    """Check database connectivity and server version."""
    version = check_database_connection()

    return {
        "connected": True,
        "version": version,
    }


def investigate_query() -> dict[str, Any]:
    """Run the existing end-to-end PostgreSQL investigation."""
    from app.investigator.runner import run_investigation

    return run_investigation()


TOOL_FUNCTIONS: dict[str, Callable[..., dict[str, Any]]] = {
    "get_workload_stats": get_workload_stats,
    "get_database_metadata": get_database_metadata,
    "get_database_health": get_database_health,
    "investigate_query": investigate_query,
}


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "get_workload_stats",
            "description": "Collect PostgreSQL workload statistics and query rankings. All execution-time and block I/O timing fields ending in _ms are milliseconds; wal_bytes is bytes; calls is a count. Legacy ambiguous timing fields are omitted when explicit _ms fields are available.",
            "parameters": {
                "type": "object",
                "properties": {
                    "top_n": {
                        "type": "integer",
                        "description": "Number of queries to return, between 1 and 50.",
                    }
                },
                "required": ["top_n"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_database_metadata",
            "description": "Inspect tables, columns, indexes and database statistics.",
            "parameters": {
                "type": "object",
                "properties": {
                    "schema_name": {
                        "type": "string",
                        "description": "PostgreSQL schema to inspect. Defaults to public.",
                    }
                },
                "required": ["schema_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_database_health",
            "description": "Check PostgreSQL connectivity and server version.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "investigate_query",
            "description": "Run the complete read-only PostgreSQL query investigation pipeline.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        },
    },
]


def execute_tool(
    name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Execute only registered diagnostic tools with validated arguments."""
    if name not in TOOL_FUNCTIONS:
        raise ValueError(f"Unregistered tool: {name}")

    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be an object.")

    function = TOOL_FUNCTIONS[name]

    try:
        return function(**arguments)
    except TypeError as exc:
        raise ValueError(f"Invalid arguments for {name}: {exc}") from exc

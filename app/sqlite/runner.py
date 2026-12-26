from pathlib import Path
from typing import Any, Sequence

from app.sqlite.findings import generate_sqlite_findings
from app.sqlite.investigator import investigate_query


def investigate_database(
    database_path: str | Path,
    query: str,
    parameters: Sequence[Any] = (),
) -> dict[str, Any]:
    """Run a complete read-only SQLite investigation."""

    plan_result = investigate_query(
        database_path=database_path,
        query=query,
        parameters=parameters,
    )

    findings = generate_sqlite_findings(plan_result)

    summary = plan_result["summary"]

    return {
        "engine": "querysherlock-sqlite",
        "database": str(Path(database_path).expanduser().resolve()),
        "query": query,
        "parameter_count": len(parameters),
        "status": "completed",
        "plan": plan_result["plan"],
        "summary": {
            **summary,
            "finding_count": len(findings),
            "warning_count": sum(
                item["severity"] == "warning" for item in findings
            ),
            "info_count": sum(
                item["severity"] == "info" for item in findings
            ),
        },
        "findings": findings,
        "safety": {
            "read_only": True,
            "query_executed": False,
            "application_records_returned": False,
        },
    }

from typing import Any

from app.investigator.index_advisor import analyze_index_opportunities
from app.investigator.findings import generate_findings
from app.investigator.plan_diagnostics import diagnose_plan
from app.investigator.workload_matcher import find_workload_evidence
from app.core.workload import WORKLOAD_CUTOFF


def _matching_benchmark(
    candidate: dict[str, Any],
    report: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Return benchmark evidence only for an exactly matching validated index."""
    if not isinstance(report, dict):
        return None

    identity = report.get("candidate_index")
    if not isinstance(identity, dict):
        return None

    if (
        identity.get("table") != candidate.get("table")
        or identity.get("columns") != candidate.get("candidate_columns")
        or str(identity.get("method", "")).lower() != "btree"
    ):
        return None

    if report.get("result_validation") != "passed":
        return None

    if report.get("cutoff") != WORKLOAD_CUTOFF.isoformat():
        return None

    without_index = report.get("without_index")
    with_index = report.get("with_index")

    if not isinstance(without_index, dict) or not isinstance(with_index, dict):
        return None

    before = without_index.get("median_execution_ms")
    after = with_index.get("median_execution_ms")
    before_count = without_index.get("result_count")
    after_count = with_index.get("result_count")
    runs = min(
        without_index.get("runs", 0),
        with_index.get("runs", 0),
    )

    if (
        not isinstance(before, (int, float))
        or isinstance(before, bool)
        or not isinstance(after, (int, float))
        or isinstance(after, bool)
        or before <= 0
        or after < 0
        or before_count is None
        or before_count != after_count
        or not isinstance(runs, int)
        or isinstance(runs, bool)
        or runs <= 0
    ):
        return None

    improvement = round(((before - after) / before) * 100, 2)

    return {
        "validated": True,
        "index": identity.get("name"),
        "table": identity["table"],
        "method": "btree",
        "columns": list(identity["columns"]),
        "result_validation": "passed",
        "result_count": before_count,
        "measured_runs_per_configuration": runs,
        "without_index_median_ms": before,
        "with_index_median_ms": after,
        "median_time_reduction_percent": improvement,
        "generated_at": report.get("generated_at"),
        "cutoff": report["cutoff"],
        "scope": "controlled benchmark environment; not a production guarantee",
    }


def _benchmark_for_used_index(
    parsed_plan: dict[str, Any],
    report: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Match validated benchmark evidence to an index used by the live plan."""
    if not isinstance(report, dict):
        return None

    identity = report.get("candidate_index")
    if not isinstance(identity, dict):
        return None

    index_name = identity.get("name")
    nodes = parsed_plan.get("nodes", [])

    if not isinstance(index_name, str) or not isinstance(nodes, list):
        return None

    used_indexes = {
        node.get("index_name")
        for node in nodes
        if isinstance(node, dict)
        and isinstance(node.get("index_name"), str)
    }

    if index_name not in used_indexes:
        return None

    candidate = {
        "table": identity.get("table"),
        "candidate_columns": identity.get("columns"),
    }

    return _matching_benchmark(candidate, report)


def investigate_plan(
    parsed_plan: dict[str, Any],
    metadata: dict[str, Any],
    workload_report: dict[str, Any],
    benchmark_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Connect plan analysis, workload evidence, and optional benchmark evidence."""
    query_id = parsed_plan.get("query_id")
    queries = workload_report.get("queries", [])

    workload_evidence = find_workload_evidence(
        queries,
        query_id,
    )

    statistics_context = workload_report.get("statistics_context")

    index_opportunities = analyze_index_opportunities(
        parsed_plan,
        metadata,
        workload_evidence=workload_evidence,
        statistics_context=statistics_context,
    )

    for candidate in index_opportunities:
        benchmark = _matching_benchmark(candidate, benchmark_report)
        if benchmark is not None:
            candidate["benchmark"] = benchmark
            candidate["status"] = "benchmark_validated"

    benchmark_evidence = _benchmark_for_used_index(
        parsed_plan,
        benchmark_report,
    )

    diagnostics = diagnose_plan(parsed_plan)
    investigation_findings = generate_findings(
        diagnostics,
        index_opportunities,
        benchmark_evidence=benchmark_evidence,
    )

    return {
        "query_id": query_id,
        "plan_diagnostics": diagnostics,
        "workload_match": workload_evidence is not None,
        "workload_evidence": workload_evidence,
        "index_opportunities": index_opportunities,
        "benchmark_evidence": benchmark_evidence,
        "findings": investigation_findings,
    }

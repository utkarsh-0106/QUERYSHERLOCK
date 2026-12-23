import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import text

from app.db.connection import engine
from app.collector.metadata import collect_database_metadata
from app.collector.workload_collector import collect_workload_stats
from app.investigator.engine import investigate_plan
from app.investigator.plan_parser import parse_plan


EXPLAIN_QUERY = text("""
EXPLAIN (ANALYZE, BUFFERS, VERBOSE, FORMAT JSON)
SELECT COUNT(*)
FROM public.orders o
JOIN public.customers c ON c.id = o.customer_id
WHERE o.status = 'completed'
  AND o.created_at >= :cutoff
  AND c.city = 'Delhi'
""")


def load_benchmark_report(
    report_path: Path = Path("benchmark-report.json"),
) -> dict[str, Any] | None:
    """Load an existing benchmark report without executing benchmarks."""
    try:
        report = json.loads(report_path.read_text())
    except (OSError, json.JSONDecodeError):
        return None

    return report if isinstance(report, dict) else None


def run_investigation() -> dict[str, Any]:
    """Run a read-only investigation against the local test database."""

    # Verify the database target before collecting anything.
    with engine.connect() as connection:
        database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

    if database != "querysherlock":
        raise RuntimeError(
            f"Investigation refused: unexpected database '{database}'."
        )

    print("[1/4] Collecting database metadata...")
    metadata = collect_database_metadata()

    print("[2/4] Collecting workload statistics...")
    workload_report = collect_workload_stats(top_n=10)

    print("[3/4] Capturing execution plan...")
    cutoff = datetime.now() - timedelta(days=30)

    # EXPLAIN ANALYZE executes the SELECT, so enforce read-only mode.
    with engine.connect() as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))

            raw_plan = connection.execute(
                EXPLAIN_QUERY,
                {"cutoff": cutoff},
            ).scalar_one()

    if isinstance(raw_plan, str):
        raw_plan = json.loads(raw_plan)

    parsed_plan = parse_plan(raw_plan)

    print("[4/4] Running investigation engine...")
    benchmark_report = load_benchmark_report()
    result = investigate_plan(
        parsed_plan,
        metadata,
        workload_report,
        benchmark_report=benchmark_report,
    )

    result["database"] = database
    result["execution_time_ms"] = parsed_plan["execution_time_ms"]
    result["planning_time_ms"] = parsed_plan["planning_time_ms"]
    result["node_count"] = parsed_plan["node_count"]

    return result


def main() -> None:
    result = run_investigation()

    print("\n========== QUERYSHERLOCK INVESTIGATION ==========")
    print(f"Database: {result['database']}")
    print(f"Query ID: {result['query_id']}")
    print(f"Execution time: {result['execution_time_ms']} ms")
    print(f"Planning time: {result['planning_time_ms']} ms")
    print(f"Plan nodes: {result['node_count']}")
    print(f"Workload match: {result['workload_match']}")

    if result["workload_evidence"]:
        evidence = result["workload_evidence"]
        print(f"Workload calls: {evidence['calls']}")
        print(f"Cumulative execution time: {evidence['total_exec_time_ms']} ms")

    diagnostics = result["plan_diagnostics"]

    print("\nPlan diagnostics:")
    print("\nScans:")
    for node in diagnostics["scan_nodes"]:
        print(
            f"- {node.get('node_type')} | "
            f"relation: {node.get('relation')} | "
            f"index: {node.get('index_name')}"
        )

    print("\nJoins:")
    for node in diagnostics["join_nodes"]:
        print(
            f"- {node.get('node_type')} | "
            f"type: {node.get('join_type')} | "
            f"condition: {node.get('join_condition')}"
        )

    print("\nObservations:")
    for observation in diagnostics["observations"]:
        print(f"- {observation}")

    print("\nRoot buffer summary:")
    print(json.dumps(
        diagnostics["root_buffer_summary"],
        indent=2,
    ))

    print("\nCardinality estimation:")
    cardinality_errors = diagnostics["cardinality_errors"]

    if not cardinality_errors:
        print("- No comparable row estimates available.")
    else:
        for item in cardinality_errors:
            status = (
                "SIGNIFICANT"
                if item["significant"]
                else "within threshold"
            )
            print(
                f"- {item.get('node_type')} | "
                f"relation: {item.get('relation')} | "
                f"estimated: {item['estimated_rows']} | "
                f"actual/loop: {item['actual_rows_per_loop']} | "
                f"error: {item['error_ratio']}x | "
                f"{item['direction']} | {status}"
            )

    print("\nSort diagnostics:")
    sort_diagnostics = diagnostics["sort_diagnostics"]

    if not sort_diagnostics:
        print("- No sort operations detected.")
    else:
        for item in sort_diagnostics:
            print(
                f"- Method: {item.get('sort_method')} | "
                f"Space: {item.get('sort_space_used_kb')} KB | "
                f"Type: {item.get('sort_space_type')} | "
                f"Disk spill: {item['spilled_to_disk']}"
            )

    print("\nHash diagnostics:")
    hash_diagnostics = diagnostics["hash_diagnostics"]

    if not hash_diagnostics:
        print("- No hash operations detected.")
    else:
        for item in hash_diagnostics:
            print(
                f"- Buckets: {item.get('hash_buckets')} | "
                f"Batches: {item.get('hash_batches')} | "
                f"Peak memory: {item.get('peak_memory_kb')} KB | "
                f"Multiple batches: {item['multiple_batches']}"
            )

    print("\nTemporary I/O:")
    temporary_io = diagnostics["temporary_io_nodes"]

    if not temporary_io:
        print("- No temporary I/O detected.")
    else:
        for item in temporary_io:
            print(
                f"- {item['node_type']} | "
                f"Temp reads: {item['temp_read_blocks']} blocks | "
                f"Temp writes: {item['temp_written_blocks']} blocks"
            )

    print("\nIndex opportunities:")
    print(json.dumps(
        result["index_opportunities"],
        indent=2,
        default=str,
    ))

    print("\nUnified findings:")
    findings = result["findings"]

    if not findings:
        print("- No actionable findings detected.")
    else:
        for index, finding in enumerate(findings, start=1):
            print(
                f"\n[{index}] {finding['id']} "
                f"| Severity: {finding['severity'].upper()} "
                f"| Category: {finding['category']}"
            )
            print(f"Explanation: {finding['explanation']}")
            print(f"Recommendation: {finding['recommendation']}")
            print("Evidence:")
            print(json.dumps(
                finding["evidence"],
                indent=2,
                default=str,
            ))

    print("\n=================================================")


if __name__ == "__main__":
    main()

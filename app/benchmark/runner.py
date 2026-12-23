import json
import statistics
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine, text

from app.db.connection import DATABASE_URL


BENCHMARK_DATABASE = "querysherlock_bench"
benchmark_engine = create_engine(
    DATABASE_URL.set(database=BENCHMARK_DATABASE),
    pool_pre_ping=True,
)


def validate_benchmark_target():
    if benchmark_engine.url.database != BENCHMARK_DATABASE:
        raise RuntimeError("Refusing to benchmark an unexpected database.")

    if benchmark_engine.url.host not in {"127.0.0.1", "localhost", "::1"}:
        raise RuntimeError("Refusing to benchmark a non-local PostgreSQL host.")


INDEX_NAME = "idx_orders_status_created_at"
INDEX_DDL = """
CREATE INDEX idx_orders_status_created_at
ON public.orders USING btree (status, created_at)
"""

QUERY = text("""
SELECT COUNT(*)
FROM public.orders o
JOIN public.customers c ON c.id = o.customer_id
WHERE o.status = 'completed'
  AND o.created_at >= :cutoff
  AND c.city = 'Delhi'
""")

EXPLAIN_QUERY = text("""
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT COUNT(*)
FROM public.orders o
JOIN public.customers c ON c.id = o.customer_id
WHERE o.status = 'completed'
  AND o.created_at >= :cutoff
  AND c.city = 'Delhi'
""")


def get_plan(connection, cutoff):
    raw = connection.execute(
        EXPLAIN_QUERY, {"cutoff": cutoff}
    ).scalar_one()

    if isinstance(raw, str):
        raw = json.loads(raw)

    return raw[0]


def collect_node_types(node):
    result = [node.get("Node Type")]

    for child in node.get("Plans", []):
        result.extend(collect_node_types(child))

    return result


def benchmark_configuration(index_enabled, cutoff):
    label = "with_index" if index_enabled else "without_index"
    timings = []
    buffer_hits = []
    buffer_reads = []
    node_types = set()

    with benchmark_engine.connect() as connection:
        expected_count = connection.execute(
            QUERY, {"cutoff": cutoff}
        ).scalar_one()

        for iteration in range(13):
            plan_document = get_plan(connection, cutoff)
            plan = plan_document["Plan"]

            if iteration < 3:
                continue

            timings.append(plan_document["Execution Time"])
            buffer_hits.append(plan.get("Shared Hit Blocks", 0))
            buffer_reads.append(plan.get("Shared Read Blocks", 0))
            node_types.update(collect_node_types(plan))

    return {
        "configuration": label,
        "result_count": expected_count,
        "runs": len(timings),
        "median_execution_ms": round(statistics.median(timings), 3),
        "min_execution_ms": round(min(timings), 3),
        "max_execution_ms": round(max(timings), 3),
        "median_buffer_hits": statistics.median(buffer_hits),
        "median_buffer_reads": statistics.median(buffer_reads),
        "plan_node_types": sorted(node_types),
    }


def run_benchmark():
    validate_benchmark_target()
    cutoff = datetime.now() - timedelta(days=30)
    index_dropped = False

    with benchmark_engine.connect() as connection:
        database = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

        if database != BENCHMARK_DATABASE:
            raise RuntimeError(
                f"Refusing to benchmark database: {database}"
            )

        existing_definition = connection.execute(text("""
            SELECT indexdef
            FROM pg_indexes
            WHERE schemaname = 'public'
              AND indexname = :name
        """), {"name": INDEX_NAME}).scalar_one_or_none()

        expected_definition = (
            "CREATE INDEX idx_orders_status_created_at "
            "ON public.orders USING btree (status, created_at)"
        )

        if existing_definition != expected_definition:
            raise RuntimeError(
                "Expected test index is missing or has an unexpected definition. "
                "No changes made."
            )

    try:
        print("\n[1/2] Benchmarking WITHOUT candidate index...")

        with benchmark_engine.begin() as connection:
            connection.execute(text(
                f"DROP INDEX public.{INDEX_NAME}"
            ))
            index_dropped = True
            connection.execute(text("ANALYZE public.orders"))

        without_index = benchmark_configuration(False, cutoff)

        print("[2/2] Restoring index and benchmarking WITH index...")

        with benchmark_engine.begin() as connection:
            connection.execute(text(INDEX_DDL))
            index_dropped = False
            connection.execute(text("ANALYZE public.orders"))

        with_index = benchmark_configuration(True, cutoff)

        if without_index["result_count"] != with_index["result_count"]:
            raise RuntimeError(
                "Result mismatch between benchmark configurations."
            )

        before = without_index["median_execution_ms"]
        after = with_index["median_execution_ms"]

        improvement = (
            ((before - after) / before) * 100
            if before > 0 else 0
        )

        report = {
            "generated_at": datetime.now().isoformat(),
            "warmup_runs": 3,
            "measured_runs": 10,
            "cutoff": cutoff.isoformat(),
            "result_validation": "passed",
            "candidate_index": {
                "name": INDEX_NAME,
                "table": "orders",
                "method": "btree",
                "columns": ["status", "created_at"],
            },
            "without_index": without_index,
            "with_index": with_index,
            "median_time_reduction_percent": round(improvement, 2),
        }

        output = Path("benchmark-report.json")
        output.write_text(json.dumps(report, indent=2))

        print("\n===== QUERYSHERLOCK BENCHMARK =====")
        print(f"Without index: {before} ms")
        print(f"With index:    {after} ms")
        print(f"Median reduction: {improvement:.2f}%")
        print("Result validation: PASSED")
        print(f"Report saved: {output}")

        print("\nPlan without index:", without_index["plan_node_types"])
        print("Plan with index:   ", with_index["plan_node_types"])

    finally:
        if index_dropped:
            print("\nRestoring candidate index...")
            with benchmark_engine.begin() as connection:
                connection.execute(text(INDEX_DDL))
                connection.execute(text("ANALYZE public.orders"))
            print("Candidate index restored.")


if __name__ == "__main__":
    run_benchmark()

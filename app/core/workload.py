import os
from datetime import datetime, timedelta

from sqlalchemy import text


REFERENCE_TIMESTAMP = datetime.fromisoformat(
    os.getenv("QUERYSHERLOCK_REFERENCE_TIMESTAMP", "2026-12-20T23:59:59")
)

LOOKBACK_DAYS = int(
    os.getenv("QUERYSHERLOCK_LOOKBACK_DAYS", "30")
)

if LOOKBACK_DAYS <= 0:
    raise ValueError("QUERYSHERLOCK_LOOKBACK_DAYS must be positive.")

WORKLOAD_CUTOFF = REFERENCE_TIMESTAMP - timedelta(days=LOOKBACK_DAYS)

INVESTIGATION_QUERY = text("""
SELECT COUNT(*)
FROM public.orders o
JOIN public.customers c ON c.id = o.customer_id
WHERE o.status = 'completed'
  AND o.created_at >= :cutoff
  AND c.city = 'Delhi'
""")

EXPLAIN_QUERY = text("""
EXPLAIN (ANALYZE, BUFFERS, VERBOSE, FORMAT JSON)
SELECT COUNT(*)
FROM public.orders o
JOIN public.customers c ON c.id = o.customer_id
WHERE o.status = 'completed'
  AND o.created_at >= :cutoff
  AND c.city = 'Delhi'
""")

BENCHMARK_EXPLAIN_QUERY = text("""
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)
SELECT COUNT(*)
FROM public.orders o
JOIN public.customers c ON c.id = o.customer_id
WHERE o.status = 'completed'
  AND o.created_at >= :cutoff
  AND c.city = 'Delhi'
""")


def get_workload_cutoff() -> datetime:
    return WORKLOAD_CUTOFF

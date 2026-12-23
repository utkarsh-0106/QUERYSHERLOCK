import pytest

from app.investigator.index_advisor import (
    analyze_index_opportunities,
    extract_predicates,
    summarize_workload_evidence,
)

from app.investigator.workload_matcher import find_workload_evidence


def sample_metadata():
    return {
        "tables": [
            {"table_name": "orders", "estimated_rows": 200000},
            {"table_name": "customers", "estimated_rows": 10000},
        ],
        "indexes": [
            {
                "table_name": "orders",
                "index_definition": (
                    "CREATE INDEX idx_orders_status_created_at "
                    "ON public.orders USING btree (status, created_at)"
                ),
            }
        ],
        "columns": [
            {
                "table_name": "orders",
                "column_name": "status",
                "most_common_freqs": [0.50, 0.25, 0.25],
            },
            {
                "table_name": "orders",
                "column_name": "created_at",
                "most_common_freqs": None,
            },
            {
                "table_name": "customers",
                "column_name": "city",
                "most_common_freqs": [0.20] * 5,
            },
        ],
    }


def test_extracts_equality_and_range_predicates():
    predicates = extract_predicates(
        "((status = 'completed'::text) AND "
        "(created_at >= now() - interval '30 days'))"
    )

    assert predicates == [
        {"column": "status", "operator": "=", "type": "equality"},
        {"column": "created_at", "operator": ">=", "type": "range"},
    ]


def test_existing_composite_index_covers_candidate():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "filter": (
                "(status = 'completed' AND "
                "created_at >= now() - interval '30 days')"
            ),
        }]
    }

    findings = analyze_index_opportunities(plan, sample_metadata())

    assert len(findings) == 1
    assert findings[0]["candidate_columns"] == [
        "status", "created_at"
    ]
    assert findings[0]["status"] == "already_covered"


def test_low_selectivity_equality_is_flagged():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "customers",
            "filter": "(city = 'Delhi')",
        }]
    }

    findings = analyze_index_opportunities(plan, sample_metadata())

    assert len(findings) == 1
    assert findings[0]["status"] == "low_selectivity"


def test_ignores_columns_missing_from_metadata():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "filter": "(unknown_column = 10)",
        }]
    }

    assert analyze_index_opportunities(
        plan, sample_metadata()
    ) == []



def test_workload_priority_high():
    result = summarize_workload_evidence({
        "query_id": "query-123",
        "calls": 500,
        "total_exec_time": 1500,
        "mean_exec_time": 3,
    })

    assert result["assessment"] == "observed"
    assert result["calls"] == 500


def test_workload_priority_low():
    result = summarize_workload_evidence({
        "query_id": "query-456",
        "calls": 2,
        "total_exec_time": 10,
        "mean_exec_time": 5,
    })

    assert result["assessment"] == "observed"


def test_missing_workload_evidence_is_unknown():
    result = summarize_workload_evidence(None)

    assert result["available"] is False
    assert result["assessment"] == "unavailable"


def test_rejects_negative_workload_metrics():
    import pytest

    with pytest.raises(ValueError):
        summarize_workload_evidence({
            "calls": 10,
            "total_exec_time": -5,
            "mean_exec_time": 1,
        })



def test_workload_matcher_returns_exact_query_id():
    queries = [
        {"query_id": "101", "calls": 10, "total_exec_time": 500},
        {"query_id": "202", "calls": 20, "total_exec_time": 1500},
    ]

    result = find_workload_evidence(queries, "202")

    assert result["query_id"] == "202"
    assert result["calls"] == 20


def test_workload_matcher_does_not_match_partial_query_id():
    queries = [
        {"query_id": "1202", "calls": 10},
    ]

    assert find_workload_evidence(queries, "202") is None


def test_workload_matcher_returns_none_when_not_found():
    queries = [{"query_id": "101", "calls": 10}]

    assert find_workload_evidence(queries, "999") is None


def test_workload_matcher_rejects_duplicate_query_ids():
    import pytest

    queries = [
        {"query_id": "101", "calls": 10},
        {"query_id": "101", "calls": 20},
    ]

    with pytest.raises(ValueError):
        find_workload_evidence(queries, "101")


def test_predicate_extraction_skips_logical_keywords_and_duplicates():
    predicates = extract_predicates(
        "(status = 'pending' AND status = 'completed' "
        "OR created_at >= now() AND NOT id = 10)"
    )

    assert predicates == [
        {"column": "status", "operator": "=", "type": "equality"},
        {"column": "created_at", "operator": ">=", "type": "range"},
        {"column": "id", "operator": "=", "type": "equality"},
    ]


def test_rejects_non_btree_index_definition():
    from app.investigator.index_advisor import extract_index_columns

    assert extract_index_columns(
        "CREATE INDEX idx_orders_status ON public.orders USING hash (status)"
    ) == ()


def test_rejects_expression_index_columns():
    from app.investigator.index_advisor import extract_index_columns

    assert extract_index_columns(
        "CREATE INDEX idx_orders_lower_status "
        "ON public.orders USING btree (lower(status))"
    ) == ()


def test_zero_workload_calls_have_unknown_priority():
    result = summarize_workload_evidence({
        "query_id": "query-zero",
        "calls": 0,
        "total_exec_time": 0,
        "mean_exec_time": 0,
    })

    assert result["available"] is True
    assert result["assessment"] == "no_recorded_executions"
    assert result["reason"] == "No recorded executions."


def test_workload_priority_medium():
    result = summarize_workload_evidence({
        "query_id": "query-medium",
        "calls": 20,
        "total_exec_time": 250,
        "mean_exec_time": 12.5,
    })

    assert result["assessment"] == "observed"
    assert result["total_exec_time_ms"] == 250
    assert result["mean_exec_time_ms"] == 12.5


def test_ignores_non_sequential_scan_nodes():
    plan = {
        "nodes": [{
            "node_type": "Index Scan",
            "relation": "orders",
            "filter": "(status = 'pending')",
        }]
    }

    assert analyze_index_opportunities(plan, sample_metadata()) == []


def test_ignores_sequential_scans_without_filter():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "filter": None,
        }]
    }

    assert analyze_index_opportunities(plan, sample_metadata()) == []


def test_ignores_tables_missing_from_metadata():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "archive_orders",
            "filter": "(status = 'pending')",
        }]
    }

    assert analyze_index_opportunities(plan, sample_metadata()) == []


def test_explicit_millisecond_metrics_take_precedence():
    result = summarize_workload_evidence({
        "query_id": "query-unit-test",
        "calls": 20,
        "total_exec_time": 5000,
        "mean_exec_time": 250,
        "total_exec_time_ms": 250,
        "mean_exec_time_ms": 12.5,
    })

    assert result["assessment"] == "observed"
    assert result["total_exec_time_ms"] == 250
    assert result["mean_exec_time_ms"] == 12.5


def test_workload_summary_includes_statistics_context():
    context = {
        "stats_reset": "2026-12-20T08:51:35+00:00",
        "dealloc": 0,
        "track_io_timing": False,
    }
    result = summarize_workload_evidence(
        {
            "query_id": "query-context",
            "calls": 2,
            "total_exec_time_ms": 11.57,
            "mean_exec_time_ms": 5.785,
            "workload_class": "application_candidate",
        },
        statistics_context=context,
    )

    assert result["statistics_context"] == context
    assert result["workload_class"] == "application_candidate"
    assert result["assessment"] == "observed"
    assert "does not establish" in result["reason"]


def test_scan_work_includes_filtering_and_loop_evidence():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "filter": "(status = 'completed' AND created_at >= now())",
            "actual_rows": 4073,
            "actual_loops": 2,
            "rows_removed_by_filter": 95927,
            "actual_time_ms": 5.5,
            "shared_hit_blocks": 100,
            "shared_read_blocks": 10,
        }]
    }

    result = analyze_index_opportunities(plan, sample_metadata())

    scan_work = result[0]["evidence"]["scan_work"]
    assert scan_work["rows_returned_per_loop"] == 4073
    assert scan_work["rows_removed_by_filter_per_loop"] == 95927
    assert scan_work["actual_loops"] == 2
    assert scan_work["total_rows_returned"] == 8146
    assert scan_work["total_rows_removed"] == 191854
    assert scan_work["filtered_fraction"] == pytest.approx(0.95927)
    assert scan_work["actual_time_ms"] == 5.5
    assert scan_work["shared_hit_blocks"] == 100
    assert scan_work["shared_read_blocks"] == 10


def test_scan_work_does_not_change_existing_index_coverage():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "filter": "(status = 'completed' AND created_at >= now())",
            "actual_rows": 4073,
            "actual_loops": 2,
            "rows_removed_by_filter": 95927,
        }]
    }

    result = analyze_index_opportunities(plan, sample_metadata())

    assert result[0]["status"] == "already_covered"
    assert result[0]["evidence"]["scan_work"]["filtered_fraction"] == (
        pytest.approx(0.95927)
    )


def test_scan_work_is_unavailable_without_execution_metrics():
    metadata = sample_metadata()
    metadata["indexes"] = []

    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "filter": (
                "(status = 'completed' AND created_at >= now())"
            ),
        }]
    }

    result = analyze_index_opportunities(plan, metadata)

    assert result[0]["status"] == "needs_benchmark"
    assert result[0]["evidence"]["scan_work"] is None

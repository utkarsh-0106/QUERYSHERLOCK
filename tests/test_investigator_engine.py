import pytest

from app.investigator.engine import investigate_plan
from app.core.workload import WORKLOAD_CUTOFF


def sample_metadata():
    return {
        "tables": [
            {"table_name": "orders", "estimated_rows": 200000},
        ],
        "indexes": [],
        "columns": [
            {
                "table_name": "orders",
                "column_name": "created_at",
                "most_common_freqs": None,
            },
        ],
    }


def sample_plan(query_id="123"):
    return {
        "query_id": query_id,
        "nodes": [
            {
                "node_type": "Seq Scan",
                "relation": "orders",
                "filter": "(created_at >= now() - interval '30 days')",
            }
        ],
    }


def test_investigator_matches_exact_workload_evidence():
    workload_report = {
        "queries": [
            {
                "query_id": "123",
                "calls": 500,
                "total_exec_time": 1500,
                "mean_exec_time": 3,
            },
            {
                "query_id": "456",
                "calls": 2,
                "total_exec_time": 10,
                "mean_exec_time": 5,
            },
        ]
    }

    result = investigate_plan(
        sample_plan("123"),
        sample_metadata(),
        workload_report,
    )

    assert result["workload_match"] is True
    assert result["workload_evidence"]["query_id"] == "123"
    assert result["index_opportunities"][0]["workload"]["assessment"] == "observed"


def test_investigator_does_not_attach_unmatched_workload():
    workload_report = {
        "queries": [
            {
                "query_id": "456",
                "calls": 500,
                "total_exec_time": 1500,
                "mean_exec_time": 3,
            },
        ]
    }

    result = investigate_plan(
        sample_plan("123"),
        sample_metadata(),
        workload_report,
    )

    assert result["workload_match"] is False
    assert result["workload_evidence"] is None
    assert result["index_opportunities"][0]["workload"]["assessment"] == "unavailable"


def test_investigator_handles_missing_query_identifier():
    result = investigate_plan(
        sample_plan(None),
        sample_metadata(),
        {"queries": []},
    )

    assert result["workload_match"] is False
    assert result["workload_evidence"] is None


def test_investigator_rejects_duplicate_workload_ids():
    workload_report = {
        "queries": [
            {"query_id": "123", "calls": 1, "total_exec_time": 10},
            {"query_id": "123", "calls": 2, "total_exec_time": 20},
        ]
    }

    with pytest.raises(ValueError):
        investigate_plan(
            sample_plan("123"),
            sample_metadata(),
            workload_report,
        )



def test_investigator_includes_plan_diagnostics():
    plan = sample_plan()
    plan["nodes"][0].update({
        "depth": 0,
        "shared_hit_blocks": 120,
        "shared_read_blocks": 4,
        "temp_read_blocks": 0,
        "temp_written_blocks": 0,
    })

    result = investigate_plan(
        plan,
        sample_metadata(),
        {"queries": []},
    )

    diagnostics = result["plan_diagnostics"]

    assert len(diagnostics["scan_nodes"]) == 1
    assert diagnostics["scan_nodes"][0]["relation"] == "orders"
    assert diagnostics["observations"] == [
        "Sequential scan on orders."
    ]
    assert diagnostics["root_buffer_summary"]["shared_hit_blocks"] == 120
    assert diagnostics["root_buffer_summary"]["shared_read_blocks"] == 4


def test_investigator_generates_unified_cardinality_finding(monkeypatch):
    monkeypatch.setattr(
        "app.investigator.engine.analyze_index_opportunities",
        lambda *args, **kwargs: [],
    )

    plan = sample_plan()
    plan["nodes"][0].update({
        "depth": 0,
        "estimated_rows": 100,
        "actual_rows": 5000,
        "loops": 1,
    })

    result = investigate_plan(
        plan,
        sample_metadata(),
        {"queries": []},
    )

    assert len(result["findings"]) == 1

    finding = result["findings"][0]
    assert finding["id"] == "CARDINALITY_MISESTIMATION"
    assert finding["severity"] == "warning"
    assert finding["category"] == "cardinality"
    assert finding["evidence"]["error_ratio"] == 50.0


def test_investigator_returns_empty_findings_for_clean_plan(monkeypatch):
    monkeypatch.setattr(
        "app.investigator.engine.analyze_index_opportunities",
        lambda *args, **kwargs: [],
    )

    result = investigate_plan(
        sample_plan(),
        sample_metadata(),
        {"queries": []},
    )

    assert result["findings"] == []


def test_investigator_passes_statistics_context_to_workload_summary():
    context = {
        "stats_reset": "2026-12-20T08:51:35+00:00",
        "dealloc": 0,
        "track_io_timing": False,
    }
    workload_report = {
        "statistics_context": context,
        "queries": [{
            "query_id": "123",
            "calls": 2,
            "total_exec_time_ms": 11.57,
            "mean_exec_time_ms": 5.785,
            "workload_class": "application_candidate",
        }],
    }

    result = investigate_plan(
        sample_plan("123"),
        sample_metadata(),
        workload_report,
    )

    workload = result["index_opportunities"][0]["workload"]
    assert workload["statistics_context"] == context
    assert workload["workload_class"] == "application_candidate"



def sample_composite_index_metadata():
    metadata = sample_metadata()
    metadata["columns"].append({
        "table_name": "orders",
        "column_name": "status",
        "most_common_freqs": [0.05],
    })
    return metadata


def sample_composite_index_plan():
    plan = sample_plan()
    plan["nodes"][0]["filter"] = (
        "(status = 'completed' AND created_at >= now() - interval '30 days')"
    )
    return plan


def sample_benchmark_report():
    return {
        "generated_at": "2026-12-21T17:27:26",
        "cutoff": WORKLOAD_CUTOFF.isoformat(),
        "result_validation": "passed",
        "candidate_index": {
            "name": "idx_orders_status_created_at",
            "table": "orders",
            "method": "btree",
            "columns": ["status", "created_at"],
        },
        "without_index": {
            "runs": 10,
            "result_count": 1601,
            "median_execution_ms": 7.623,
        },
        "with_index": {
            "runs": 10,
            "result_count": 1601,
            "median_execution_ms": 3.183,
        },
    }


def test_investigator_attaches_matching_validated_benchmark():
    result = investigate_plan(
        sample_composite_index_plan(),
        sample_composite_index_metadata(),
        {"queries": []},
        benchmark_report=sample_benchmark_report(),
    )

    candidate = result["index_opportunities"][0]
    assert candidate["status"] == "benchmark_validated"
    assert candidate["benchmark"]["validated"] is True
    assert candidate["benchmark"]["median_time_reduction_percent"] == 58.24
    assert candidate["benchmark"]["result_count"] == 1601
    assert result["findings"][0]["id"] == "INDEX_BENCHMARK_VALIDATED"


def test_investigator_rejects_benchmark_for_different_index():
    report = sample_benchmark_report()
    report["candidate_index"]["columns"] = ["status"]

    result = investigate_plan(
        sample_composite_index_plan(),
        sample_composite_index_metadata(),
        {"queries": []},
        benchmark_report=report,
    )

    assert result["index_opportunities"][0]["status"] == "needs_benchmark"
    assert "benchmark" not in result["index_opportunities"][0]


def test_investigator_rejects_benchmark_with_result_mismatch():
    report = sample_benchmark_report()
    report["with_index"]["result_count"] = 1600

    result = investigate_plan(
        sample_composite_index_plan(),
        sample_composite_index_metadata(),
        {"queries": []},
        benchmark_report=report,
    )

    assert result["index_opportunities"][0]["status"] == "needs_benchmark"


def test_investigator_rejects_unvalidated_benchmark():
    report = sample_benchmark_report()
    report["result_validation"] = "failed"

    result = investigate_plan(
        sample_composite_index_plan(),
        sample_composite_index_metadata(),
        {"queries": []},
        benchmark_report=report,
    )

    assert result["index_opportunities"][0]["status"] == "needs_benchmark"


def test_investigator_reports_benchmark_for_index_used_in_live_plan(
    monkeypatch,
):
    monkeypatch.setattr(
        "app.investigator.engine.analyze_index_opportunities",
        lambda *args, **kwargs: [],
    )

    plan = {
        "query_id": "123",
        "nodes": [
            {
                "node_type": "Bitmap Index Scan",
                "index_name": "idx_orders_status_created_at",
                "depth": 2,
            },
        ],
    }

    result = investigate_plan(
        plan,
        sample_composite_index_metadata(),
        {"queries": []},
        benchmark_report=sample_benchmark_report(),
    )

    evidence = result["benchmark_evidence"]

    assert evidence["validated"] is True
    assert evidence["index"] == "idx_orders_status_created_at"
    assert evidence["median_time_reduction_percent"] == 58.24
    assert evidence["scope"].startswith("controlled benchmark")
    assert result["index_opportunities"] == []
    assert result["findings"][0]["id"] == "INDEX_BENCHMARK_VALIDATED"
    assert result["findings"][0]["evidence"] == evidence



def test_investigator_rejects_benchmark_with_different_cutoff():
    report = sample_benchmark_report()
    report["cutoff"] = "2026-11-22T20:07:22.237437"

    result = investigate_plan(
        sample_composite_index_plan(),
        sample_composite_index_metadata(),
        {"queries": []},
        benchmark_report=report,
    )

    assert result["index_opportunities"][0]["status"] == "needs_benchmark"
    assert "benchmark" not in result["index_opportunities"][0]
    assert result["benchmark_evidence"] is None


def test_investigator_rejects_benchmark_without_cutoff():
    report = sample_benchmark_report()
    report.pop("cutoff")

    result = investigate_plan(
        sample_composite_index_plan(),
        sample_composite_index_metadata(),
        {"queries": []},
        benchmark_report=report,
    )

    assert result["index_opportunities"][0]["status"] == "needs_benchmark"
    assert result["benchmark_evidence"] is None

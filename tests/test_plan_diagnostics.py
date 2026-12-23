import json

from app.investigator.plan_diagnostics import diagnose_plan


def test_diagnose_plan_identifies_scans_and_joins():
    parsed = {
        "nodes": [
            {
                "node_type": "Hash Join",
                "join_condition": "(o.customer_id = c.id)",
                "depth": 0,
            },
            {
                "node_type": "Seq Scan",
                "relation": "customers",
                "depth": 1,
            },
            {
                "node_type": "Bitmap Index Scan",
                "index_name": "idx_orders_status_created_at",
                "depth": 2,
            },
        ]
    }

    result = diagnose_plan(parsed)

    assert len(result["scan_nodes"]) == 2
    assert len(result["join_nodes"]) == 1
    assert result["join_nodes"][0]["join_condition"] == (
        "(o.customer_id = c.id)"
    )


def test_diagnose_plan_identifies_filtered_nodes():
    parsed = {
        "nodes": [
            {
                "node_type": "Seq Scan",
                "filter": "(city = 'Delhi')",
                "depth": 0,
            },
            {
                "node_type": "Index Scan",
                "index_condition": "(id = 10)",
                "depth": 1,
            },
            {
                "node_type": "Hash",
                "depth": 2,
            },
        ]
    }

    result = diagnose_plan(parsed)

    assert len(result["filtered_nodes"]) == 2


def test_diagnose_plan_preserves_per_node_buffer_activity():
    parsed = {
        "nodes": [
            {
                "node_type": "Hash Join",
                "depth": 0,
                "shared_hit_blocks": 100,
                "shared_read_blocks": 5,
                "temp_read_blocks": 0,
                "temp_written_blocks": 0,
            },
            {
                "node_type": "Seq Scan",
                "relation": "orders",
                "depth": 1,
                "shared_hit_blocks": 80,
                "shared_read_blocks": 5,
                "temp_read_blocks": 0,
                "temp_written_blocks": 0,
            },
        ]
    }

    result = diagnose_plan(parsed)

    assert len(result["buffer_activity"]) == 2
    assert result["root_buffer_summary"]["shared_hit_blocks"] == 100
    assert result["root_buffer_summary"]["shared_read_blocks"] == 5


def test_diagnose_plan_handles_empty_nodes():
    result = diagnose_plan({"nodes": []})

    assert result["scan_nodes"] == []
    assert result["join_nodes"] == []
    assert result["filtered_nodes"] == []
    assert result["buffer_activity"] == []
    assert result["observations"] == []
    assert result["root_buffer_summary"]["shared_hit_blocks"] == 0



def test_diagnose_plan_detects_cardinality_underestimation():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "estimated_rows": 100,
            "actual_rows": 5000,
            "actual_loops": 1,
        }]
    })

    error = result["cardinality_errors"][0]

    assert error["direction"] == "underestimated"
    assert error["error_ratio"] == 50
    assert error["significant"] is True


def test_diagnose_plan_detects_cardinality_overestimation():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "customers",
            "estimated_rows": 5000,
            "actual_rows": 100,
            "actual_loops": 1,
        }]
    })

    error = result["cardinality_errors"][0]

    assert error["direction"] == "overestimated"
    assert error["error_ratio"] == 50
    assert error["significant"] is True


def test_diagnose_plan_ignores_zero_estimates_and_missing_rows():
    result = diagnose_plan({
        "nodes": [
            {
                "node_type": "Seq Scan",
                "estimated_rows": 0,
                "actual_rows": 100,
            },
            {
                "node_type": "Hash",
                "estimated_rows": 100,
            },
        ]
    })

    assert result["cardinality_errors"] == []


def test_diagnose_plan_handles_zero_actual_rows():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Index Scan",
            "estimated_rows": 100,
            "actual_rows": 0,
            "actual_loops": 1,
        }]
    })

    error = result["cardinality_errors"][0]

    assert error["direction"] == "overestimated"
    assert error["error_ratio"] is None
    assert error["significant"] is True
    json.dumps(result, allow_nan=False)


def test_diagnose_plan_detects_external_sort_disk_spill():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Sort",
            "sort_method": "external merge",
            "sort_space_used_kb": 8192,
            "sort_space_type": "Disk",
            "depth": 0,
        }]
    })

    sort = result["sort_diagnostics"][0]
    assert sort["spilled_to_disk"] is True
    assert sort["sort_method"] == "external merge"
    assert sort["sort_space_used_kb"] == 8192


def test_diagnose_plan_does_not_flag_in_memory_sort():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Sort",
            "sort_method": "quicksort",
            "sort_space_used_kb": 256,
            "sort_space_type": "Memory",
            "depth": 0,
        }]
    })

    assert result["sort_diagnostics"][0]["spilled_to_disk"] is False


def test_diagnose_plan_detects_multiple_hash_batches():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Hash",
            "hash_buckets": 4096,
            "hash_batches": 8,
            "hash_peak_memory_kb": 1024,
            "depth": 1,
        }]
    })

    hash_info = result["hash_diagnostics"][0]
    assert hash_info["multiple_batches"] is True
    assert hash_info["hash_batches"] == 8
    assert hash_info["peak_memory_kb"] == 1024


def test_diagnose_plan_does_not_flag_single_hash_batch():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Hash",
            "hash_batches": 1,
            "depth": 1,
        }]
    })

    assert result["hash_diagnostics"][0]["multiple_batches"] is False


def test_diagnose_plan_detects_temporary_io():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Hash Join",
            "temp_read_blocks": 12,
            "temp_written_blocks": 24,
            "depth": 0,
        }]
    })

    assert result["temporary_io_nodes"] == [{
        "node_type": "Hash Join",
        "temp_read_blocks": 12,
        "temp_written_blocks": 24,
    }]


def test_diagnose_plan_handles_missing_sort_and_hash_nodes():
    result = diagnose_plan({
        "nodes": [{
            "node_type": "Seq Scan",
            "depth": 0,
        }]
    })

    assert result["sort_diagnostics"] == []
    assert result["hash_diagnostics"] == []
    assert result["temporary_io_nodes"] == []

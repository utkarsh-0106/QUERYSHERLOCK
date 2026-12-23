import pytest

from app.investigator.plan_parser import parse_plan


def test_parse_plan_extracts_execution_tree():
    explain = [{
        "Plan": {
            "Node Type": "Seq Scan",
            "Relation Name": "orders",
            "Plan Rows": 100,
            "Actual Rows": 80,
            "Actual Loops": 2,
            "Actual Total Time": 5.5,
        },
        "Planning Time": 0.4,
        "Execution Time": 6.0,
    }]

    result = parse_plan(explain)

    assert result["node_count"] == 1
    assert result["execution_time_ms"] == 6.0
    assert result["planning_time_ms"] == 0.4
    assert result["nodes"][0]["node_type"] == "Seq Scan"
    assert result["nodes"][0]["total_actual_rows"] == 160


def test_parse_plan_rejects_invalid_input():
    with pytest.raises(ValueError):
        parse_plan([])


def test_parse_plan_extracts_child_nodes():
    explain = [{
        "Plan": {
            "Node Type": "Hash Join",
            "Plans": [
                {"Node Type": "Seq Scan", "Relation Name": "orders"},
                {"Node Type": "Hash"},
            ],
        }
    }]

    result = parse_plan(explain)

    assert result["node_count"] == 3
    assert result["nodes"][1]["node_type"] == "Seq Scan"
    assert result["nodes"][2]["node_type"] == "Hash"


def test_parse_plan_extracts_query_identifier():
    explain = [{
        "Query Identifier": -4743683980343957412,
        "Plan": {"Node Type": "Seq Scan"},
    }]

    result = parse_plan(explain)

    assert result["query_id"] == "-4743683980343957412"


def test_parse_plan_handles_missing_query_identifier():
    explain = [{
        "Plan": {"Node Type": "Seq Scan"},
    }]

    result = parse_plan(explain)

    assert result["query_id"] is None



def test_parse_plan_extracts_index_and_join_details():
    explain = [{
        "Plan": {
            "Node Type": "Hash Join",
            "Join Type": "Inner",
            "Hash Cond": "(o.customer_id = c.id)",
            "Plans": [{
                "Node Type": "Bitmap Index Scan",
                "Index Name": "idx_orders_status_created_at",
                "Index Cond": "(status = 'completed')",
            }],
        },
    }]

    result = parse_plan(explain)

    assert result["nodes"][0]["join_type"] == "Inner"
    assert result["nodes"][0]["join_condition"] == (
        "(o.customer_id = c.id)"
    )
    assert result["nodes"][1]["index_name"] == (
        "idx_orders_status_created_at"
    )



def test_parse_plan_extracts_sort_and_hash_details():
    explain = [{
        "Plan": {
            "Node Type": "Sort",
            "Sort Method": "external merge",
            "Sort Space Used": 8192,
            "Sort Space Type": "Disk",
            "Plans": [{
                "Node Type": "Hash",
                "Hash Buckets": 4096,
                "Hash Batches": 4,
                "Peak Memory Usage": 512,
            }],
        },
    }]

    result = parse_plan(explain)
    sort_node, hash_node = result["nodes"]

    assert sort_node["sort_method"] == "external merge"
    assert sort_node["sort_space_used_kb"] == 8192
    assert sort_node["sort_space_type"] == "Disk"
    assert hash_node["hash_buckets"] == 4096
    assert hash_node["hash_batches"] == 4
    assert hash_node["hash_peak_memory_kb"] == 512

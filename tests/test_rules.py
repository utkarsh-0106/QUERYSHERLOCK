from app.investigator.rules import analyze_plan


def test_detects_high_filter_rejection():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "actual_rows": 4073,
            "rows_removed_by_filter": 95927,
            "actual_loops": 2,
            "filter": "status = 'completed'",
            "shared_hit_blocks": 1818,
            "shared_read_blocks": 0,
        }]
    }

    findings = analyze_plan(plan)

    assert len(findings) == 1
    assert findings[0]["relation"] == "orders"
    assert findings[0]["rule_id"] == "SEQ_SCAN_HIGH_FILTER_REJECTION"
    assert findings[0]["evidence"]["filter_rejection_ratio"] == 0.9593


def test_does_not_flag_lower_filter_rejection():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "customers",
            "actual_rows": 2000,
            "rows_removed_by_filter": 8000,
            "filter": "city = 'Delhi'",
        }]
    }

    assert analyze_plan(plan) == []


def test_ignores_scan_without_filter():
    plan = {
        "nodes": [{
            "node_type": "Seq Scan",
            "relation": "orders",
            "actual_rows": 100,
            "rows_removed_by_filter": 10000,
        }]
    }

    assert analyze_plan(plan) == []

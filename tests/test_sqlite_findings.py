from app.sqlite.findings import generate_sqlite_findings


def test_generates_table_scan_finding():
    result = generate_sqlite_findings({
        "plan": [{
            "node_id": 1,
            "parent_id": 0,
            "operation": "SCAN",
            "detail": "SCAN institutions",
        }]
    })

    assert len(result) == 1
    assert result[0]["id"] == "SQLITE_TABLE_SCAN"
    assert result[0]["severity"] == "info"
    assert result[0]["confidence"] == "high"


def test_generates_index_used_finding():
    result = generate_sqlite_findings({
        "plan": [{
            "node_id": 1,
            "parent_id": 0,
            "operation": "SEARCH",
            "detail": (
                "SEARCH institutions USING INDEX "
                "idx_institutions_state (state=?)"
            ),
        }]
    })

    assert result[0]["id"] == "SQLITE_INDEX_USED"


def test_generates_covering_index_finding():
    result = generate_sqlite_findings({
        "plan": [{
            "node_id": 1,
            "parent_id": 0,
            "operation": "SEARCH",
            "detail": (
                "SEARCH institutions USING COVERING INDEX "
                "idx_institutions_name (institution_name=?)"
            ),
        }]
    })

    assert result[0]["id"] == "SQLITE_COVERING_INDEX_USED"


def test_generates_temporary_btree_finding():
    result = generate_sqlite_findings({
        "plan": [{
            "node_id": 2,
            "parent_id": 0,
            "operation": "TEMP_SORT_OR_GROUP",
            "detail": "USE TEMP B-TREE FOR ORDER BY",
        }]
    })

    assert result[0]["id"] == "SQLITE_TEMP_B_TREE"
    assert result[0]["category"] == "sorting"


def test_multiple_findings_preserve_plan_evidence():
    result = generate_sqlite_findings({
        "plan": [
            {
                "node_id": 1,
                "parent_id": 0,
                "operation": "SEARCH",
                "detail": "SEARCH audit_logs USING INDEX idx_action",
            },
            {
                "node_id": 2,
                "parent_id": 0,
                "operation": "TEMP_SORT_OR_GROUP",
                "detail": "USE TEMP B-TREE FOR ORDER BY",
            },
        ]
    })

    assert len(result) == 2
    assert result[0]["id"] == "SQLITE_INDEX_USED"
    assert result[1]["id"] == "SQLITE_TEMP_B_TREE"

    assert result[0]["evidence"]["node_id"] == 1
    assert result[1]["evidence"]["node_id"] == 2


def test_empty_plan_returns_no_findings():
    assert generate_sqlite_findings({"plan": []}) == []


def test_missing_plan_returns_no_findings():
    assert generate_sqlite_findings({}) == []


def test_scan_is_not_automatically_a_warning():
    result = generate_sqlite_findings({
        "plan": [{
            "operation": "SCAN",
            "detail": "SCAN small_table",
        }]
    })

    assert result[0]["severity"] == "info"
    assert "not necessarily inefficient" in result[0]["explanation"]

import pytest

from app.sqlite.index_advisor import advise_sqlite_index


def sample_metadata(indexes=None):
    return {
        "tables": [{
            "name": "audit_logs",
            "columns": [
                {"name": "id"},
                {"name": "action"},
                {"name": "created_at"},
            ],
            "indexes": indexes or [],
        }]
    }


def sample_investigation():
    return {
        "plan": [
            {
                "operation": "SEARCH",
                "detail": "SEARCH audit_logs USING INDEX idx_action (action=?)",
                "node_id": 1,
                "parent_id": 0,
            },
            {
                "operation": "TEMP_SORT_OR_GROUP",
                "detail": "USE TEMP B-TREE FOR ORDER BY",
                "node_id": 2,
                "parent_id": 0,
            },
        ]
    }


def sample_query_shape():
    return {
        "table": "audit_logs",
        "equality_columns": ["action"],
        "order_by": [
            {"column": "created_at", "direction": "DESC"}
        ],
    }


def test_recommends_composite_index_for_temp_sort():
    result = advise_sqlite_index(
        sample_metadata(),
        sample_investigation(),
        sample_query_shape(),
    )

    assert len(result) == 1
    assert result[0]["id"] == "SQLITE_COMPOSITE_INDEX_CANDIDATE"
    assert result[0]["columns"] == ["action", "created_at"]
    assert result[0]["status"] == "requires_benchmark"
    assert "created_at" in result[0]["suggested_ddl"]


def test_does_not_recommend_when_no_temp_btree():
    investigation = {
        "plan": [{
            "operation": "SEARCH",
            "detail": "SEARCH audit_logs USING INDEX idx_action",
        }]
    }

    result = advise_sqlite_index(
        sample_metadata(),
        investigation,
        sample_query_shape(),
    )

    assert result == []


def test_does_not_recommend_duplicate_composite_index():
    metadata = sample_metadata([{
        "name": "idx_action_created",
        "columns": ["action", "created_at"],
        "unique": False,
        "partial": False,
    }])

    result = advise_sqlite_index(
        metadata,
        sample_investigation(),
        sample_query_shape(),
    )

    assert result == []


def test_does_not_treat_partial_index_as_full_coverage():
    metadata = sample_metadata([{
        "name": "idx_action_created_partial",
        "columns": ["action", "created_at"],
        "unique": False,
        "partial": True,
    }])

    result = advise_sqlite_index(
        metadata,
        sample_investigation(),
        sample_query_shape(),
    )

    assert len(result) == 1


def test_rejects_unknown_table():
    with pytest.raises(ValueError, match="Table not found"):
        advise_sqlite_index(
            sample_metadata(),
            sample_investigation(),
            {"table": "missing_table", "equality_columns": ["action"]},
        )


def test_rejects_unknown_column():
    with pytest.raises(ValueError, match="Unknown equality column"):
        advise_sqlite_index(
            sample_metadata(),
            sample_investigation(),
            {
                "table": "audit_logs",
                "equality_columns": ["secret_column"],
            },
        )


def test_rejects_invalid_sort_direction():
    with pytest.raises(ValueError, match="Unsupported sort direction"):
        advise_sqlite_index(
            sample_metadata(),
            sample_investigation(),
            {
                "table": "audit_logs",
                "equality_columns": ["action"],
                "order_by": [
                    {"column": "created_at", "direction": "SIDEWAYS"}
                ],
            },
        )


def test_does_not_recommend_without_table_plan_evidence():
    investigation = {
        "plan": [{
            "operation": "TEMP_SORT_OR_GROUP",
            "detail": "USE TEMP B-TREE FOR ORDER BY",
        }]
    }

    result = advise_sqlite_index(
        sample_metadata(),
        investigation,
        sample_query_shape(),
    )

    assert result == []

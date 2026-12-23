from app.investigator.findings import generate_findings


def test_generates_cardinality_finding():
    result = generate_findings(
        {
            "cardinality_errors": [{
                "node_type": "Hash Join",
                "error_ratio": 25.0,
                "significant": True,
            }]
        },
        [],
    )

    assert len(result) == 1
    assert result[0]["id"] == "CARDINALITY_MISESTIMATION"
    assert result[0]["severity"] == "warning"


def test_generates_sort_spill_finding():
    result = generate_findings(
        {
            "sort_diagnostics": [{
                "sort_method": "external merge",
                "spilled_to_disk": True,
            }]
        },
        [],
    )

    assert result[0]["id"] == "SORT_DISK_SPILL"


def test_generates_multiple_hash_batches_finding():
    result = generate_findings(
        {
            "hash_diagnostics": [{
                "hash_batches": 4,
                "multiple_batches": True,
            }]
        },
        [],
    )

    assert result[0]["id"] == "HASH_MULTIPLE_BATCHES"
    assert result[0]["severity"] == "info"


def test_generates_temporary_io_finding():
    result = generate_findings(
        {
            "temporary_io_nodes": [{
                "node_type": "Hash Join",
                "temp_read_blocks": 10,
                "temp_written_blocks": 20,
            }]
        },
        [],
    )

    assert result[0]["id"] == "TEMPORARY_IO"


def test_generates_index_candidate_finding():
    result = generate_findings(
        {},
        [{
            "table": "orders",
            "status": "needs_benchmark",
            "explanation": "Candidate requires benchmarking.",
        }],
    )

    assert result[0]["id"] == "INDEX_CANDIDATE"
    assert result[0]["severity"] == "info"


def test_ignores_already_covered_index():
    result = generate_findings(
        {},
        [{
            "table": "orders",
            "status": "already_covered",
        }],
    )

    assert result == []


def test_sorts_findings_by_severity():
    result = generate_findings(
        {
            "sort_diagnostics": [{
                "spilled_to_disk": True,
            }],
            "hash_diagnostics": [{
                "hash_batches": 4,
                "multiple_batches": True,
            }],
        },
        [],
    )

    assert [item["severity"] for item in result] == [
        "warning",
        "info",
    ]


def test_returns_empty_list_without_evidence():
    assert generate_findings({}, []) == []

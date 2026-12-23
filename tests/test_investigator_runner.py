import json

from app.investigator.runner import load_benchmark_report


def test_loads_existing_benchmark_report(tmp_path):
    report = {"result_validation": "passed"}
    report_path = tmp_path / "benchmark-report.json"
    report_path.write_text(json.dumps(report))

    assert load_benchmark_report(report_path) == report


def test_missing_benchmark_report_returns_none(tmp_path):
    assert load_benchmark_report(
        tmp_path / "missing-report.json"
    ) is None


def test_malformed_benchmark_report_returns_none(tmp_path):
    report_path = tmp_path / "benchmark-report.json"
    report_path.write_text("{invalid json")

    assert load_benchmark_report(report_path) is None


def test_non_object_benchmark_report_returns_none(tmp_path):
    report_path = tmp_path / "benchmark-report.json"
    report_path.write_text(json.dumps(["not", "an", "object"]))

    assert load_benchmark_report(report_path) is None

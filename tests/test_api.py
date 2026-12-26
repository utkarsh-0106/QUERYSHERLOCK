from fastapi.testclient import TestClient

from app.api.main import app, get_demo_data

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "QUERYSHERLOCK",
        "mode": "showcase",
    }


def test_demo_endpoint_returns_historical_benchmark():
    response = client.get("/api/demo")

    assert response.status_code == 200

    data = response.json()

    assert data["mode"] == "historical_demo"
    assert data["benchmark_status"] == "historical_only_stale_cutoff"
    assert data["benchmark_is_current"] is False
    assert "not a live investigation" in data["warning"]

    report = data["report"]

    assert report["result_validation"] == "passed"
    assert report["without_index"]["median_execution_ms"] == 7.27
    assert report["with_index"]["median_execution_ms"] == 3.305
    assert report["median_time_reduction_percent"] == 54.54
    assert (
        report["without_index"]["result_count"]
        == report["with_index"]["result_count"]
    )


def test_demo_report_is_loaded_from_project_root():
    data = get_demo_data()

    assert data["report"]["candidate_index"]["name"] == (
        "idx_orders_status_created_at"
    )


def test_dashboard_is_served():
    response = client.get("/")

    assert response.status_code == 200
    assert "QUERYSHERLOCK" in response.text
    assert "Benchmark comparison" in response.text
    assert "/api/demo" in response.text
    assert "/docs" in response.text

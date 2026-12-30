import json
import os
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.core.workload import WORKLOAD_CUTOFF
from app.api.sqlite_routes import router as sqlite_router


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_PATH = PROJECT_ROOT / "benchmark-report.json"

app = FastAPI(
    title="QUERYSHERLOCK API",
    description="Evidence-driven PostgreSQL performance investigation showcase.",
    version="1.0.0",
)

# Only the public GET endpoints are exposed cross-origin.
FRONTEND_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "FRONTEND_ORIGINS", "http://localhost:5173"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

# Arbitrary server-side SQLite paths are allowed only in local development.
# Public deployments must use secure database uploads and authenticated ownership.
ENABLE_SQLITE_PATH_API = (
    os.getenv("ENABLE_SQLITE_PATH_API", "true").strip().lower()
    in {"1", "true", "yes"}
)

# The router is available in every environment. Its path-based endpoints
# enforce ENABLE_SQLITE_PATH_API; secure upload-based endpoints remain available.
app.include_router(sqlite_router)


def get_demo_data() -> dict:
    with REPORT_PATH.open(encoding="utf-8") as file:
        report = json.load(file)

    report_cutoff = report.get("cutoff")
    current_cutoff = WORKLOAD_CUTOFF.isoformat()
    cutoff_matches = report_cutoff == current_cutoff

    return {
        "mode": "historical_demo",
        "benchmark_status": (
            "historical_cutoff_match"
            if cutoff_matches
            else "historical_only_stale_cutoff"
        ),
        "benchmark_is_current": cutoff_matches,
        "warning": (
            None
            if cutoff_matches
            else (
                "Historical controlled benchmark. Its workload cutoff differs "
                "from the current configuration. These measurements are not "
                "a live investigation or a current performance guarantee."
            )
        ),
        "current_workload_cutoff": current_cutoff,
        "report": report,
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "QUERYSHERLOCK",
        "mode": "showcase",
    }


@app.get("/api/demo")
def demo():
    return get_demo_data()


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return HTMLResponse(
        """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="description" content="QUERYSHERLOCK PostgreSQL performance investigation showcase">
<title>QUERYSHERLOCK | PostgreSQL Performance Intelligence</title>
<style>
:root {
    color-scheme: dark;
    --bg: #090e19;
    --panel: #111a2b;
    --border: #25334b;
    --text: #e8eef8;
    --muted: #93a4bd;
    --accent: #65b7ff;
    --green: #48d6a0;
    --orange: #ffbd69;
}
* { box-sizing: border-box; }
body {
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: Inter, -apple-system, BlinkMacSystemFont, sans-serif;
}
main { max-width: 1050px; margin: auto; padding: 48px 24px; }
header { margin-bottom: 36px; }
.eyebrow {
    color: var(--accent);
    font-size: 12px;
    letter-spacing: 2px;
    font-weight: 700;
}
h1 { font-size: clamp(32px, 6vw, 52px); margin: 12px 0; }
.subtitle { color: var(--muted); line-height: 1.7; max-width: 650px; }
.status {
    display: inline-block;
    border: 1px solid var(--border);
    border-radius: 30px;
    padding: 7px 12px;
    font-size: 12px;
    color: var(--green);
    margin-top: 12px;
}
.warning {
    display: none;
    background: #302414;
    border: 1px solid #72512b;
    color: #ffd49b;
    padding: 15px 18px;
    border-radius: 10px;
    margin: 24px 0;
    line-height: 1.6;
    font-size: 13px;
}
.grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
    margin: 24px 0;
}
.panel {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 22px;
    min-width: 0;
}
.metric-label {
    color: var(--muted);
    font-size: 13px;
}
.metric {
    font-size: 32px;
    font-weight: 750;
    margin: 12px 0 6px;
}
.green { color: var(--green); }
.blue { color: var(--accent); }
.details { line-height: 1.9; font-size: 13px; color: var(--muted); }
h2 { font-size: 18px; margin-top: 0; }
.bar-row { margin: 22px 0; }
.bar-label {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    font-size: 13px;
    margin-bottom: 9px;
}
.track {
    background: #25334b;
    height: 10px;
    border-radius: 10px;
    overflow: hidden;
}
.fill { height: 100%; border-radius: 10px; }
.before { background: #7590b5; width: 100%; }
.after { background: var(--green); }
footer {
    color: var(--muted);
    font-size: 12px;
    margin-top: 36px;
    line-height: 2;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
@media(max-width:700px) {
    .grid { grid-template-columns: 1fr; }
    main { padding: 32px 18px; }
}
</style>
</head>
<body>
<main>
<header>
    <div class="eyebrow">DATABASE PERFORMANCE INTELLIGENCE</div>
    <h1>QUERYSHERLOCK</h1>
    <p class="subtitle">
        An evidence-driven PostgreSQL performance investigation engine.
        Analyze workload signals, inspect execution plans, identify
        bottlenecks, and evaluate optimization opportunities.
    </p>
    <span class="status">● Showcase API operational</span>
</header>

<div id="warning" class="warning"></div>

<section class="grid">
    <div class="panel">
        <div class="metric-label">Execution without index</div>
        <div class="metric" id="before">—</div>
        <div class="details">Median execution time</div>
    </div>
    <div class="panel">
        <div class="metric-label">Execution with index</div>
        <div class="metric blue" id="after">—</div>
        <div class="details">Median execution time</div>
    </div>
    <div class="panel">
        <div class="metric-label">Median time reduction</div>
        <div class="metric green" id="reduction">—</div>
        <div class="details">Controlled benchmark comparison</div>
    </div>
</section>

<section class="panel">
    <h2>Benchmark comparison</h2>
    <div class="bar-row">
        <div class="bar-label">
            <span>Without candidate index</span>
            <strong id="before-label">—</strong>
        </div>
        <div class="track"><div class="fill before"></div></div>
    </div>
    <div class="bar-row">
        <div class="bar-label">
            <span>With candidate index</span>
            <strong id="after-label">—</strong>
        </div>
        <div class="track"><div class="fill after" id="after-bar"></div></div>
    </div>
</section>

<section class="panel" style="margin-top:16px">
    <h2>Benchmark metadata</h2>
    <div class="details" id="metadata">Loading benchmark evidence...</div>
</section>

<footer>
    QUERYSHERLOCK · PostgreSQL Performance Investigation Engine<br>
    <a href="/docs">API Documentation</a> ·
    <a href="/api/demo">Benchmark JSON</a> ·
    <a href="/health">Health Check</a>
</footer>
</main>

<script>
async function loadDashboard() {
    try {
        const response = await fetch("/api/demo");
        if (!response.ok) throw new Error("Could not load benchmark data.");

        const data = await response.json();
        const report = data.report;
        const before = report.without_index;
        const after = report.with_index;

        document.getElementById("before").textContent =
            before.median_execution_ms + " ms";
        document.getElementById("after").textContent =
            after.median_execution_ms + " ms";
        document.getElementById("reduction").textContent =
            report.median_time_reduction_percent + "%";

        document.getElementById("before-label").textContent =
            before.median_execution_ms + " ms";
        document.getElementById("after-label").textContent =
            after.median_execution_ms + " ms";

        document.getElementById("after-bar").style.width =
            Math.min(
                100,
                after.median_execution_ms /
                before.median_execution_ms * 100
            ) + "%";

        const warning = document.getElementById("warning");
        if (data.warning) {
            warning.textContent = data.warning;
            warning.style.display = "block";
        }

        document.getElementById("metadata").innerHTML = `
            <strong>Candidate index:</strong>
            ${report.candidate_index.name}<br>
            <strong>Index columns:</strong>
            ${report.candidate_index.columns.join(", ")}<br>
            <strong>Warmup runs:</strong> ${report.warmup_runs}<br>
            <strong>Measured runs:</strong> ${report.measured_runs}<br>
            <strong>Result validation:</strong>
            ${report.result_validation}<br>
            <strong>Matching result count:</strong>
            ${before.result_count === after.result_count
                ? before.result_count : "Mismatch"}<br>
            <strong>Report generated:</strong> ${report.generated_at}<br>
            <strong>Report cutoff:</strong> ${report.cutoff}<br>
            <strong>Current configured cutoff:</strong>
            ${data.current_workload_cutoff}
        `;
    } catch (error) {
        document.getElementById("metadata").textContent = error.message;
    }
}
loadDashboard();
</script>
</body>
</html>
"""
    )

# QUERYSHERLOCK
### Autonomous PostgreSQL Performance Investigation & Optimization Engine

**QUERYSHERLOCK** is an evidence-driven PostgreSQL performance investigation system that combines database workload analysis, execution-plan diagnostics, index evaluation, controlled benchmarking, and a locally running AI agent.

Instead of generating generic database optimization suggestions, QUERYSHERLOCK collects real PostgreSQL evidence, analyzes query execution behavior, validates index improvements through isolated benchmarks, and uses a local LLM to explain its findings.

<p align="center">

  **Python · PostgreSQL · FastAPI · SQLAlchemy · Ollama · Pytest · Docker**

</p>

---

## Key Features

- **Workload Intelligence:** Collects query statistics using `pg_stat_statements`, including execution time, call counts, block activity, temporary I/O, and WAL metrics.
- **Execution Plan Analysis:** Parses PostgreSQL `EXPLAIN ANALYZE` output to inspect scans, joins, cardinality estimates, buffer usage, sorting, and hash operations.
- **Evidence-Based Index Analysis:** Identifies potential index opportunities using predicates, existing index definitions, selectivity, and workload evidence.
- **AI-Powered Investigation:** Uses a locally hosted Ollama model with native tool calling to investigate database performance and explain findings.
- **Controlled Index Benchmarking:** Compares query performance with and without a candidate index in an isolated benchmark database.
- **Result Validation:** Checks that benchmark configurations return equivalent results before reporting performance improvements.
- **Read-Only Diagnostics:** Keeps the AI investigation path restricted to predefined diagnostic tools rather than allowing arbitrary SQL execution or automatic database modifications.
- **Automated Testing:** Includes regression tests covering workload collection, plan analysis, index recommendations, benchmark validation, and agent behavior.

## Architecture

```mermaid
flowchart TD
    A["PostgreSQL Database"] --> B["Workload Collector"]
    A --> C["Metadata Collector"]
    A --> D["Execution Plan Collector"]

    B --> E["Investigation Engine"]
    C --> E
    D --> E

    E --> F["Plan Diagnostics"]
    E --> G["Index Advisor"]
    E --> H["Findings Generator"]

    I["Ollama Local LLM"] <--> J["AI Agent"]
    J --> K["Bounded Tool Registry"]
    K --> B
    K --> C
    K --> E

    L["Isolated Benchmark Database"] --> M["Benchmark Runner"]
    M --> N["Result Validation"]
    N --> E

    E --> O["Evidence-Backed Findings"]
    J --> P["Natural Language Analysis"]
```

### System Components

| Component | Responsibility |
|---|---|
| Workload Collector | Retrieves query statistics from `pg_stat_statements`. |
| Metadata Collector | Inspects database tables, columns, and indexes. |
| Plan Parser | Parses PostgreSQL JSON execution plans. |
| Plan Diagnostics | Detects expensive scans, cardinality estimation errors, sort operations, and temporary I/O. |
| Index Advisor | Evaluates index opportunities using query predicates and existing index metadata. |
| Findings Engine | Converts diagnostic evidence into structured performance findings. |
| Benchmark Runner | Measures index performance in an isolated PostgreSQL database. |
| AI Agent | Uses bounded tool calling to investigate and explain database evidence. |

## Technology Stack

| Category | Technologies |
|---|---|
| Language | Python |
| Database | PostgreSQL 16 |
| Database Integration | SQLAlchemy, psycopg |
| Workload Monitoring | pg_stat_statements |
| AI / LLM | Ollama, Qwen3 8B |
| Backend Framework | FastAPI |
| Testing | Pytest |
| Infrastructure | Docker, Docker Compose |
| Configuration | Python dotenv |

## Benchmark: Composite Index Optimization

One of the project's experiments evaluated a composite B-tree index on:

```sql
CREATE INDEX idx_orders_status_created_at
ON orders (status, created_at);
```

The benchmark compared the same query workload in an isolated PostgreSQL environment, with and without the candidate index.

### Experimental Results

| Metric | Without Index | With Index |
|---|---:|---:|
| Median execution time | 7.270 ms | 3.305 ms |
| Measured runs | 10 | 10 |
| Result validation | Passed | Passed |

<p align="center">

  **54.54% median execution-time reduction**

</p>

The experiment used three warm-up runs and ten measured runs per configuration.

The resulting execution plan used a Bitmap Index Scan and Bitmap Heap Scan for the indexed orders filter.

**Important:** These are controlled benchmark results from an isolated database, not a guaranteed production performance improvement. QUERYSHERLOCK keeps experimental benchmark evidence separate from live query execution measurements.

### Sample Findings

The investigation engine can identify and explain:

- Sequential scans and their filtering behavior.
- Bitmap Heap Scans and Bitmap Index Scans.
- Hash Join operations and cardinality estimation differences.
- Shared buffer activity and temporary I/O.
- Existing index usage.
- Benchmark-validated index opportunities.

## AI Agent and Safety

QUERYSHERLOCK uses a local Ollama model to interpret collected database evidence.

The agent operates through a predefined tool registry:

- `get_workload_stats`
- `get_database_metadata`
- `get_database_health`
- `investigate_query`

### Safety Principles

1. No arbitrary SQL execution supplied by the LLM.
2. No automatic production index creation or deletion.
3. Read-only database investigation by default.
4. Bounded tool execution with a maximum of five tool calls.
5. Benchmark experiments run against an isolated database.
6. Recommendations must be supported by collected evidence.
7. Controlled benchmark results must never be presented as guaranteed production improvements.

## Project Structure

```text
QUERYSHERLOCK/
│
├── app/
│   ├── agent/
│   │   ├── ollama_client.py
│   │   ├── runner.py
│   │   └── tools.py
│   │
│   ├── api/
│   ├── benchmark/
│   │   └── runner.py
│   │
│   ├── collector/
│   │   ├── metadata.py
│   │   └── workload_collector.py
│   │
│   ├── core/
│   ├── db/
│   │   └── connection.py
│   │
│   └── investigator/
│       ├── engine.py
│       ├── findings.py
│       ├── index_advisor.py
│       ├── plan_diagnostics.py
│       ├── plan_parser.py
│       ├── rules.py
│       ├── runner.py
│       └── workload_matcher.py
│
├── tests/
├── baseline-after-index.json
├── baseline-before-index.json
├── baseline-plan.json
├── benchmark-report.json
├── compose.yaml
├── requirements.txt
├── .env.example
└── .gitignore
```

## Getting Started

### Prerequisites

- Python 3.12+
- PostgreSQL 16
- Docker and Docker Compose
- Ollama

### 1. Clone the Repository

```bash
git clone https://github.com/utkarsh-0106/QUERYSHERLOCK.git

cd QUERYSHERLOCK
```

### 2. Create a Virtual Environment

```bash
python3 -m venv .venv

source .venv/bin/activate

pip install -r requirements.txt
```

### 3. Configure Environment Variables

```bash
cp .env.example .env
```

Update `.env` with your local PostgreSQL credentials.

```env
POSTGRES_PASSWORD=your_local_password
POSTGRES_USER=qs_app
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5433
POSTGRES_DB=querysherlock
```

### 4. Start PostgreSQL

```bash
docker compose up -d
```

The Compose configuration starts PostgreSQL 16 with `pg_stat_statements` preloaded.

Ensure the extension is installed in your database:

```sql
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
```

**Database setup:** The Compose configuration starts the PostgreSQL service, but the sample investigation requires the `orders` and `customers` schema and representative data. The benchmark database must also be initialized separately. The repository includes benchmark evidence and execution-plan snapshots; it does not automatically seed the complete demonstration dataset.

### 5. Configure Ollama

Install Ollama and download the model:

```bash
ollama pull qwen3:8b
```

Ensure the Ollama service is running locally.

### 6. Run the AI Agent

```bash
python -m app.agent.runner
```

The agent starts in read-only diagnostic mode and accepts natural-language database performance questions.

Example:

```text
Investigate the current PostgreSQL database.
Explain the execution plan, identify performance findings,
and discuss validated benchmark evidence.
```

## Running Tests

Run the complete test suite:

```bash
python -m pytest -q
```

Compile-check the application:

```bash
python -m compileall -q app tests
```

**Current test status: 136 tests passed.**

## Engineering Principles

QUERYSHERLOCK is built around a few important principles:

- **Evidence over assumptions:** Recommendations should follow actual database observations.
- **Measurement discipline:** Live execution times, historical workload statistics, and controlled benchmark results are distinct measurements.
- **Reproducibility:** Benchmark comparisons validate query results and use repeated measurements.
- **Safety first:** Diagnostics are separated from database modifications.
- **Local-first AI:** The investigation agent runs using a locally hosted language model.

## Current Scope and Limitations

QUERYSHERLOCK is an evolving engineering project.

Current capabilities focus on PostgreSQL workload collection, query-plan diagnostics, evidence-backed index evaluation, controlled benchmarking, and local AI-assisted investigation.

It is not yet a production-grade autonomous database optimizer. Benchmark results are workload-dependent, and recommendations require human review before application to production systems.

## Future Improvements

- Interactive performance investigation dashboard.
- Historical query performance tracking.
- Query regression detection.
- More advanced index candidate evaluation.
- Improved AI response grounding and structured output validation.
- Support for additional PostgreSQL workload patterns.

## Author

**Utkarsh Maheshwari**

B.Tech Computer Science & Engineering

- GitHub: https://github.com/utkarsh-0106
- LinkedIn: https://www.linkedin.com/in/utkarsh-maheshwari-6b9978266/

---

<p align="center">

  **Built to make PostgreSQL performance investigations evidence-driven.**

</p>

---

## SQLite Investigation Engine

QUERYSHERLOCK also includes a separate SQLite investigation engine. It is independent of the PostgreSQL engine.

### Capabilities

- Read-only SQLite database connections.
- Table, column, index, and foreign-key metadata inspection.
- EXPLAIN QUERY PLAN analysis.
- Detection of table scans, index searches, and temporary B-tree operations.
- Evidence-based index recommendations.
- Candidate-index benchmarking on temporary database copies.
- Query timeouts and bounded result fetching.
- Result-equivalence validation before comparing timings.

### SQLite Safety

- The original database is opened in read-only mode.
- Investigation uses query-plan inspection rather than executing application queries.
- A SQLite authorizer blocks prohibited operations.
- Candidate indexes are created only on temporary benchmark copies.
- Benchmark reports do not expose application result rows or parameter values.

### Benchmark Methodology

1. Create baseline and candidate copies from the read-only source database.
2. Create the proposed index only on the candidate copy.
3. Compare query plans.
4. Run warmups and alternating benchmark repetitions.
5. Verify result equivalence outside timed measurements.
6. Compare median execution times and report the measured improvement.

Benchmark outcomes are classified as validated, promising, or inconclusive. Timings are environment-dependent and do not guarantee production performance or measure production write overhead.

### SQLite Public API

```python
from app.sqlite import (
    inspect_database,
    investigate_query,
    investigate_database,
    advise_sqlite_index,
    benchmark_sqlite_index,
)
```

### Run the SQLite Example

```bash
python examples_sqlite.py
```

The example expects an SQLite database containing an `audit_logs` table with `id`, `action`, and `created_at` columns.

### Tests

```bash
python -m pytest -q
python -m pytest -q tests/test_sqlite_*
```

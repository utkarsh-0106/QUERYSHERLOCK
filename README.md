# QUERYSHERLOCK
### Evidence-Driven PostgreSQL & SQLite Performance Investigation Platform

**QUERYSHERLOCK** is an evidence-driven database performance investigation and optimization platform supporting PostgreSQL and SQLite.

It combines workload analysis, execution-plan diagnostics, index recommendations, controlled benchmarking, and AI-assisted investigation to help developers understand database performance problems and evaluate potential optimizations.

Rather than generating generic optimization suggestions, QUERYSHERLOCK examines database evidence, identifies performance issues, evaluates candidate indexes, and validates improvements through controlled experiments.

<p align="center">

**PostgreSQL · SQLite · Python · FastAPI · React · TypeScript · Ollama · Docker · Pytest**

</p>

<p align="center">

[Live Application](https://querysherlock-frontend.onrender.com) · [Backend API](https://querysherlock.onrender.com) · [API Documentation](https://querysherlock.onrender.com/docs) · [GitHub Repository](https://github.com/utkarsh-0106/QUERYSHERLOCK)

</p>

---

## Key Features

### PostgreSQL Investigation Engine

- **Workload Intelligence:** Collects query statistics using `pg_stat_statements`, including execution time, call counts, block activity, temporary I/O, and WAL metrics.
- **Execution Plan Analysis:** Parses PostgreSQL `EXPLAIN ANALYZE` output to inspect scans, joins, cardinality estimates, buffer usage, sorting, and hash operations.
- **Evidence-Based Index Analysis:** Identifies potential index opportunities using query predicates, existing index definitions, selectivity, and workload evidence.
- **AI-Powered Investigation:** Uses a locally hosted Ollama model with bounded native tool calling to investigate database performance.
- **Controlled Index Benchmarking:** Compares query performance with and without candidate indexes in an isolated benchmark database.
- **Result Validation:** Checks benchmark result equivalence before reporting performance improvements.
- **Read-Only Diagnostics:** Restricts AI investigation to predefined diagnostic tools rather than allowing arbitrary SQL execution or automatic database modifications.

### SQLite Investigation Engine

- **Database File Upload:** Upload `.db`, `.sqlite`, and `.sqlite3` files through the web interface.
- **Database Validation:** Validates uploaded SQLite files and checks database connectivity.
- **Schema Explorer:** Inspects tables, columns, indexes, and foreign keys.
- **Execution Plan Analysis:** Uses `EXPLAIN QUERY PLAN` to identify table scans, index searches, and temporary B-tree operations.
- **Index Recommendations:** Evaluates candidate composite indexes using query predicates and ordering requirements.
- **Controlled Benchmarking:** Tests candidate indexes using isolated temporary database copies.
- **Result Equivalence:** Validates query result equivalence before comparing performance.
- **Read-Only Access:** Keeps the original SQLite database unchanged during investigation and benchmarking.

### Web Application

- React and TypeScript frontend.
- FastAPI backend.
- PostgreSQL and SQLite investigation interfaces.
- Database connection management.
- Schema exploration.
- Query investigation and index recommendations.
- Benchmark result visualization.
- REST API integration.

---

## Architecture

```mermaid
flowchart TD
    A["React + TypeScript Frontend"] --> B["FastAPI Backend"]

    B --> C["PostgreSQL Engine"]
    B --> D["SQLite Engine"]

    C --> E["Workload Collector"]
    C --> F["Metadata Collector"]
    C --> G["Execution Plan Analyzer"]

    E --> H["Investigation Engine"]
    F --> H
    G --> H

    H --> I["PostgreSQL Index Advisor"]
    H --> J["Findings Generator"]

    D --> K["SQLite Metadata Inspector"]
    D --> L["SQLite Query Plan Analyzer"]
    K --> M["SQLite Investigation Engine"]
    L --> M

    M --> N["SQLite Index Advisor"]

    I --> O["Benchmark Runner"]
    N --> P["SQLite Benchmark Runner"]

    O --> Q["Evidence-Based Results"]
    P --> Q

    R["Ollama Local LLM"] <--> S["AI Agent"]
    S <--> T["Bounded Tool Registry"]
    T --> H

    Q --> U["Investigation Reports"]
    S --> U
    U --> A
```

### System Components

| Component | Responsibility |
|---|---|
| Workload Collector | Retrieves PostgreSQL query statistics from `pg_stat_statements`. |
| Metadata Collector | Inspects database tables, columns, and indexes. |
| PostgreSQL Plan Parser | Parses PostgreSQL JSON execution plans. |
| Plan Diagnostics | Identifies expensive scans, estimation errors, sorting, and temporary I/O. |
| PostgreSQL Index Advisor | Evaluates index opportunities using query predicates and metadata. |
| SQLite Inspector | Examines SQLite schemas, indexes, and foreign keys. |
| SQLite Investigator | Analyzes SQLite execution plans and identifies performance findings. |
| SQLite Index Advisor | Evaluates potential SQLite index improvements. |
| Benchmark Runners | Measure candidate index performance in isolated database copies or environments. |
| Findings Engine | Converts diagnostic evidence into structured findings. |
| AI Agent | Uses bounded tool calling to investigate and explain database evidence. |
| FastAPI Backend | Exposes investigation, database, and benchmarking APIs. |
| React Frontend | Provides the interactive database analysis interface. |

---

## Technology Stack

| Category | Technologies |
|---|---|
| Languages | Python, TypeScript, JavaScript, SQL |
| Backend | FastAPI |
| Frontend | React, Vite |
| Database Engines | PostgreSQL 16, SQLite |
| Database Integration | SQLAlchemy, psycopg |
| Workload Monitoring | pg_stat_statements |
| AI / LLM | Ollama, Qwen3 8B |
| Data Analysis | SQLite EXPLAIN QUERY PLAN, PostgreSQL EXPLAIN |
| Testing | Pytest, ESLint, TypeScript |
| Infrastructure | Docker, Docker Compose |
| Deployment | Render |
| Configuration | Python dotenv |

---

## PostgreSQL Benchmark: Composite Index Optimization

One of the project's experiments evaluated a composite B-tree index:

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

**Important:** These are controlled historical benchmark results from an isolated database, not a guaranteed production performance improvement. QUERYSHERLOCK distinguishes historical benchmark evidence from live database measurements.

---

## SQLite Investigation and Benchmarking

The SQLite engine provides a separate investigation workflow without depending on the PostgreSQL engine.

### Investigation Workflow

```mermaid
flowchart TD
    A["Select SQLite Database File"] --> B["Upload Database"]
    B --> C["Validate SQLite File"]
    C --> D["Register Connection"]
    D --> E["Inspect Database Schema"]
    E --> F["Submit SQL Query"]
    F --> G["Analyze EXPLAIN QUERY PLAN"]
    G --> H["Generate Findings"]
    H --> I["Recommend Candidate Index"]
    I --> J["Create Temporary Benchmark Copies"]
    J --> K["Compare Query Plans and Timings"]
    K --> L["Validate Result Equivalence"]
    L --> M["Generate Benchmark Report"]
```

### Example SQLite Query

```sql
SELECT *
FROM orders
WHERE status = 'completed'
ORDER BY created_at DESC;
```

QUERYSHERLOCK can examine the execution plan, identify scan and sorting behavior, and evaluate whether a composite index could improve the query.

### SQLite Benchmark Methodology

1. Create baseline and candidate copies from the read-only source database.
2. Create the proposed index only on the candidate copy.
3. Compare query execution plans.
4. Run warm-ups and repeated benchmark measurements.
5. Verify result equivalence outside timed measurements.
6. Compare median execution times.
7. Classify the outcome as validated, promising, or inconclusive.

Benchmark timings are environment-dependent and do not guarantee production performance or measure production write overhead.

### SQLite Safety

- The original database is opened in read-only mode.
- A SQLite authorizer blocks prohibited operations.
- Investigation uses query-plan inspection.
- Candidate indexes are created only on temporary benchmark copies.
- Query execution and result fetching are bounded.
- Benchmark reports do not expose application result rows or parameter values.

---

## AI Agent and Safety

QUERYSHERLOCK uses a locally hosted Ollama model to interpret collected PostgreSQL database evidence.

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
5. Benchmark experiments run against isolated environments.
6. Recommendations must be supported by collected evidence.
7. Controlled benchmark results must never be presented as guaranteed production improvements.

---

## Live Deployment

QUERYSHERLOCK is deployed using Render.

| Service | URL |
|---|---|
| Frontend | https://querysherlock-frontend.onrender.com |
| Backend | https://querysherlock.onrender.com |
| API Documentation | https://querysherlock.onrender.com/docs |
| Health Check | https://querysherlock.onrender.com/health |

### SQLite Upload Workflow

The deployed SQLite interface supports:

1. Selecting a local SQLite database file.
2. Uploading and validating the file.
3. Registering the uploaded database.
4. Exploring the database schema.
5. Investigating SQL queries.
6. Generating index recommendations.
7. Running controlled benchmarks.

**Deployment limitations:**

- The current public demo does not implement user authentication or per-user database isolation.
- Uploads are limited to 50 MB.
- Uploaded databases use temporary server storage.
- Render instance restarts and redeployments may clear uploaded files and active connections.
- Do not upload confidential, sensitive, or production databases to the current public demo.

These limitations must be addressed before offering QUERYSHERLOCK as a multi-user production service.

---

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
│   │   ├── main.py
│   │   └── sqlite_routes.py
│   │
│   ├── benchmark/
│   │   └── runner.py
│   │
│   ├── collector/
│   │   ├── metadata.py
│   │   └── workload_collector.py
│   │
│   ├── core/
│   │
│   ├── db/
│   │   └── connection.py
│   │
│   ├── investigator/
│   │   ├── engine.py
│   │   ├── findings.py
│   │   ├── index_advisor.py
│   │   ├── plan_diagnostics.py
│   │   ├── plan_parser.py
│   │   ├── rules.py
│   │   ├── runner.py
│   │   └── workload_matcher.py
│   │
│   └── sqlite/
│       ├── metadata.py
│       ├── investigate.py
│       ├── findings.py
│       ├── index_advisor.py
│       ├── runner.py
│       └── benchmark.py
│
├── frontend/
│   └── src/
│       ├── SQLiteAnalyzer.tsx
│       ├── SQLiteInvestigation.tsx
│       └── lib/
│
├── tests/
├── examples_sqlite.py
├── compose.yaml
├── requirements.txt
├── render.yaml
├── .env.example
└── .gitignore
```

*The structure above highlights the main components; individual supporting files and test modules are omitted for readability.*

---

## Getting Started

### Prerequisites

- Python 3.12+
- PostgreSQL 16
- Docker and Docker Compose
- Ollama
- Node.js and npm

### 1. Clone the Repository

```bash
git clone https://github.com/utkarsh-0106/QUERYSHERLOCK.git

cd QUERYSHERLOCK
```

### 2. Create a Python Virtual Environment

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

Ensure the extension is installed:

```sql
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
```

**Database setup:** The Compose configuration starts PostgreSQL, but the sample investigation requires the `orders` and `customers` schema and representative data. The benchmark database must also be initialized separately. The repository includes benchmark evidence and execution-plan snapshots; it does not automatically seed the complete demonstration dataset.

### 5. Configure Ollama

Download the model:

```bash
ollama pull qwen3:8b
```

Ensure the Ollama service is running locally.

### 6. Start the Backend

```bash
.venv/bin/uvicorn app.api.main:app --reload
```

Backend:

```text
http://127.0.0.1:8000
```

API documentation:

```text
http://127.0.0.1:8000/docs
```

### 7. Start the Frontend

Open another terminal:

```bash
cd frontend

npm install

npm run dev
```

Open the local Vite development URL displayed in your terminal.

### 8. Run the AI Agent

From the project root:

```bash
.venv/bin/python -m app.agent.runner
```

The agent starts in diagnostic mode and accepts natural-language database performance questions.

Example:

```text
Investigate the current PostgreSQL database.
Explain the execution plan, identify performance findings,
and discuss validated benchmark evidence.
```

### 9. Run the SQLite Example

```bash
.venv/bin/python examples_sqlite.py
```

The example expects an SQLite database containing an `audit_logs` table with `id`, `action`, and `created_at` columns.

---

## Running Tests

Run the complete test suite:

```bash
.venv/bin/python -m pytest -q
```

Compile-check the application:

```bash
.venv/bin/python -m compileall -q app tests
```

Run SQLite-specific tests:

```bash
.venv/bin/python -m pytest -q tests/test_sqlite_*
```

### Current Verification Status

| Validation | Result |
|---|---|
| Backend automated tests | 209 passed |
| Frontend ESLint | Passed |
| Frontend TypeScript compilation | Passed |
| Frontend production build | Passed |
| SQLite upload workflow | Passed |
| SQLite registration and listing | Passed |
| SQLite disconnection | Passed |

These results reflect the latest verified development and deployment checks. They are not a guarantee that every possible environment or workload has been tested.

---

## Engineering Principles

QUERYSHERLOCK is built around several engineering principles:

- **Evidence over assumptions:** Recommendations should follow actual database observations.
- **Measurement discipline:** Live execution times, historical workload statistics, and controlled benchmark results are distinct measurements.
- **Reproducibility:** Benchmark comparisons validate query results and use repeated measurements.
- **Safety first:** Diagnostics are separated from database modifications.
- **Local-first AI:** The investigation agent runs using a locally hosted language model.
- **Separation of concerns:** PostgreSQL and SQLite have independent investigation and benchmarking workflows.

---

## Current Scope and Limitations

QUERYSHERLOCK is an evolving engineering project.

Current capabilities focus on:

- PostgreSQL workload collection.
- PostgreSQL query-plan diagnostics.
- Evidence-backed PostgreSQL index evaluation.
- SQLite database uploads and schema inspection.
- SQLite query-plan analysis.
- SQLite index recommendations.
- Controlled benchmarking.
- Local AI-assisted PostgreSQL investigation.
- Web-based database analysis.

It is not yet a production-grade autonomous database optimizer or a secure multi-tenant SaaS platform.

Benchmark results are workload-dependent, recommendations require human review, and the public demo currently lacks authentication and per-user database isolation.

---

## Future Improvements

- User authentication and per-user database isolation.
- Automatic cleanup and expiration of uploaded databases.
- Improved upload lifecycle and connection management.
- Historical query performance tracking.
- Query regression detection.
- More advanced index candidate evaluation.
- Improved AI response grounding and structured output validation.
- Interactive execution-plan visualization.
- Expanded benchmark analysis and reporting.
- Additional database engine support.
- Production-grade deployment and observability.

---

## Author

**Utkarsh Maheshwari**

B.Tech Computer Science & Engineering

- GitHub: https://github.com/utkarsh-0106
- LinkedIn: https://www.linkedin.com/in/utkarsh-maheshwari-6b9978266/

---

<p align="center">

**Built to make database performance investigations evidence-driven.**

</p>

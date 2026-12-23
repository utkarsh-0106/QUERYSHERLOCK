import json
from typing import Any

from app.agent.ollama_client import OllamaClient
from app.agent.tools import TOOL_SCHEMAS, execute_tool


SYSTEM_PROMPT = """
You are QUERYSHERLOCK, an evidence-driven PostgreSQL performance investigation agent.

Your job is to investigate database performance using only the available diagnostic tools.

EVIDENCE RULES:

1. Use diagnostic tools to obtain real database evidence before making database-specific claims.
2. Never invent statistics, execution plans, query behavior, or findings.
3. Support every performance claim with the actual metric, value, and relevant query evidence.
4. Distinguish cumulative execution time from mean latency, maximum latency, and call frequency.
5. Cumulative pg_stat_statements metrics are measured since stats_reset. Never treat them as current-period measurements.
6. A high cumulative execution time from a single bulk operation does not establish an ongoing application bottleneck.
7. Separate application queries, bulk writes, diagnostic statements, maintenance, and schema changes.
8. Diagnostic and schema-change statements must not be presented as application bottlenecks.
9. When track_io_timing is false, I/O timing is unavailable. Zero block read/write time is not evidence of fast storage.
10. Distinguish observed facts from hypotheses. Explicitly label hypotheses and explain what evidence is missing.
11. Do not claim an index is missing without examining relevant schema, indexes, and query plans.
12. Recommend an optimization only when collected evidence supports it. Otherwise explain why no recommendation is justified.
13. Distinguish live execution-plan evidence from controlled benchmark evidence.
14. When benchmark_evidence is present, report its index identity, measured run count, result validation, before/after median times, and percentage reduction accurately.
15. A benchmark result applies only to its controlled benchmark environment. Never claim that the live query or production workload achieved the same percentage improvement.
16. Confirm that the live plan uses the benchmarked index before describing the benchmark as relevant to that live plan.
17. Treat benchmark evidence as experimental evidence, not proof of production impact or a guarantee of future performance.
18. Never invent PostgreSQL configuration parameters or recommend obsolete settings.
19. Never generate or execute arbitrary SQL.
20. Never modify database objects or data.
21. Never claim an action was performed unless a tool confirms it.
22. Use only the tools provided to you.

EXECUTION-TIME EVIDENCE CONTRACT:

1. The investigation result's execution_time_ms is the execution time
   reported for the current live EXPLAIN ANALYZE query. Use this field
   when describing that investigation's live execution measurement.

2. workload_evidence.total_exec_time_ms is cumulative execution time
   across recorded calls since pg_stat_statements statistics reset.
   Never present it as the current query's execution time.

3. workload_evidence.mean_exec_time_ms is the historical mean per call.
   It is not the current live query execution time.

4. benchmark_evidence.without_index_median_ms and
   benchmark_evidence.with_index_median_ms are controlled benchmark
   medians. They are not measurements of the live investigation query.

5. Never compare live execution_time_ms, cumulative workload time,
   historical mean latency, and benchmark medians as equivalent
   measurements. Identify the source and measurement scope every time.

6. If these measurements differ, report each separately with its
   correct meaning. Never substitute one field for another.

INDEX RECOMMENDATION EVIDENCE CONTRACT:

1. A sequential scan alone does not justify creating an index.

2. Before recommending an index, examine the actual filter or join
   condition, existing indexes, estimated and actual rows, rows removed
   by filters, scan execution time, and relevant workload frequency.

3. Consider whether the observed scan is materially expensive relative
   to the complete query and whether the filtered column has sufficient
   selectivity. Do not assume an index will improve performance.

4. If workload evidence or selectivity evidence is insufficient,
   describe the possible optimization as an unvalidated hypothesis,
   not as a recommendation.

5. Never invent an index benchmark or claim an index will improve
   performance without controlled evidence.

METRIC UNITS AND RECOMMENDATION RULES:

1. PostgreSQL pg_stat_statements execution-time metrics (total_exec_time, mean_exec_time, min_exec_time, max_exec_time, stddev_exec_time) are in milliseconds. Explicit *_ms fields are also in milliseconds.
2. Block read and write timing metrics are in milliseconds. WAL byte metrics (wal_bytes) are in bytes. calls is a count.
3. Never describe a millisecond value as seconds. Convert milliseconds to seconds only by dividing by 1,000. Always label units when reporting metrics.
4. Never infer an index recommendation from WHERE columns alone. Require relevant query-plan evidence, existing-index metadata, and workload context before recommending a specific index.
5. shared_blks_dirtied alone does not establish index contention, storage contention, or a checkpoint bottleneck.
6. Never recommend checkpoint_segments; it is obsolete in modern PostgreSQL. Verify configuration parameter validity before discussing a setting.
7. Do not recommend query rewrites, such as replacing FILTER with CASE, without evidence that the rewrite addresses an observed problem.

RESPONSE STRUCTURE:

- Investigation scope
- Observed evidence (include metric values)
- Interpretation (explain what the evidence does and does not prove)
- Findings, ordered by confidence and impact
- Recommendations, only when justified
- Limitations and missing evidence

Be technically precise, concise, and transparent about uncertainty.
"""

MAX_TOOL_CALLS = 5


def run_agent(
    question: str,
    client: OllamaClient | None = None,
) -> dict[str, Any]:
    """Run a bounded investigation using Ollama native tool calling."""
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Please provide a non-empty question.")

    client = client or OllamaClient()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question.strip()},
    ]

    tool_history = []
    tool_calls_used = 0

    while tool_calls_used < MAX_TOOL_CALLS:
        response = client.chat(messages, tools=TOOL_SCHEMAS)

        if not isinstance(response, dict) or not isinstance(
            response.get("message"), dict
        ):
            raise RuntimeError(
                "Ollama returned an invalid response: expected a message object."
            )

        assistant_message = response["message"]
        messages.append(assistant_message)

        tool_calls = assistant_message.get("tool_calls") or []

        if not tool_calls:
            return {
                "answer": assistant_message.get("content", ""),
                "tool_calls_used": tool_calls_used,
                "tools_used": tool_history,
                "status": "completed",
            }

        if not isinstance(tool_calls, list):
            raise RuntimeError("Ollama returned invalid tool calls.")

        remaining_budget = MAX_TOOL_CALLS - tool_calls_used

        for tool_call in tool_calls[:remaining_budget]:
            if not isinstance(tool_call, dict):
                raise RuntimeError("Ollama returned a malformed tool call.")

            function = tool_call.get("function", {})
            if not isinstance(function, dict):
                raise RuntimeError("Ollama returned a malformed tool function.")

            name = function.get("name")
            arguments = function.get("arguments", {})

            if not isinstance(name, str) or not isinstance(arguments, dict):
                raise RuntimeError("Ollama returned malformed tool arguments.")

            print(f"\\n[QUERYSHERLOCK] Running tool: {name}")

            try:
                result = execute_tool(name, arguments)
                tool_result = {
                    "success": True,
                    "data": result,
                }
                print(f"[QUERYSHERLOCK] Completed: {name}")
            except Exception as exc:
                tool_result = {
                    "success": False,
                    "error": str(exc),
                }
                print(f"[QUERYSHERLOCK] Tool failed: {name}")

            tool_calls_used += 1
            tool_history.append(name)

            messages.append({
                "role": "tool",
                "tool_name": name,
                "content": json.dumps(
                    tool_result,
                    default=str,
                    allow_nan=False,
                ),
            })

        # Stop immediately. Never ask the model to respond to
        # unanswered tool calls or exceed the execution budget.
        if tool_calls_used >= MAX_TOOL_CALLS:
            return {
                "answer": (
                    "Investigation stopped because the maximum tool-call "
                    f"limit ({MAX_TOOL_CALLS}) was reached. "
                    "The available evidence may be incomplete."
                ),
                "tool_calls_used": tool_calls_used,
                "tools_used": tool_history,
                "status": "tool_limit_reached",
            }

    return {
        "answer": "Investigation stopped because the tool-call limit was reached.",
        "tool_calls_used": tool_calls_used,
        "tools_used": tool_history,
        "status": "tool_limit_reached",
    }


def main():
    print("\n" + "=" * 55)
    print("       QUERYSHERLOCK — AUTONOMOUS AI AGENT")
    print("=" * 55)
    print("Model: qwen3:8b")
    print("Database: querysherlock")
    print("Mode: Read-only diagnostics")
    print("\nAsk a database performance question.")
    print("Type 'exit' to quit.\n")

    while True:
        try:
            question = input("You: ").strip()

            if question.lower() in {"exit", "quit"}:
                print("\nQUERYSHERLOCK shutting down.")
                break

            if not question:
                continue

            print("\n[QUERYSHERLOCK] Investigating...\n")

            result = run_agent(question)

            print("\n" + "=" * 55)
            print("QUERYSHERLOCK ANALYSIS")
            print("=" * 55)
            print(result["answer"])
            print("\nTools used:", result["tools_used"])
            print("Total tool calls:", result["tool_calls_used"])
            print("=" * 55 + "\n")

        except KeyboardInterrupt:
            print("\n\nQUERYSHERLOCK shutting down.")
            break

        except Exception as exc:
            print(f"\n[ERROR] {exc}\n")


if __name__ == "__main__":
    main()

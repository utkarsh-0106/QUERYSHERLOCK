from typing import Any


def generate_findings(
    diagnostics: dict[str, Any],
    index_opportunities: list[dict[str, Any]],
    benchmark_evidence: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Generate prioritized, evidence-backed investigation findings."""

    findings = []

    def add_finding(
        finding_id: str,
        severity: str,
        category: str,
        evidence: dict[str, Any],
        explanation: str,
        recommendation: str,
    ) -> None:
        findings.append({
            "id": finding_id,
            "severity": severity,
            "category": category,
            "evidence": evidence,
            "explanation": explanation,
            "recommendation": recommendation,
        })

    for item in diagnostics.get("cardinality_errors", []):
        if item.get("significant"):
            add_finding(
                "CARDINALITY_MISESTIMATION",
                "warning",
                "cardinality",
                item,
                (
                    f"{item['node_type']} has a "
                    f"{item['error_ratio']}x row-estimation error."
                ),
                (
                    "Inspect table statistics, predicate selectivity "
                    "and correlated columns. Consider ANALYZE "
                    "in a controlled environment."
                ),
            )

    for item in diagnostics.get("sort_diagnostics", []):
        if item.get("spilled_to_disk"):
            add_finding(
                "SORT_DISK_SPILL",
                "warning",
                "sort",
                item,
                "The sort operation used disk rather than memory.",
                (
                    "Investigate sort volume and memory settings. "
                    "Benchmark any configuration changes."
                ),
            )

    for item in diagnostics.get("hash_diagnostics", []):
        if item.get("multiple_batches"):
            add_finding(
                "HASH_MULTIPLE_BATCHES",
                "info",
                "hash",
                item,
                (
                    f"The hash operation used "
                    f"{item['hash_batches']} batches."
                ),
                (
                    "Inspect hash memory usage and temporary I/O "
                    "before considering work_mem changes."
                ),
            )

    for item in diagnostics.get("temporary_io_nodes", []):
        add_finding(
            "TEMPORARY_IO",
            "warning",
            "temporary_io",
            item,
            "The execution plan reports temporary block activity.",
            (
                "Identify the operation responsible for temporary I/O "
                "and investigate its memory requirements."
            ),
        )

    for item in index_opportunities:
        status = item.get("status")

        if status == "benchmark_validated":
            benchmark = item["benchmark"]
            add_finding(
                "INDEX_BENCHMARK_VALIDATED",
                "info",
                "index",
                item,
                (
                    "The matching B-tree candidate improved median execution "
                    f"time by {benchmark['median_time_reduction_percent']}% "
                    "in a controlled benchmark with matching result counts."
                ),
                (
                    "Treat this as controlled experimental evidence, not a "
                    "production guarantee. Review write overhead, storage, "
                    "and representative workload behavior before deployment."
                ),
            )
            continue

        if status == "needs_benchmark":
            severity = "info"
        elif status == "low_selectivity":
            severity = "info"
        else:
            continue

        add_finding(
            "INDEX_CANDIDATE",
            severity,
            "index",
            item,
            item.get("explanation", "Potential index opportunity."),
            (
                "Validate the candidate with controlled benchmarks "
                "and account for write and storage overhead."
            ),
        )

    if benchmark_evidence is not None:
        benchmark_index = benchmark_evidence.get("index")
        already_reported = any(
            item.get("status") == "benchmark_validated"
            and item.get("benchmark", {}).get("index") == benchmark_index
            for item in index_opportunities
        )

        if not already_reported:
            add_finding(
                "INDEX_BENCHMARK_VALIDATED",
                "info",
                "index",
                benchmark_evidence,
                (
                    f"The live execution plan uses index "
                    f"'{benchmark_index}'. This index produced a "
                    f"{benchmark_evidence['median_time_reduction_percent']}% "
                    "median execution-time reduction in a controlled benchmark. "
                    "This does not measure a before-and-after improvement "
                    "for the live query."
                ),
                (
                    "Treat the benchmark as controlled experimental evidence, "
                    "not a production guarantee. Review write overhead, "
                    "storage, and representative workload behavior before "
                    "deployment."
                ),
            )

    severity_order = {
        "critical": 0,
        "warning": 1,
        "info": 2,
    }

    findings.sort(
        key=lambda finding: severity_order.get(
            finding["severity"], 99
        )
    )

    return findings

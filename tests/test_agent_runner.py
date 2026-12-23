from app.agent.runner import MAX_TOOL_CALLS, SYSTEM_PROMPT, run_agent


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def chat(self, messages, tools=None):
        self.calls.append({
            "messages": list(messages),
            "tools": tools,
        })
        return self.responses.pop(0)


def tool_call(name, arguments=None):
    return {
        "function": {
            "name": name,
            "arguments": arguments or {},
        }
    }


def assistant_tool_response(*calls):
    return {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": list(calls),
        }
    }


def final_response(content="Investigation complete."):
    return {
        "message": {
            "role": "assistant",
            "content": content,
        }
    }


def test_prompt_requires_evidence_based_reasoning():
    required_rules = [
        "cumulative",
        "bulk",
        "track_io_timing",
        "hypotheses",
        "evidence",
        "milliseconds",
        "dividing by 1,000",
        "shared_blks_dirtied",
        "checkpoint_segments",
        "query-plan evidence",
        "controlled benchmark evidence",
        "benchmark_evidence",
        "production workload achieved",
        "live plan uses the benchmarked index",
        "experimental evidence",

    ]

    prompt = SYSTEM_PROMPT.lower()

    for rule in required_rules:
        assert rule in prompt


def test_prompt_distinguishes_execution_time_measurement_scopes():
    required_rules = [
        "execution_time_ms",
        "current live explain analyze query",
        "workload_evidence.total_exec_time_ms",
        "cumulative execution time",
        "workload_evidence.mean_exec_time_ms",
        "benchmark_evidence.without_index_median_ms",
        "benchmark_evidence.with_index_median_ms",
        "never compare live execution_time_ms",
        "measurement scope",
    ]

    prompt = SYSTEM_PROMPT.lower()

    for rule in required_rules:
        assert rule in prompt


def test_prompt_requires_workload_evidence_for_index_recommendations():
    required_rules = [
        "a sequential scan alone does not justify creating an index",
        "existing indexes",
        "rows removed by filters",
        "scan execution time",
        "workload frequency",
        "sufficient selectivity",
        "unvalidated hypothesis",
    ]

    prompt = " ".join(SYSTEM_PROMPT.lower().split())

    for rule in required_rules:
        assert rule in prompt


def test_executes_tool_and_returns_final_answer(monkeypatch):
    import app.agent.runner as runner

    executed = []

    def fake_execute(name, arguments):
        executed.append((name, arguments))
        return {"connected": True}

    monkeypatch.setattr(runner, "execute_tool", fake_execute)

    client = FakeClient([
        assistant_tool_response(
            tool_call("get_database_health")
        ),
        final_response("Database is healthy."),
    ])

    result = run_agent("Check database health.", client)

    assert result["answer"] == "Database is healthy."
    assert result["tool_calls_used"] == 1
    assert result["tools_used"] == ["get_database_health"]
    assert executed == [("get_database_health", {})]


def test_tool_failure_is_returned_to_model(monkeypatch):
    import app.agent.runner as runner

    def fake_execute(name, arguments):
        raise RuntimeError("Database unavailable")

    monkeypatch.setattr(runner, "execute_tool", fake_execute)

    client = FakeClient([
        assistant_tool_response(
            tool_call("get_database_health")
        ),
        final_response("The database is unavailable."),
    ])

    result = run_agent("Check database health.", client)

    assert result["tool_calls_used"] == 1
    assert result["answer"] == "The database is unavailable."

    tool_messages = [
        message
        for message in client.calls[1]["messages"]
        if message["role"] == "tool"
    ]

    assert len(tool_messages) == 1
    assert '"success": false' in tool_messages[0]["content"]
    assert "Database unavailable" in tool_messages[0]["content"]


def test_stops_after_maximum_tool_calls(monkeypatch):
    import app.agent.runner as runner

    executions = []

    def fake_execute(name, arguments):
        executions.append(name)
        return {"ok": True}

    monkeypatch.setattr(runner, "execute_tool", fake_execute)

    responses = [
        assistant_tool_response(
            tool_call("get_database_health")
        )
        for _ in range(MAX_TOOL_CALLS + 2)
    ]

    client = FakeClient(responses)

    result = run_agent("Investigate the database.", client)

    assert result["tool_calls_used"] == MAX_TOOL_CALLS
    assert len(executions) == MAX_TOOL_CALLS
    assert len(client.calls) == MAX_TOOL_CALLS
    assert "limit" in result["answer"].lower()


def test_stops_when_tool_batch_exceeds_remaining_budget(monkeypatch):
    import app.agent.runner as runner

    executions = []

    def fake_execute(name, arguments):
        executions.append(name)
        return {"ok": True}

    monkeypatch.setattr(runner, "execute_tool", fake_execute)

    calls = [
        tool_call("get_database_health")
        for _ in range(MAX_TOOL_CALLS + 2)
    ]

    client = FakeClient([
        assistant_tool_response(*calls)
    ])

    result = run_agent("Investigate the database.", client)

    assert result["tool_calls_used"] == MAX_TOOL_CALLS
    assert len(executions) == MAX_TOOL_CALLS
    assert len(client.calls) == 1
    assert "limit" in result["answer"].lower()


def test_rejects_empty_question():
    import pytest

    with pytest.raises(ValueError, match="non-empty"):
        run_agent("   ", client=FakeClient([]))


def test_rejects_response_without_message():
    import pytest

    client = FakeClient([{}])

    with pytest.raises(RuntimeError, match="message"):
        run_agent("Check database health.", client)


def test_rejects_non_dictionary_message():
    import pytest

    client = FakeClient([{"message": "invalid"}])

    with pytest.raises(RuntimeError, match="message"):
        run_agent("Check database health.", client)


def test_rejects_malformed_tool_call():
    import pytest

    client = FakeClient([
        {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": ["invalid"],
            }
        }
    ])

    with pytest.raises(RuntimeError, match="tool call"):
        run_agent("Check database health.", client)


def test_rejects_malformed_tool_function():
    import pytest

    client = FakeClient([
        {
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{"function": "invalid"}],
            }
        }
    ])

    with pytest.raises(RuntimeError, match="tool"):
        run_agent("Check database health.", client)

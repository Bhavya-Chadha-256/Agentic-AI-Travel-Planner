import json

import cli
from planner.compare import compare, run_engine

REQUEST = "Plan a 3-day trip to Dubai with AED 2,000, I love culture"


def test_run_engine_graph_collects_metrics() -> None:
    metrics = run_engine("graph", REQUEST)
    assert metrics.error is None and metrics.passed and metrics.passes >= 1
    assert metrics.agent_steps > 0 and metrics.total_aed > 0 and metrics.itinerary is not None


def test_compare_captures_crew_failure_without_key(monkeypatch) -> None:  # noqa: ANN001
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    graph, crew = compare(REQUEST)
    assert graph.error is None and crew.error is not None and "LLMNotConfiguredError" in crew.error


def test_cli_text_and_json_output(capsys) -> None:  # noqa: ANN001
    assert cli.main([REQUEST]) == 0
    text = capsys.readouterr().out
    assert "3-day Dubai trip" in text and "Day 1" in text
    assert cli.main([REQUEST, "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload[0]["engine"] == "graph" and payload[0]["itinerary"]["days"]


def test_cli_markdown_output(capsys) -> None:  # noqa: ANN001
    assert cli.main([REQUEST, "--format", "markdown"]) == 0
    assert capsys.readouterr().out.startswith("# Your 3-day Dubai itinerary")

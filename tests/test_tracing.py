from __future__ import annotations

import json

import pytest

from agent_eval_harness.demo_agent import SupportAgent
from agent_eval_harness.tracing import OPERATION, TOOL_NAME, Trajectory, TrajectoryRecorder


def test_spans_nest_and_close(recorder: TrajectoryRecorder) -> None:
    with recorder.span("root") as root, recorder.span("child") as child:
        pass
    traj = recorder.trajectory()
    assert child.parent_span_id == root.span_id
    assert root.parent_span_id is None
    assert all(s.status == "OK" and s.end_ns > s.start_ns for s in traj.spans)
    assert len(traj.trace_id) == 32 and len(root.span_id) == 16


def test_exception_marks_span_error(recorder: TrajectoryRecorder) -> None:
    with pytest.raises(ValueError), recorder.span("root"):
        raise ValueError("boom")
    span = recorder.trajectory().spans[0]
    assert span.status == "ERROR"
    assert "boom" in span.status_message
    assert span.events[0].name == "exception"


def test_tool_call_records_args_and_result(recorder: TrajectoryRecorder) -> None:
    with recorder.span("root"):
        out = recorder.tool_call("add", {"a": 2, "b": 3}, lambda a, b: {"sum": a + b})
    assert out == {"sum": 5}
    (call,) = recorder.trajectory().tool_calls()
    assert (call.name, call.args, call.result, call.ok) == (
        "add",
        {"a": 2, "b": 3},
        {"sum": 5},
        True,
    )


def test_seeded_recorder_is_reproducible() -> None:
    a = TrajectoryRecorder(seed=1)
    b = TrajectoryRecorder(seed=1)
    assert a.trace_id == b.trace_id


def test_agent_trace_follows_genai_conventions(recorder: TrajectoryRecorder) -> None:
    SupportAgent().run("Refund order A1001 please, it broke.", recorder)
    traj = recorder.trajectory()
    ops = [s.attributes.get(OPERATION) for s in traj.spans]
    assert ops[0] == "invoke_agent"
    assert ops.count("execute_tool") == 3
    assert ops.count("chat") == traj.llm_calls() == 4  # 3 tool requests + final reply
    assert [s.attributes[TOOL_NAME] for s in traj.spans if TOOL_NAME in s.attributes] == [
        "lookup_order",
        "check_refund_policy",
        "issue_refund",
    ]
    assert "89.99" in traj.output


def test_otlp_export_and_roundtrip(recorder: TrajectoryRecorder, tmp_path) -> None:
    SupportAgent().run("Where is order A1005?", recorder)
    traj = recorder.trajectory()
    otlp = traj.to_otlp()
    spans = otlp["resourceSpans"][0]["scopeSpans"][0]["spans"]
    assert len(spans) == len(traj.spans)
    assert "parentSpanId" not in spans[0] and spans[1]["parentSpanId"] == spans[0]["spanId"]
    assert all(s["status"]["code"] == 1 for s in spans)
    json.dumps(otlp)  # serializable
    path = tmp_path / "t.json"
    traj.save(path)
    assert Trajectory.load(path).tool_calls() == traj.tool_calls()
